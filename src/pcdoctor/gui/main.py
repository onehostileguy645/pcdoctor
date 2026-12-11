"""Запуск окна: один экземпляр, чёткий текст на HiDPI, свой значок на панели задач."""

from __future__ import annotations

import ctypes
import logging
from pathlib import Path

log = logging.getLogger(__name__)

MUTEX_NAME = "Local\\pcdoctor-app-window"
ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9


def _already_running() -> bool:
    """Именованный мьютекс Windows: живёт, пока открыто окно, и исчезает вместе с процессом."""
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        _already_running.handle = handle  # держим до конца процесса
        return kernel32.GetLastError() == ERROR_ALREADY_EXISTS
    except (OSError, AttributeError):
        return False


def _focus_existing(title: str) -> bool:
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return False
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True
    except (OSError, AttributeError):
        return False


def run_app(db_path: Path | None = None) -> int:
    import tkinter as tk

    from pcdoctor.gui import theme
    from pcdoctor.gui.window import TITLE, App

    if db_path is None and _already_running():
        _focus_existing(TITLE)
        return 0
    theme.make_dpi_aware()
    theme.set_app_id()
    root = tk.Tk()
    root.withdraw()
    try:
        App(root, db_path=db_path)
    except Exception:
        log.exception("Окно не открылось")
        root.destroy()
        raise
    root.deiconify()
    root.mainloop()
    return 0
