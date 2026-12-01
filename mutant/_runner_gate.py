"""Internal Windows launcher. Start the entrusted command only after job assignment."""

import ctypes
import subprocess
import sys


def main() -> int:
    if len(sys.argv) < 2 or sys.stdin.buffer.read(1) != b"1":
        return 125
    return subprocess.run(
        sys.argv[1:], stdin=subprocess.DEVNULL, check=False
    ).returncode


if __name__ == "__main__":
    # Windows exposes the native exit status as an unsigned DWORD.
    sys.exit(ctypes.c_int32(main()).value)
