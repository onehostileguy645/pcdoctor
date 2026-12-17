"""Что за компьютер: процессор, видеокарты, память, Windows — для карточки «Этот компьютер».

Всё читается быстро и без прав администратора: название процессора и версия Windows — из
реестра, видеокарты — из описаний DirectX (устройство не создаётся), память — psutil.
Чего-то нет — просто пропускаем, программа не падает.
"""

from __future__ import annotations

import re
import winreg
from dataclasses import dataclass, field
from functools import lru_cache

GB = 1024**3


@dataclass
class PcInfo:
    cpu: str | None = None
    gpus: list[tuple[str, float | None]] = field(default_factory=list)  # название, ГБ своей памяти
    ram_gb: float | None = None
    windows: str | None = None


def clean(name: str) -> str:
    """Убрать «(R)» и «(TM)» — для человека это шум."""
    return " ".join(re.sub(r"\((R|TM|tm|r)\)", "", name).split())


def short_cpu(name: str | None) -> str:
    """«12th Gen Intel(R) Core(TM) i7-12650H» → «Intel Core i7-12650H»."""
    if not name:
        return ""
    name = re.sub(r"\((R|TM|tm|r)\)", "", name)
    name = re.sub(r"\b\d+(st|nd|rd|th) Gen\b", "", name)
    name = re.sub(r"@.*$", "", name)  # частота
    name = re.sub(r"\b(CPU|Processor)\b", "", name)
    name = re.sub(r"\bwith Radeon.*$", "", name)  # «… with Radeon Graphics»
    name = re.sub(r"\b\d+-Core\b", "", name)
    return " ".join(name.split())[:40]


def windows_name(build: int | None, display: str | None) -> str:
    """Windows 11 до сих пор пишет в ProductName «Windows 10» — различаем по номеру сборки."""
    base = "Windows 11" if build and build >= 22000 else "Windows 10"
    return f"{base} {display}".strip() if display else base


def _read_windows() -> str | None:
    try:
        key = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:

            def value(name: str) -> str | None:
                try:
                    return str(winreg.QueryValueEx(k, name)[0])
                except OSError:
                    return None

            build = value("CurrentBuild") or value("CurrentBuildNumber")
            display = value("DisplayVersion") or value("ReleaseId")
        return windows_name(int(build) if build and build.isdigit() else None, display)
    except OSError:
        return None


def _read_gpus() -> list[tuple[str, float | None]]:
    try:
        from pulsr.sources.pdh import list_adapters

        seen, out = set(), []
        for name, _vendor, vram, _luid in list_adapters():
            if name and name not in seen:
                seen.add(name)
                out.append((clean(name), round(vram / GB, 1) if vram >= GB // 2 else None))
        return out
    except Exception:
        return []


@lru_cache(maxsize=1)
def read() -> PcInfo:
    import psutil

    from pulsr.runner import cpu_name

    try:
        ram = psutil.virtual_memory().total / GB
    except Exception:
        ram = None
    return PcInfo(cpu=cpu_name(), gpus=_read_gpus(), ram_gb=ram, windows=_read_windows())
