"""Verify an actual bounded process with a descendant that inherits capture handles."""

import ctypes
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mutant.process import OutputLimitExceeded, research_environment, run_bounded

if sys.platform == "win32":
    from ctypes import wintypes

    def alive(pid: int) -> bool:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            if ctypes.get_last_error() == 87:  # no process with this ID
                return False
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return kernel.WaitForSingleObject(handle, 0) != 0
        finally:
            kernel.CloseHandle(handle)
else:

    def alive(pid: int) -> bool:
        try:
            state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except FileNotFoundError:
            return False
        return state != "Z"


class BoundedProcessTests(unittest.TestCase):
    def test_live_output_budget_interrupts_a_running_child(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            cwd = Path(work)
            script = cwd / "overflow.py"
            pid_path = cwd / "worker.pid"
            script.write_text(
                "import os,time\nfrom pathlib import Path\n"
                "Path('worker.pid').write_text(str(os.getpid()))\n"
                "while True:\n"
                "    print('x' * 4096, flush=True)\n"
                "    time.sleep(0.01)\n",
                encoding="utf-8",
            )
            started = time.monotonic()
            with self.assertRaises(OutputLimitExceeded):
                run_bounded(
                    [sys.executable, str(script)],
                    cwd,
                    dict(os.environ),
                    True,
                    8,
                    max_output=8192,
                )
            self.assertLess(time.monotonic() - started, 7)
            self.assertFalse(alive(int(pid_path.read_text())))

    def test_requires_an_absolute_native_executable(self) -> None:
        with self.assertRaisesRegex(ValueError, "absolute native program"):
            run_bounded(["gauge"], Path.cwd(), dict(os.environ), True, 1)

    def test_exit_and_capture(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            cwd = Path(work)
            script = cwd / "complete.py"
            script.write_text(
                "import sys\nprint('normal output')\nprint('error stream', file=sys.stderr)\nsys.exit(7)\n",
                encoding="utf-8",
            )
            outcome = run_bounded(
                [sys.executable, str(script)], cwd, dict(os.environ), True, 8
            )
            self.assertEqual(outcome.returncode, 7)
            self.assertEqual(outcome.stdout.splitlines(), [b"normal output"])
            self.assertEqual(outcome.stderr.splitlines(), [b"error stream"])
            outcome = run_bounded(
                [sys.executable, str(script)], cwd, dict(os.environ), False, 8
            )
            self.assertEqual(outcome.stdout, b"")
            self.assertEqual(outcome.stderr.splitlines(), [b"error stream"])

    def test_timeout_preserves_partial_output_and_stops_descendant(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            cwd = Path(work)
            pid_path = cwd / "worker.pid"
            worker = cwd / "worker.py"
            worker.write_text(
                "import os, time\nfrom pathlib import Path\n"
                "Path('worker.pid').write_text(str(os.getpid()))\n"
                "print('descendant started', flush=True)\ntime.sleep(30)\n",
                encoding="utf-8",
            )
            runner = cwd / "runner.py"
            runner.write_text(
                "import subprocess, sys, time\n"
                "subprocess.Popen([sys.executable, 'worker.py'], start_new_session=sys.platform == 'linux')\n"
                "time.sleep(30)\n",
                encoding="utf-8",
            )
            started = time.monotonic()
            with self.assertRaises(subprocess.TimeoutExpired) as raised:
                run_bounded(
                    [sys.executable, str(runner)], cwd, dict(os.environ), True, 3
                )
            self.assertLess(time.monotonic() - started, 9)
            self.assertIn(b"descendant started", raised.exception.stdout or b"")
            self.assertFalse(
                alive(int(pid_path.read_text())), "Runner descendant is still active"
            )

    def test_normal_exit_cleans_up_an_inherited_capture_handle(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            cwd = Path(work)
            script = cwd / "complete_with_child.py"
            script.write_text(
                "import subprocess, sys\n"
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'], "
                "start_new_session=sys.platform == 'linux')\n"
                "print(child.pid, flush=True)\n",
                encoding="utf-8",
            )
            result = run_bounded(
                [sys.executable, str(script)], cwd, dict(os.environ), True, 8
            )
            self.assertEqual(result.returncode, 0)
            self.assertFalse(
                alive(int(result.stdout)), "Descendant survived successful runner exit"
            )

    if sys.platform == "win32":

        def test_windows_preserves_native_process_exit_status(self) -> None:
            with tempfile.TemporaryDirectory() as work:
                cwd = Path(work)
                script = cwd / "synthetic_crash.py"
                script.write_text(
                    "import ctypes\nctypes.windll.kernel32.ExitProcess(0xC0000005)\n",
                    encoding="utf-8",
                )
                result = run_bounded(
                    [sys.executable, str(script)], cwd, dict(os.environ), True, 8
                )
                self.assertEqual(result.returncode, 0xC0000005)

    if sys.platform == "linux":

        def test_cancellation_requires_supervisor_cleanup_success(self) -> None:
            class FailedCleanup:
                def __init__(self) -> None:
                    self.terminated = False

                def wait(self, *, timeout: float) -> int:
                    if not self.terminated:
                        raise KeyboardInterrupt
                    return 1

                def poll(self) -> int | None:
                    return None

                def terminate(self) -> None:
                    self.terminated = True

            with (
                tempfile.TemporaryDirectory() as work,
                patch("mutant.process.subprocess.Popen", return_value=FailedCleanup()),
            ):
                with self.assertRaisesRegex(
                    RuntimeError, "could not verify process cleanup"
                ):
                    run_bounded([sys.executable], Path(work), dict(os.environ), True, 8)

    def test_child_does_not_inherit_secret_or_loader_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            cwd = Path(work)
            settings = {
                **os.environ,
                "MUTANT_TEST_SECRET": "fake-secret-for-this-test",
                "PYTHONPATH": "should-not-be-inherited",
                "NODE_OPTIONS": "should-not-be-inherited",
            }
            script = cwd / "environment.py"
            script.write_text(
                "import os\n"
                "assert not {'MUTANT_TEST_SECRET', 'PYTHONPATH', 'NODE_OPTIONS'} & os.environ.keys()\n",
                encoding="utf-8",
            )
            result = run_bounded(
                [sys.executable, str(script)],
                cwd,
                research_environment(settings),
                True,
                8,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
