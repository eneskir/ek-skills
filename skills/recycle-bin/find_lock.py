"""Name the programs that hold a file or folder, so that it cannot be moved. Windows only, reads only, stops nothing.

    python find_lock.py <file or folder>

Two questions are asked: which program has it as its working folder (a terminal that is open there), and which program
has a file in it open (Windows Restart Manager). An Explorer window or a program of another user can stay unseen.
"""

import ctypes
import os
import sys
from ctypes import wintypes

FILES_ASKED = 2000
NOTHING_FOUND = ("no program was found that holds it; look for an Explorer window that shows it, a sync program, "
                 "or a program that runs as administrator")


class _Process(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_void_p),
                ("module", wintypes.DWORD), ("threads", wintypes.DWORD), ("parent", wintypes.DWORD),
                ("priority", ctypes.c_long), ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)]


class _BasicInformation(ctypes.Structure):
    _fields_ = [("status", ctypes.c_void_p), ("peb", ctypes.c_void_p), ("rest", ctypes.c_void_p * 4)]


class _Holder(ctypes.Structure):  # RM_PROCESS_INFO
    _fields_ = [("pid", wintypes.DWORD), ("started", wintypes.FILETIME), ("app", wintypes.WCHAR * 256),
                ("service", wintypes.WCHAR * 64), ("type", wintypes.DWORD), ("status", wintypes.ULONG),
                ("session", wintypes.DWORD), ("restartable", wintypes.BOOL)]


def _kernel():
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    kernel.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
    return kernel


def _processes(kernel):
    """{process ID: (name, ID of the program that started it)}"""
    snapshot, entry, found = kernel.CreateToolhelp32Snapshot(2, 0), _Process(ctypes.sizeof(_Process)), {}
    more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        found[entry.pid] = (entry.name, entry.parent)
        more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    kernel.CloseHandle(snapshot)
    return found


def _working_folder(kernel, pid):
    """The working folder of a 64-bit program, or None when Windows does not let us read it."""
    process = kernel.OpenProcess(0x0410, False, pid)  # query and read, no write
    if not process:
        return None

    def read(address, size):
        data = ctypes.create_string_buffer(size)
        done = address and kernel.ReadProcessMemory(process, address, data, size, None)
        return data.raw if done else bytes(size)

    try:
        info = _BasicInformation()
        query = ctypes.WinDLL("ntdll").NtQueryInformationProcess
        query.argtypes = [wintypes.HANDLE, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
        if query(process, 0, ctypes.byref(info), ctypes.sizeof(info), None) or not info.peb:
            return None
        parameters = int.from_bytes(read(info.peb + 0x20, 8), "little")
        if not parameters:
            return None
        text = read(parameters + 0x38, 16)  # length, longest length, address
        return read(int.from_bytes(text[8:], "little"), int.from_bytes(text[:2], "little")).decode("utf-16-le", "replace")
    finally:
        kernel.CloseHandle(process)


def _files(path):
    if not os.path.isdir(path):
        return [path]
    found = []
    for folder, _, names in os.walk(path):
        found += [os.path.join(folder, name) for name in names]
        if len(found) >= FILES_ASKED:
            break
    return found[:FILES_ASKED]


def _open_file_holders(files):
    """[(process ID, name)] from the Restart Manager; only its question is used, never its power to close programs."""
    if not files:
        return []
    manager = ctypes.WinDLL("rstrtmgr")
    session, key = wintypes.DWORD(), ctypes.create_unicode_buffer(33)
    if manager.RmStartSession(ctypes.byref(session), 0, key):
        return []
    try:
        if manager.RmRegisterResources(session, len(files), (ctypes.c_wchar_p * len(files))(*files), 0, None, 0, None):
            return []
        room, needed, reasons = 64, wintypes.UINT(), wintypes.DWORD()
        holders, count = (_Holder * room)(), wintypes.UINT(room)
        if manager.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), holders, ctypes.byref(reasons)):
            return []
        return [(holder.pid, holder.app) for holder in holders[:count.value]]
    finally:
        manager.RmEndSession(session)


def holders(path):
    """One line for each program that holds the item."""
    kernel, target = _kernel(), os.path.normcase(os.path.abspath(path))
    processes, lines = _processes(kernel), []
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        for pid, (name, parent) in processes.items():
            folder = os.path.normcase((_working_folder(kernel, pid) or "").rstrip("\\"))
            if folder == target or folder.startswith(target + "\\"):
                starter = processes.get(parent, ("a program that has ended",))[0]
                lines.append(f"{name} (process {pid}, started by {starter}) has it as its working folder: {folder}")
    for pid, app in _open_file_holders(_files(path)):
        lines.append(f"{processes.get(pid, (app,))[0]} (process {pid}, {app}) has a file in it open")
    return lines or [NOTHING_FOUND]


if __name__ == "__main__":
    if sys.platform != "win32" or len(sys.argv) != 2:
        sys.exit("Windows only. Usage: python find_lock.py <file or folder>")
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    print("\n".join(holders(sys.argv[1])))
