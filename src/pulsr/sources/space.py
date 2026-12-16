"""Куда делось место: «Загрузки», корзина, временные файлы. Только подсчёт размеров.

Подсчёт идёт в фоновом потоке и ограничен по времени: огромная папка не подвешивает окно,
а показывается как «не меньше N».
"""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

GB = 1024**3
DOWNLOADS_ID = "374DE290-123F-4565-9164-39C4925E467B"


@dataclass
class FolderSize:
    key: str  # downloads / bin / temp
    bytes: int
    files: int
    complete: bool = True  # False — не успели досчитать, размер «не меньше»


def folder_size(path: Path, budget_s: float = 3.0) -> tuple[int, int, bool]:
    """(байт, файлов, досчитано ли). Ссылки и точки повторной обработки не обходим."""
    total = files = 0
    deadline = time.monotonic() + budget_s
    stack = [str(path)]
    while stack:
        if time.monotonic() > deadline:
            return total, files, False
        top = stack.pop()
        try:
            with os.scandir(top) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            if not e.stat(follow_symlinks=False).st_file_attributes & 0x400:
                                stack.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                            files += 1
                    except OSError:
                        continue
        except OSError:
            continue
    return total, files, True


class _BinInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong),
                ("i64NumItems", ctypes.c_longlong)]  # fmt: skip


def recycle_bin() -> tuple[int, int]:
    """(байт, файлов) во всех корзинах. Windows считает сама — быстро."""
    info = _BinInfo(cbSize=ctypes.sizeof(_BinInfo))
    hr = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
    if hr != 0:
        raise OSError(f"SHQueryRecycleBinW: 0x{hr & 0xFFFFFFFF:08X}")
    return int(info.i64Size), int(info.i64NumItems)


def downloads_dir() -> Path:
    """Настоящая папка «Загрузки» (её могли перенести на другой диск)."""
    try:
        # FOLDERID_Downloads
        guid = (ctypes.c_byte * 16).from_buffer_copy(_guid_bytes(DOWNLOADS_ID))
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None,
                                                      ctypes.byref(out)) == 0:  # fmt: skip
            path = Path(out.value)
            ctypes.windll.ole32.CoTaskMemFree(out)
            return path
    except (OSError, AttributeError, ValueError):
        pass
    return Path.home() / "Downloads"


def _guid_bytes(text: str) -> bytes:
    t = text.replace("-", "")
    d1, d2, d3 = int(t[:8], 16), int(t[8:12], 16), int(t[12:16], 16)
    return d1.to_bytes(4, "little") + d2.to_bytes(2, "little") + d3.to_bytes(2, "little") + \
        bytes.fromhex(t[16:])  # fmt: skip


def temp_dir() -> Path:
    return Path(os.environ.get("TEMP") or os.environ.get("TMP") or Path.home())


def read_space(budget_s: float = 3.0) -> list[FolderSize]:
    out = []
    for key, path in (("downloads", downloads_dir()), ("temp", temp_dir())):
        size, files, done = folder_size(path, budget_s)
        out.append(FolderSize(key, size, files, done))
    try:
        size, files = recycle_bin()
        out.append(FolderSize("bin", size, files))
    except (OSError, AttributeError):
        pass
    return sorted(out, key=lambda f: f.bytes, reverse=True)
