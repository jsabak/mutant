"""Bounded execution of trusted test-runner commands."""

import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, cast

CAPTURE_BYTES = 256 * 1024
CLEANUP_SECONDS = 5.0
_RUNNER_ENV = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "WINDIR",
        "SYSTEMDRIVE",
        "COMSPEC",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMDATA",
        "LANG",
        "LC_ALL",
        "TZ",
        "GAUGE_HOME",
        "GAUGE_PYTHON_COMMAND",
        "GAUGE_TELEMETRY_ENABLED",
        "PLAYWRIGHT_BROWSERS_PATH",
        "PIP_NO_INDEX",
        "PYTHONDONTWRITEBYTECODE",
        "PYTHONOPTIMIZE",
        "CHECK_UPDATES",
        "SCREENSHOT_ON_FAILURE",
    }
)
if sys.platform == "win32":
    from ._windows_job import WindowsJob


def _read(stream: BinaryIO) -> bytes:
    stream.seek(0)
    return stream.read(CAPTURE_BYTES + 1)


class OutputLimitExceeded(RuntimeError):
    """The live runner capture exceeded the configured byte budget."""


def _check_output(output: BinaryIO | int, errors: BinaryIO, limit: int) -> None:
    pending = os.fstat(errors.fileno()).st_size
    if not isinstance(output, int):
        pending += os.fstat(output.fileno()).st_size
    if pending > limit:
        raise OutputLimitExceeded("The native runner exceeded its output budget")


def _wait_process(
    process: subprocess.Popen[bytes],
    timeout: float,
    output: BinaryIO | int,
    errors: BinaryIO,
    max_output: int | None,
) -> int:
    if max_output is None:
        return process.wait(timeout=timeout)
    deadline = time.monotonic() + timeout
    while True:
        _check_output(output, errors, max_output)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(process.args, timeout)
        try:
            return process.wait(timeout=min(remaining, 0.05))
        except subprocess.TimeoutExpired:
            continue


def research_environment(source: dict[str, str]) -> dict[str, str]:
    """Retain the environment needed by the fixed local Gauge fixture."""
    return {
        name: value for name, value in source.items() if name.upper() in _RUNNER_ENV
    }


if sys.platform == "win32":

    @contextmanager
    def _windows_process(
        argv: list[str],
        cwd: Path,
        env: dict[str, str],
        output: BinaryIO | int,
        errors: BinaryIO | int,
    ) -> Iterator[subprocess.Popen[bytes]]:
        gate = Path(__file__).with_name("_runner_gate.py")
        with WindowsJob() as job:
            interpreter = Path(sys.base_prefix) / "python.exe"
            process = subprocess.Popen(
                [str(interpreter), "-I", str(gate), *argv],
                cwd=cwd,
                env=env,
                stdin=subprocess.PIPE,
                stdout=output,
                stderr=errors,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            assigned = False
            gate_input = process.stdin
            if gate_input is None:
                process.kill()
                process.wait(timeout=CLEANUP_SECONDS)
                raise RuntimeError("The Windows runner gate has no input handle")
            try:
                job.assign(process.pid)
                assigned = True
                with gate_input:
                    gate_input.write(b"1")
                yield process
            finally:
                if assigned:
                    job.stop(CLEANUP_SECONDS)
                else:
                    gate_input.close()
                    process.kill()
                process.wait(timeout=CLEANUP_SECONDS)

    def _run(
        argv: list[str],
        cwd: Path,
        env: dict[str, str],
        timeout: float,
        output: BinaryIO | int,
        errors: BinaryIO,
        _status_file: Path,
        max_output: int | None,
    ) -> int | None:
        with _windows_process(argv, cwd, env, output, errors) as process:
            try:
                return _wait_process(process, timeout, output, errors, max_output)
            except subprocess.TimeoutExpired:
                return None

else:

    def _run(
        argv: list[str],
        cwd: Path,
        env: dict[str, str],
        timeout: float,
        output: BinaryIO | int,
        errors: BinaryIO,
        status_file: Path,
        max_output: int | None,
    ) -> int | None:
        if sys.platform != "linux":
            raise RuntimeError("The bounded runner supports Windows and Linux")
        script = Path(__file__).with_name("_linux_runner.py")
        process = subprocess.Popen(
            [
                sys.executable,
                "-I",
                str(script),
                str(status_file),
                str(timeout),
                str(CLEANUP_SECONDS),
                *argv,
            ],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=errors,
            start_new_session=True,
        )
        try:
            code = _wait_process(
                process, timeout + 2 * CLEANUP_SECONDS + 1, output, errors, max_output
            )
        except BaseException as error:
            cleanup_code = process.poll()
            if cleanup_code is None:
                process.terminate()
                cleanup_code = process.wait(timeout=2 * CLEANUP_SECONDS + 1)
            if cleanup_code != 0:
                raise RuntimeError(
                    "The Linux runner could not verify process cleanup"
                ) from error
            raise
        if code != 0:
            raise RuntimeError("The Linux runner could not verify process cleanup")
        status = status_file.read_text(encoding="ascii")
        return None if status == "timeout" else int(status)


def run_bounded(
    argv: list[str],
    cwd: Path,
    env: dict[str, str],
    capture_report: bool,
    timeout: float,
    *,
    max_output: int | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run in a dedicated job/session and preserve partial output on timeout."""
    if not argv or not 0 < timeout <= 3_600:
        raise ValueError("A runner command and a finite positive deadline are required")
    if max_output is not None and (
        type(max_output) is not int or not 1 <= max_output <= 64 * 1024 * 1024
    ):
        raise ValueError("The live output budget must be positive and bounded")
    executable = Path(argv[0])
    if not executable.is_absolute() or (
        sys.platform == "win32" and executable.suffix.lower() != ".exe"
    ):
        raise ValueError("The runner executable must be an absolute native program")
    cwd = cwd.absolute()
    with (
        tempfile.TemporaryDirectory(dir=cwd, prefix="runner-status-") as private,
        tempfile.TemporaryFile(dir=cwd, buffering=0) as output_file,
        tempfile.TemporaryFile(dir=cwd, buffering=0) as error_file,
    ):
        # Windows wraps the binary files to arrange delete sharing.
        output = cast(BinaryIO, output_file)
        errors = cast(BinaryIO, error_file)
        code = _run(
            argv,
            cwd,
            env,
            timeout,
            output if capture_report else subprocess.DEVNULL,
            errors,
            Path(private) / "status",
            max_output,
        )
        if max_output is not None:
            _check_output(
                output if capture_report else subprocess.DEVNULL, errors, max_output
            )
        stdout, stderr = _read(output), _read(errors)
    if code is None:
        raise subprocess.TimeoutExpired(argv, timeout, output=stdout, stderr=stderr)
    return subprocess.CompletedProcess(argv, code, stdout, stderr)
