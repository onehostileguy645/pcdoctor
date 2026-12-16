"""Переход со старого имени: до версии 3.0 программа называлась pcdoctor.

Установка Pulsr (и обновление, которое приходит в старую копию) находит старую программу и
переносит всё к себе: историю и настройки, ярлык на рабочем столе, автозапуск. Потом убирает
старые ярлыки, запись в «Приложениях» и (после выхода) старые папки. Ничего не найдено —
ничего не делает.
"""

from __future__ import annotations

import logging
import os
import shutil
import winreg
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

OLD_NAME = "pcdoctor"
OLD_UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\pcdoctor"
# Что переносим из старой папки данных. Журналы и распакованные обновления — нет.
DATA_FILES = ("history.db", "history.db-wal", "history.db-shm", "settings.json",
              "config.toml", "rules.toml")  # fmt: skip


def _local() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")


def _roaming() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


def old_install_dir() -> Path:
    return _local() / "Programs" / OLD_NAME


def old_data_dir() -> Path:
    return _local() / OLD_NAME


def _programs() -> Path:
    return _roaming() / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def old_start_menu_link() -> Path:
    return _programs() / f"{OLD_NAME}.lnk"


def old_startup_link() -> Path:
    return _programs() / "Startup" / f"{OLD_NAME}.lnk"


def old_desktop_link() -> Path:
    from pulsr import install

    return install.desktop_link().with_name(f"{OLD_NAME}.lnk")


@dataclass
class Found:
    found: bool = False
    desktop: bool = False
    autostart: bool = False


def detect() -> Found:
    """Был ли установлен pcdoctor и что у него было включено."""
    try:
        found = old_install_dir().is_dir() or old_data_dir().is_dir()
        if not found:
            return Found()
        return Found(True, old_desktop_link().is_file(), old_startup_link().is_file())
    except OSError:
        log.exception("Не удалось проверить старый pcdoctor")
        return Found()


def stop() -> None:
    """Закрыть работающий pcdoctor (окно, значок, фоновое наблюдение): иначе его файлы заняты."""
    from pulsr import install

    try:
        install._stop_installed_copies(old_install_dir())
    except Exception:
        log.exception("Старый pcdoctor не закрыт")


def move_data(old: Path | None = None, new: Path | None = None) -> list[str]:
    """Скопировать историю и настройки в новую папку. Уже есть своя история — не трогаем.
    Возвращает имена перенесённых файлов."""
    from pulsr.config import app_dir

    old, new = old or old_data_dir(), new or app_dir()
    if not old.is_dir() or (new / "history.db").exists():
        return []
    new.mkdir(parents=True, exist_ok=True)
    moved = []
    for name in DATA_FILES:
        if (old / name).is_file():
            try:
                shutil.copy2(old / name, new / name)
                moved.append(name)
            except OSError:
                log.exception("Не перенесён %s", name)
    return moved


def cleanup() -> None:
    """Перенести данные, убрать ярлыки и запись старой программы, а её папки — после выхода."""
    from pulsr import install

    log.info("Переход с pcdoctor: перенесено %s", move_data() or "ничего")
    for link in (old_start_menu_link(), old_desktop_link(), old_startup_link()):
        try:
            link.unlink(missing_ok=True)
        except OSError:
            log.exception("Не удалён ярлык %s", link)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, OLD_UNINSTALL_KEY)
    except OSError:
        pass
    install._remove_after_exit([d for d in (old_install_dir(), old_data_dir()) if d.exists()])
