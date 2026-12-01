"""Own a Linux runner and any detached descendants that it leaves, using a subreaper."""

import ctypes
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

PR_SET_CHILD_SUBREAPER = 36
_cancelled = False


def _cancel(_signum: int, _frame: object) -> None:
    global _cancelled
    _cancelled = True


def _reap_orphans(cleanup_seconds: float) -> None:
    if sys.platform != "linux":
        raise RuntimeError("The Linux runner requires Linux /proc")
    children = Path(f"/proc/self/task/{os.getpid()}/children")
    deadline = time.monotonic() + cleanup_seconds
    while True:
        # A child PID stays reserved until this single-threaded supervisor reaps it.
        for value in children.read_text(encoding="ascii").split():
            try:
                os.kill(int(value), signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            while os.waitpid(-1, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            return
        if time.monotonic() >= deadline:
            raise TimeoutError("Linux runner descendants did not stop in time")
        time.sleep(0.01)


def main() -> None:
    if sys.platform != "linux":
        raise RuntimeError("The Linux runner requires Linux /proc")
    status_file = Path(sys.argv[1])
    timeout, cleanup_seconds = float(sys.argv[2]), float(sys.argv[3])
    signal.signal(signal.SIGTERM, _cancel)
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
    ]
    libc.prctl.restype = ctypes.c_int
    if libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "Cannot establish Linux runner ownership")
    Path(f"/proc/self/task/{os.getpid()}/children").read_text(encoding="ascii")
    process = subprocess.Popen(
        sys.argv[4:], stdin=subprocess.DEVNULL, start_new_session=True
    )
    deadline = time.monotonic() + timeout
    expired = False
    try:
        while True:
            remaining = deadline - time.monotonic()
            if _cancelled or remaining <= 0:
                expired = True
                break
            if (
                os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                is not None
            ):
                break
            time.sleep(min(remaining, 0.02))
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=cleanup_seconds)
        _reap_orphans(cleanup_seconds)
    status_file.write_text(
        "timeout" if expired else str(process.returncode), encoding="ascii"
    )


if __name__ == "__main__":
    main()
