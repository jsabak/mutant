"""Windows Job Object ownership for a trusted, gated child process."""

import ctypes
import sys
import time
from ctypes import wintypes

if sys.platform != "win32":
    raise ImportError("Windows Job Objects require Windows")

_KILL_ON_CLOSE = 0x2000
_EXTENDED_LIMITS = 9
_BASIC_ACCOUNTING = 1
_PROCESS_IDS = 3
_ASSIGN_ACCESS = 0x0100 | 0x0001  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
_WAIT_ACCESS = 0x00100000 | 0x1000  # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_longlong),
        ("job_time", ctypes.c_longlong),
        ("flags", wintypes.DWORD),
        ("minimum_working_set", ctypes.c_size_t),
        ("maximum_working_set", ctypes.c_size_t),
        ("active_process_limit", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD),
        ("scheduling", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits),
        ("io_counters", ctypes.c_ulonglong * 6),
        ("process_memory_limit", ctypes.c_size_t),
        ("job_memory_limit", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t),
        ("peak_job_memory", ctypes.c_size_t),
    ]


class _Accounting(ctypes.Structure):
    _fields_ = [
        ("times", ctypes.c_longlong * 4),
        ("page_faults", wintypes.DWORD),
        ("total_processes", wintypes.DWORD),
        ("active_processes", wintypes.DWORD),
        ("terminated_processes", wintypes.DWORD),
    ]


class _ProcessList(ctypes.Structure):
    _fields_ = [
        ("assigned", wintypes.DWORD),
        ("listed", wintypes.DWORD),
        ("ids", ctypes.c_size_t * 4096),
    ]


_api = ctypes.WinDLL("kernel32", use_last_error=True)
_api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_api.CreateJobObjectW.restype = wintypes.HANDLE
_api.SetInformationJobObject.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
]
_api.SetInformationJobObject.restype = wintypes.BOOL
_api.QueryInformationJobObject.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_void_p,
]
_api.QueryInformationJobObject.restype = wintypes.BOOL
_api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_api.OpenProcess.restype = wintypes.HANDLE
_api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_api.AssignProcessToJobObject.restype = wintypes.BOOL
_api.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_api.TerminateJobObject.restype = wintypes.BOOL
_api.CloseHandle.argtypes = [wintypes.HANDLE]
_api.CloseHandle.restype = wintypes.BOOL
_api.IsProcessInJob.argtypes = [
    wintypes.HANDLE,
    wintypes.HANDLE,
    ctypes.POINTER(wintypes.BOOL),
]
_api.IsProcessInJob.restype = wintypes.BOOL
_api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_api.WaitForSingleObject.restype = wintypes.DWORD


class WindowsJob:
    def __init__(self) -> None:
        self._handle = _api.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimits()
        limits.basic.flags = _KILL_ON_CLOSE
        if not _api.SetInformationJobObject(
            self._handle, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            error = ctypes.WinError(ctypes.get_last_error())
            _api.CloseHandle(self._handle)
            raise error

    def __enter__(self) -> "WindowsJob":
        return self

    def __exit__(self, *_exc: object) -> None:
        if not _api.CloseHandle(self._handle):
            raise ctypes.WinError(ctypes.get_last_error())

    def assign(self, pid: int) -> None:
        process = _api.OpenProcess(_ASSIGN_ACCESS, False, pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not _api.AssignProcessToJobObject(self._handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _api.CloseHandle(process)

    def stop(self, timeout: float) -> None:
        processes = _ProcessList()
        if not _api.QueryInformationJobObject(
            self._handle,
            _PROCESS_IDS,
            ctypes.byref(processes),
            ctypes.sizeof(processes),
            None,
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        handles: list[int] = []
        deadline = time.monotonic() + timeout
        try:
            for pid in processes.ids[: processes.listed]:
                handle = _api.OpenProcess(_WAIT_ACCESS, False, pid)
                if not handle:
                    if ctypes.get_last_error() == 87:
                        continue
                    raise ctypes.WinError(ctypes.get_last_error())
                member = wintypes.BOOL()
                if not _api.IsProcessInJob(handle, self._handle, ctypes.byref(member)):
                    error = ctypes.WinError(ctypes.get_last_error())
                    _api.CloseHandle(handle)
                    raise error
                if member.value:
                    handles.append(handle)
                else:
                    _api.CloseHandle(handle)
            self._terminate_and_wait(handles, deadline)
        finally:
            for handle in handles:
                _api.CloseHandle(handle)

    def _terminate_and_wait(self, handles: list[int], deadline: float) -> None:
        accounting = _Accounting()
        if not _api.TerminateJobObject(self._handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())
        for handle in handles:
            remaining_ms = max(0, int((deadline - time.monotonic()) * 1_000))
            code = _api.WaitForSingleObject(handle, remaining_ms)
            if code == 258:
                raise TimeoutError("Windows job process did not stop in time")
            if code != 0:
                raise ctypes.WinError(ctypes.get_last_error())
        while True:
            if not _api.QueryInformationJobObject(
                self._handle,
                _BASIC_ACCOUNTING,
                ctypes.byref(accounting),
                ctypes.sizeof(accounting),
                None,
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            if accounting.active_processes == 0:
                return
            if time.monotonic() >= deadline:
                raise TimeoutError("Windows job did not stop within the cleanup budget")
            time.sleep(0.01)
