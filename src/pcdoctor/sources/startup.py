"""Что запускается вместе с Windows — только чтение реестра и папок «Автозагрузка».

Те же места, что показывает «Параметры → Приложения → Автозагрузка»: разделы Run в реестре
и папки Startup. Выключено ли — из StartupApproved (туда пишет сама Windows, когда человек
выключает программу в Параметрах или Диспетчере задач). pcdoctor ничего не меняет.
"""

from __future__ import annotations

import os
import re
import winreg
from dataclasses import dataclass
from pathlib import Path

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"


@dataclass
class StartupItem:
    name: str  # понятное название (из описания файла), иначе имя записи
    enabled: bool
    command: str  # для отчёта и подсказки; в окне не показывается


def _values(root, path: str) -> list[tuple[str, object]]:
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ) as key:
            out, i = [], 0
            while True:
                try:
                    name, value, _kind = winreg.EnumValue(key, i)
                except OSError:
                    return out
                out.append((name, value))
                i += 1
    except OSError:
        return []


def _approved(root, sub: str) -> dict[str, bool]:
    """Первый байт: чётный — включено, нечётный — выключено (так пишет Windows)."""
    out = {}
    for name, value in _values(root, f"{APPROVED}\\{sub}"):
        if isinstance(value, bytes) and value:
            out[name.lower()] = value[0] % 2 == 0
    return out


def exe_of(command: str) -> str:
    """Путь к программе из строки запуска: в кавычках или до «.exe»."""
    command = os.path.expandvars(command.strip())
    if command.startswith('"'):
        return command[1:].split('"', 1)[0]
    m = re.match(r"(.+?\.exe)\b", command, re.IGNORECASE)
    return m.group(1) if m else command.split(" ", 1)[0]


def _is_windows_part(exe: str) -> bool:
    windir = os.environ.get("SystemRoot", r"C:\Windows").lower()
    return exe.lower().startswith(windir)


def read_startup(friendly=None) -> list[StartupItem]:
    """Включённые сначала. friendly(exe, запасное имя) -> название; по умолчанию — имя записи."""
    items: list[StartupItem] = []
    seen: set[str] = set()
    sources = [
        (winreg.HKEY_CURRENT_USER, RUN, "Run"),
        (winreg.HKEY_LOCAL_MACHINE, RUN, "Run"),
        (winreg.HKEY_LOCAL_MACHINE, RUN32, "Run32"),
    ]
    for root, path, approved_key in sources:
        approved = _approved(root, approved_key)
        for name, value in _values(root, path):
            if not isinstance(value, str) or not value.strip():
                continue
            exe = exe_of(value)
            if _is_windows_part(exe):
                continue
            label = friendly(exe, name) if friendly else name
            key = label.lower()
            if key in seen:
                continue
            seen.add(key)
            items.append(StartupItem(label, approved.get(name.lower(), True), value))
    folders = [
        (winreg.HKEY_CURRENT_USER, Path(os.environ.get("APPDATA", "")) /
         r"Microsoft\Windows\Start Menu\Programs\Startup"),
        (winreg.HKEY_LOCAL_MACHINE, Path(os.environ.get("ProgramData", "")) /
         r"Microsoft\Windows\Start Menu\Programs\StartUp"),
    ]  # fmt: skip
    for root, folder in folders:
        approved = _approved(root, "StartupFolder")
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for f in entries:
            if f.name.lower() == "desktop.ini" or not f.is_file():
                continue
            label = f.stem
            if label.lower() in seen:
                continue
            seen.add(label.lower())
            items.append(StartupItem(label, approved.get(f.name.lower(), True), str(f)))
    return sorted(items, key=lambda i: (not i.enabled, i.name.lower()))
