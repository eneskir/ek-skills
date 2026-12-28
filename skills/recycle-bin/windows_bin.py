"""Everything recycle.py asks Windows: its own folders, the state of the Recycle Bin, one guarded move, the bin's records.

The move goes through IFileOperation. Before it touches an item, Windows tells the caller whether the item would go to
the Recycle Bin or be deleted for good. `_Guard` answers "stop" in the second case.
"""

import csv
import ctypes
import os
import shutil
import subprocess
import winreg
from ctypes import wintypes
from typing import NamedTuple

POINTER, HRESULT = ctypes.c_void_p, ctypes.c_long
DWORD, TEXT = wintypes.DWORD, ctypes.c_wchar_p
E_ABORT = ctypes.c_long(0x80004004).value
TO_RECYCLE_BIN = 0x80  # TSF_DELETE_RECYCLE_IF_POSSIBLE
# No window of any kind (FOF_NO_UI), FOF_ALLOWUNDO, FOFX_RECYCLEONDELETE, FOF_NO_CONNECTED_ELEMENTS. Without the last
# one, Windows also takes the folder "page_files" along with "page.htm", and the other way round, and tells nobody.
MOVE_FLAGS = 0x0614 | 0x0040 | 0x00080000 | 0x2000
DRIVE_FIXED = 3

_ole32 = ctypes.OleDLL("ole32")
_shell32 = ctypes.OleDLL("shell32")
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_ole32.CoTaskMemFree.argtypes, _ole32.CoTaskMemFree.restype = [POINTER], None


class NotMoved(Exception):
    """Windows did not move the item to the bin."""


class BinState(NamedTuple):
    capacity: int
    used: int
    is_off: bool
    is_estimate: bool


class _GUID(ctypes.Structure):
    _fields_ = [("a", DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


class _BinInfo(ctypes.Structure):
    _fields_ = [("size", DWORD), ("bytes", ctypes.c_longlong), ("items", ctypes.c_longlong)]


def _guid(text):
    value = _GUID()
    _ole32.CLSIDFromString(TEXT(text), ctypes.byref(value))
    return value


def _call(obj, index, *args, types=()):
    """Call method number `index` of a COM object."""
    methods = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(POINTER))[0], ctypes.POINTER(POINTER))
    return ctypes.WINFUNCTYPE(HRESULT, POINTER, *types)(methods[index])(obj, *args)


def _create(class_id, interface_id):
    _ole32.CoInitializeEx(None, 6)  # single-threaded, no OLE1
    obj = POINTER()
    _ole32.CoCreateInstance(ctypes.byref(_guid(class_id)), None, 0x17, ctypes.byref(_guid(interface_id)), ctypes.byref(obj))
    return obj


class _Guard:
    """IFileOperationProgressSink: refuses a permanent delete and keeps the result of the move."""

    PRE_DELETE, POST_DELETE = 11, 12
    # The arguments of the 19 methods in their fixed order, after the object itself.
    METHODS = [(POINTER, POINTER), (), (),                                              # IUnknown
               (), (HRESULT,),                                                          # start, finish
               (DWORD, POINTER, TEXT), (DWORD, POINTER, TEXT, HRESULT, POINTER),        # rename
               (DWORD, POINTER, POINTER, TEXT), (DWORD, POINTER, POINTER, TEXT, HRESULT, POINTER),  # move
               (DWORD, POINTER, POINTER, TEXT), (DWORD, POINTER, POINTER, TEXT, HRESULT, POINTER),  # copy
               (DWORD, POINTER), (DWORD, POINTER, HRESULT, POINTER),                    # delete
               (DWORD, POINTER, TEXT), (DWORD, POINTER, TEXT, TEXT, DWORD, HRESULT, POINTER),       # new item
               (DWORD, DWORD), (), (), ()]                                              # progress, timers

    def __init__(self):
        self.stopped_permanent_delete = False
        self.result = None
        answers = {0: self._query, 1: lambda this: 1, 2: lambda this: 1,
                   self.PRE_DELETE: self._before, self.POST_DELETE: self._after}
        self._functions = [ctypes.WINFUNCTYPE(HRESULT, POINTER, *types)(answers.get(number, lambda *args: 0))
                           for number, types in enumerate(self.METHODS)]
        self._table = (POINTER * len(self._functions))(*[ctypes.cast(f, POINTER) for f in self._functions])
        self._object = POINTER(ctypes.addressof(self._table))
        self.pointer = ctypes.cast(ctypes.pointer(self._object), POINTER)

    @staticmethod
    def _query(this, interface_id, out):
        ctypes.cast(out, ctypes.POINTER(POINTER))[0] = this
        return 0

    def _before(self, this, flags, item):
        if flags & TO_RECYCLE_BIN:
            return 0
        self.stopped_permanent_delete = True
        return E_ABORT

    def _after(self, this, flags, item, result, new_item):
        self.result = result
        return 0


