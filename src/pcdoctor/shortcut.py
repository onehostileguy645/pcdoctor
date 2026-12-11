"""Ярлык Windows (.lnk) через COM IShellLink — без PowerShell и сторонних библиотек.

В ярлык записывается AppUserModelID: тогда закреплённый на панели задач значок и открытое
окно — одна кнопка, а не две.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path

from pcdoctor.gui.theme import APP_ID


class _Guid(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str) -> _Guid:
    t = text.strip("{}").replace("-", "")
    d4 = bytes.fromhex(t[16:])
    return _Guid(int(t[:8], 16), int(t[8:12], 16), int(t[12:16], 16), (ctypes.c_ubyte * 8)(*d4))


CLSID_SHELL_LINK = _guid("00021401-0000-0000-C000-000000000046")
IID_SHELL_LINK_W = _guid("000214F9-0000-0000-C000-000000000046")
IID_PERSIST_FILE = _guid("0000010b-0000-0000-C000-000000000046")
IID_PROPERTY_STORE = _guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99")
CLSCTX_INPROC_SERVER = 1
VT_LPWSTR = 31


class _PropertyKey(ctypes.Structure):
    _fields_ = [("fmtid", _Guid), ("pid", wintypes.DWORD)]


PKEY_APP_USER_MODEL_ID = _PropertyKey(_guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), 5)


class _PropVariant(ctypes.Structure):
    _fields_ = [
        ("vt", wintypes.USHORT),
        ("r1", wintypes.WORD),
        ("r2", wintypes.WORD),
        ("r3", wintypes.WORD),
        ("pwszVal", ctypes.c_wchar_p),
        ("pad", ctypes.c_void_p),
    ]


def _method(obj: ctypes.c_void_p, index: int, *argtypes):
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtable[index])


def _check(hr: int, what: str) -> None:
    if hr < 0:
        raise OSError(f"{what}: 0x{hr & 0xFFFFFFFF:08X}")


def _query(obj, iid) -> ctypes.c_void_p:
    out = ctypes.c_void_p()
    _check(
        _method(obj, 0, ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_void_p))(
            obj, ctypes.byref(iid), ctypes.byref(out)
        ),
        "QueryInterface",
    )
    return out


def _release(obj) -> None:
    if obj:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
            ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[2]
        )(obj)


def create_shortcut(
    lnk: Path,
    target: Path,
    arguments: str = "",
    icon: Path | None = None,
    workdir: Path | None = None,
    description: str = "",
    app_id: str = APP_ID,
) -> None:
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    link = ctypes.c_void_p()
    store = persist = None
    try:
        _check(
            ole32.CoCreateInstance(
                ctypes.byref(CLSID_SHELL_LINK),
                None,
                CLSCTX_INPROC_SERVER,
                ctypes.byref(IID_SHELL_LINK_W),
                ctypes.byref(link),
            ),
            "CoCreateInstance",
        )
        _check(_method(link, 20, ctypes.c_wchar_p)(link, str(target)), "SetPath")
        _check(_method(link, 11, ctypes.c_wchar_p)(link, arguments), "SetArguments")
        if description:
            _check(_method(link, 7, ctypes.c_wchar_p)(link, description), "SetDescription")
        if workdir:
            _check(_method(link, 9, ctypes.c_wchar_p)(link, str(workdir)), "SetWorkingDirectory")
        if icon:
            _check(
                _method(link, 17, ctypes.c_wchar_p, ctypes.c_int)(link, str(icon), 0),
                "SetIconLocation",
            )
        store = _query(link, IID_PROPERTY_STORE)
        value = _PropVariant(vt=VT_LPWSTR, pwszVal=app_id)
        _check(
            _method(store, 6, ctypes.POINTER(_PropertyKey), ctypes.POINTER(_PropVariant))(
                store, ctypes.byref(PKEY_APP_USER_MODEL_ID), ctypes.byref(value)
            ),
            "SetValue",
        )
        _check(_method(store, 7)(store), "Commit")
        persist = _query(link, IID_PERSIST_FILE)
        lnk.parent.mkdir(parents=True, exist_ok=True)
        _check(
            _method(persist, 6, ctypes.c_wchar_p, wintypes.BOOL)(persist, str(lnk), True),
            "Save",
        )
    finally:
        _release(persist)
        _release(store)
        _release(link)
        ole32.CoUninitialize()
