"""Какие программы сейчас нагружают компьютер — как вкладка «Процессы» в Диспетчере задач.

Процессы одной программы складываются (у Chrome их десятки). Название берём из описания
файла («Google Chrome», а не chrome.exe), как это делает Диспетчер задач. Только чтение:
ничего не закрываем и не меняем. В отчёт для ИИ список не попадает.
"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass
from functools import lru_cache

import psutil

MB = 1024**2
OWN = "pcdoctor"
# Служебное Windows, которое человеку ничего не скажет и закрывать которое не нужно.
HIDDEN = {
    "system idle process", "system", "registry", "memory compression", "secure system",
    "idle", "smss.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe",
    "fontdrvhost.exe", "dwm.exe", "winlogon.exe", "lsaiso.exe", "svchost.exe", "ctfmon.exe",
    "conhost.exe", "runtimebroker.exe", "sihost.exe", "taskhostw.exe", "dllhost.exe",
    "wudfhost.exe", "spoolsv.exe", "audiodg.exe", "searchindexer.exe", "wmiprvse.exe",
    "unsecapp.exe", "smartscreen.exe", "securityhealthservice.exe", "sgrmbroker.exe",
}  # fmt: skip


@dataclass
class AppUsage:
    name: str  # понятное название
    cpu: float  # % всего процессора, как в Диспетчере задач
    memory_mb: float
    processes: int


@lru_cache(maxsize=512)
def friendly_name(exe: str, fallback: str) -> str:
    """Описание файла (FileDescription) или имя без .exe."""
    name = fallback[:-4] if fallback.lower().endswith(".exe") else fallback
    if not exe:
        return name
    try:
        version = ctypes.WinDLL("version")
        size = version.GetFileVersionInfoSizeW(exe, None)
        if not size:
            return name
        buf = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(exe, 0, size, buf):
            return name
        ptr, length = ctypes.c_void_p(), wintypes.UINT()
        if not version.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(ptr),
                                      ctypes.byref(length)) or length.value < 4:  # fmt: skip
            return name
        lang, codepage = ctypes.cast(ptr, ctypes.POINTER(wintypes.WORD * 2)).contents
        key = f"\\StringFileInfo\\{lang:04x}{codepage:04x}\\FileDescription"
        if version.VerQueryValueW(buf, key, ctypes.byref(ptr), ctypes.byref(length)) and length:
            text = ctypes.wstring_at(ptr, length.value).strip("\x00 ").strip()
            if 2 <= len(text) <= 60:
                return text
    except (OSError, ValueError):
        pass
    return name


class _UnicodeString(ctypes.Structure):
    _fields_ = [("Length", ctypes.c_ushort), ("MaximumLength", ctypes.c_ushort),
                ("Buffer", ctypes.c_void_p)]  # fmt: skip


class _ProcessInfo(ctypes.Structure):
    """Начало SYSTEM_PROCESS_INFORMATION — нам нужны только эти поля."""

    _fields_ = [
        ("NextEntryOffset", ctypes.c_ulong),
        ("NumberOfThreads", ctypes.c_ulong),
        ("WorkingSetPrivateSize", ctypes.c_longlong),
        ("HardFaultCount", ctypes.c_ulong),
        ("NumberOfThreadsHighWatermark", ctypes.c_ulong),
        ("CycleTime", ctypes.c_ulonglong),
        ("CreateTime", ctypes.c_longlong),
        ("UserTime", ctypes.c_longlong),
        ("KernelTime", ctypes.c_longlong),
        ("ImageName", _UnicodeString),
        ("BasePriority", ctypes.c_long),
        ("UniqueProcessId", ctypes.c_void_p),
    ]


SYSTEM_PROCESS_INFORMATION = 5
STATUS_INFO_LENGTH_MISMATCH = 0xC0000004


def snapshot() -> dict[int, tuple[str, int, int]]:
    """{pid: (имя файла, время процессора в 100 нс, личная память в байтах)} — один вызов
    Windows на все процессы сразу (как у Диспетчера задач), без открытия каждого процесса."""
    ntdll = ctypes.WinDLL("ntdll")
    size = 512 * 1024
    for _ in range(6):
        buf = ctypes.create_string_buffer(size)
        need = ctypes.c_ulong(0)
        status = ntdll.NtQuerySystemInformation(SYSTEM_PROCESS_INFORMATION, buf, size,
                                                ctypes.byref(need)) & 0xFFFFFFFF  # fmt: skip
        if status == STATUS_INFO_LENGTH_MISMATCH:
            size = max(size * 2, need.value + 64 * 1024)
            continue
        if status != 0:
            raise OSError(f"NtQuerySystemInformation: 0x{status:08X}")
        break
    else:
        raise OSError("NtQuerySystemInformation: буфер не подошёл")
    result: dict[int, tuple[str, int, int]] = {}
    base = ctypes.addressof(buf)
    offset = 0
    while True:
        info = _ProcessInfo.from_address(base + offset)
        pid = info.UniqueProcessId or 0
        name = ""
        if info.ImageName.Buffer and info.ImageName.Length:
            name = ctypes.wstring_at(info.ImageName.Buffer, info.ImageName.Length // 2)
        result[pid] = (name, info.UserTime + info.KernelTime, info.WorkingSetPrivateSize)
        if not info.NextEntryOffset:
            break
        offset += info.NextEntryOffset
    return result


class AppsSampler:
    """Загрузка — разница времени процессора между двумя замерами. Память — личная рабочая
    (как столбец «Память» в Диспетчере задач)."""

    def __init__(self) -> None:
        self._cores = psutil.cpu_count() or 1
        self._prev: dict[int, int] = {}
        self._prev_at: float | None = None
        self._exe: dict[int, str] = {}
        self._own = {os.getpid()}
        try:  # окно из виртуального окружения запускается через pythonw-«посредника»
            parent = psutil.Process().parent()
            if parent is not None and parent.name().lower().startswith("python"):
                self._own.add(parent.pid)
        except (psutil.Error, OSError):
            pass

    def _exe_of(self, pid: int) -> str:
        if pid not in self._exe:
            try:
                self._exe[pid] = psutil.Process(pid).exe()
            except (psutil.Error, OSError):
                self._exe[pid] = ""
        return self._exe[pid]

    def read(self, top: int = 5) -> list[AppUsage]:
        import time

        now = time.monotonic()
        snap = snapshot()
        elapsed = (now - self._prev_at) if self._prev_at else 0.0
        groups: dict[str, list] = {}  # имя файла -> [cpu, память, процессов, pid]
        for pid, (name, cpu_time, mem) in snap.items():
            if not name or pid in (0, 4) or name.lower() in HIDDEN:
                continue
            cpu = 0.0
            if elapsed > 0 and pid in self._prev:
                delta = max(0, cpu_time - self._prev[pid]) / 1e7  # секунды
                cpu = delta / elapsed / self._cores * 100
            if pid in self._own:  # сама pcdoctor (и её запускающий pythonw) — под своим именем
                name = OWN
            g = groups.setdefault(name.lower(), [0.0, 0, 0, pid, name])
            g[0] += cpu
            g[1] += mem
            g[2] += 1
        self._prev = {pid: v[1] for pid, v in snap.items()}
        self._prev_at = now
        for pid in list(self._exe):
            if pid not in snap:
                del self._exe[pid]
        ranked = sorted(groups.values(), key=_weight, reverse=True)
        # python.exe и pythonw.exe, chrome-части и т. п. называются одинаково — сливаем
        merged: dict[str, list] = {}
        for g in ranked[: top * 3]:
            label = OWN if g[4] == OWN else friendly_name(self._exe_of(g[3]), g[4])
            m = merged.setdefault(label, [0.0, 0, 0])
            m[0] += g[0]
            m[1] += g[1]
            m[2] += g[2]
        out = sorted(merged.items(), key=lambda kv: _weight(kv[1]), reverse=True)[:top]
        return [AppUsage(label, min(100.0, m[0]), m[1] / MB, m[2]) for label, m in out]


def _weight(g: list) -> float:
    """Порядок списка: процессор важнее памяти (1 % процессора ≈ 2 ГБ памяти)."""
    return g[0] * 40 + g[1] / MB / 50