def move_to_bin(path):
    """Move one item to the Recycle Bin. Raises NotMoved; never deletes for good and never shows a window."""
    operation = _create("{3AD05575-8857-4850-9277-11B85BDB8E09}", "{947AAB5F-0A5C-4C13-B4D6-4BF7836FC9F8}")
    item, guard, aborted = POINTER(), _Guard(), wintypes.BOOL()
    try:
        _shell32.SHCreateItemFromParsingName(TEXT(path), None, ctypes.byref(_guid("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")),
                                             ctypes.byref(item))
        code = _call(operation, 5, MOVE_FLAGS, types=(DWORD,))                       # SetOperationFlags
        if code >= 0:
            code = _call(operation, 18, item, guard.pointer, types=(POINTER, POINTER))   # DeleteItem
        if code >= 0:
            code = _call(operation, 21)                                              # PerformOperations
        _call(operation, 22, ctypes.byref(aborted), types=(POINTER,))                # GetAnyOperationsAborted
    except OSError as error:
        raise NotMoved(f"Windows could not open it (code {error.winerror & 0xFFFFFFFF:#x})") from error
    finally:
        for obj in (item, operation):
            if obj:
                _call(obj, 2)                                                        # Release
    if guard.stopped_permanent_delete:
        raise NotMoved("Windows wanted to delete it for good, so the move was stopped")
    failed = next((value for value in (guard.result, code) if value is not None and value < 0), None)
    if failed is not None:
        raise NotMoved(f"Windows refused the move (code {failed & 0xFFFFFFFF:#x})")
    if aborted or guard.result is None:
        raise NotMoved("Windows stopped the move without a reason")


def known_folders():
    """Every folder Windows itself keeps track of: Desktop, Documents, AppData and so on, wherever they were moved to."""
    manager = _create("{4DF0C730-DF9D-4AE3-9153-AA6B82E9795A}", "{8BE2D872-86AA-4D47-B776-32CCA40C7018}")
    ids, count = ctypes.POINTER(_GUID)(), wintypes.UINT()
    code = _call(manager, 5, ctypes.byref(ids), ctypes.byref(count), types=(POINTER, POINTER))  # GetFolderIds
    _call(manager, 2)
    if code < 0 or not count.value:
        raise OSError("Windows did not list its own folders")
    folders = set()
    for folder_id in ids[:count.value]:
        text = TEXT()
        try:
            _shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0x4000, None, ctypes.byref(text))
        except OSError:
            continue  # a virtual folder such as Control Panel has no path
        folders.add(text.value)
        _ole32.CoTaskMemFree(ctypes.cast(text, POINTER))
    _ole32.CoTaskMemFree(ctypes.cast(ids, POINTER))
    return {folder for folder in folders if folder}


def is_fixed_drive(drive):
    return _kernel32.GetDriveTypeW(TEXT(drive + "\\")) == DRIVE_FIXED


def _registry_value(root, key, name):
    try:
        with winreg.OpenKey(root, key) as opened:
            return winreg.QueryValueEx(opened, name)[0]
    except FileNotFoundError:
        return None


def bin_state(drive):
    """Size limit and use of the user's bin on a drive such as "C:". Raises OSError when Windows does not tell."""
    root = drive + "\\"
    name = ctypes.create_unicode_buffer(64)
    if not _kernel32.GetVolumeNameForVolumeMountPointW(TEXT(root), name, 64):
        raise ctypes.WinError(ctypes.get_last_error())
    explorer = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume" + "\\" + name.value[10:-1]
    policies = r"Software\Microsoft\Windows\CurrentVersion\Policies\Explorer"
    megabytes = _registry_value(winreg.HKEY_CURRENT_USER, explorer, "MaxCapacity")
    is_off = (_registry_value(winreg.HKEY_CURRENT_USER, explorer, "NukeOnDelete") == 1
              or any(_registry_value(hive, policies, "NoRecycleFiles") == 1
                     for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)))
    info = _BinInfo(ctypes.sizeof(_BinInfo))
    _shell32.SHQueryRecycleBinW(TEXT(root), ctypes.byref(info))
    # Windows writes the limit when the bin of a drive is first used; until then its own default is above 5 %.
    capacity = shutil.disk_usage(root).total // 20 if megabytes is None else megabytes * 1024 ** 2
    return BinState(capacity, info.bytes, is_off, megabytes is None)


def bin_folder(drive):
    """The folder that holds this user's items on a drive."""
    whoami = os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe")
    answer = subprocess.run([whoami, "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace",
                            creationflags=subprocess.CREATE_NO_WINDOW, check=True).stdout
    return os.path.join(drive + "\\", "$Recycle.Bin", next(csv.reader([answer.strip()]))[1])


def record_names(folder):
    try:
        return {name for name in os.listdir(folder) if name.upper().startswith("$I")}
    except FileNotFoundError:
        return set()  # nothing was ever deleted on this drive


def original_path(record):
    """The place an item came from, as its $I record tells it. None when the record cannot be read (yet)."""
    try:
        with open(record, "rb") as file:
            data = file.read()
    except OSError:
        return None
    version = int.from_bytes(data[:8], "little")
    if version == 2:  # Windows 10 and later: length, then text
        text = data[28:28 + 2 * int.from_bytes(data[24:28], "little")]
    elif version == 1:
        text = data[24:24 + 520]
    else:
        return None
    return text.decode("utf-16-le", "surrogatepass").split("\0")[0] or None
