"""Установка и удаление Pulsr — как у обычного приложения, без прав администратора.

Установка (только по нажатию «Установить» в окне):
  * копирует программу в %LOCALAPPDATA%\\Programs\\Pulsr;
  * создаёт ярлык в меню «Пуск» и, если отмечено, на рабочем столе;
  * добавляет Pulsr в «Параметры → Приложения», откуда его можно удалить;
  * включает фоновое наблюдение при входе в Windows, только если отмечено.

Удаление убирает всё это. История наблюдений удаляется, только если отмечено.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import winreg
from dataclasses import dataclass
from pathlib import Path

from pulsr import __version__, legacy

log = logging.getLogger(__name__)

APP_NAME = "Pulsr"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Pulsr"
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008


def _local() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")


def _roaming() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


def install_dir() -> Path:
    return _local() / "Programs" / APP_NAME


def start_menu_link() -> Path:
    return _roaming() / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{APP_NAME}.lnk"


def desktop_link() -> Path:
    try:
        import ctypes

        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_DESKTOPDIRECTORY = 0x10: настоящая папка «Рабочий стол» (может быть в OneDrive)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0:
            return Path(buf.value) / f"{APP_NAME}.lnk"
    except (OSError, AttributeError):
        pass
    return Path.home() / "Desktop" / f"{APP_NAME}.lnk"


def package_root() -> Path | None:
    """Папка распакованной сборки (в ней python\\ и app\\), если запущены из неё."""
    exe = Path(sys.executable).resolve()
    root = exe.parent.parent
    if (root / "python").is_dir() and (root / "app" / "pulsr").is_dir():
        return root
    return None


def installed_python(root: Path) -> Path:
    return root / "python" / "pythonw.exe"


def installed_icon(root: Path) -> Path:
    return root / "app" / "pulsr" / "assets" / "pulsr.ico"


def is_installed() -> bool:
    return installed_python(install_dir()).is_file()


def running_from_install() -> bool:
    root = package_root()
    return root is not None and root.resolve() == install_dir().resolve()


@dataclass
class Options:
    desktop: bool = True
    autostart: bool = False


def _dir_size_kb(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) // 1024


def install(options: Options, progress=lambda text: None) -> Path:
    """Скопировать сборку и создать ярлыки. Возвращает путь к pythonw.exe установленной копии."""
    from pulsr.shortcut import create_shortcut

    source = package_root()
    if source is None:
        raise RuntimeError("Установка возможна только из распакованного архива Pulsr.")
    target = install_dir()
    previous = legacy.detect()  # стоял pcdoctor (до 3.0) — забрать его ярлык и автозапуск
    options.desktop = options.desktop or previous.desktop
    options.autostart = options.autostart or previous.autostart
    if previous.found:
        legacy.stop()
    if source.resolve() != target.resolve():
        progress("copy")
        # Обновление: сначала закрыть работающий Pulsr (окно, значок возле часов), иначе
        # Windows не даст заменить его файлы и установка оборвётся на середине.
        _stop_installed_copies()
        for old in ("app", "python"):  # старую версию убираем целиком, чтобы не было лишнего
            if (target / old).exists():
                try:
                    shutil.rmtree(target / old)
                except OSError:
                    log.warning("Старые файлы %s убраны не полностью, копирую поверх", old)
        target.mkdir(parents=True, exist_ok=True)
        try:
            for part in ("python", "app"):
                shutil.copytree(source / part, target / part, dirs_exist_ok=True)
        except (shutil.Error, OSError) as e:
            log.exception("Файлы не скопированы")
            raise RuntimeError("часть файлов занята другой программой") from e
        for extra in ("README.md", "README.ru.md"):
            if (source / extra).is_file():
                shutil.copy2(source / extra, target / extra)

    progress("shortcuts")
    py, icon = installed_python(target), installed_icon(target)
    link_args = {
        "target": py,
        "arguments": "-m pulsr",
        "icon": icon,
        "workdir": target,
        "description": "Pulsr — здоровье компьютера",
    }
    create_shortcut(start_menu_link(), **link_args)
    if options.desktop:
        create_shortcut(desktop_link(), **link_args)

    progress("register")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        values = {
            "DisplayName": APP_NAME,
            "DisplayVersion": __version__,
            "Publisher": APP_NAME,
            "DisplayIcon": str(icon),
            "InstallLocation": str(target),
            "UninstallString": f'"{py}" -m pulsr uninstall',
        }
        for name, value in values.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
        for name in ("NoModify", "NoRepair"):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, _dir_size_kb(target))

    if previous.found:
        legacy.cleanup()

    if options.autostart:
        progress("autostart")
        # Автозапуск должен указывать на установленную копию, а не на архив.
        subprocess.run(
            [str(target / "python" / "python.exe"), "-m", "pulsr", "autostart", "on", "--yes"],
            capture_output=True,
            timeout=60,
            creationflags=CREATE_NO_WINDOW,
        )
    return py


def uninstall(remove_data: bool) -> None:
    """Убрать ярлыки, автозапуск, запись в «Приложениях» и (после выхода) саму папку."""
    from pulsr import autostart

    try:
        if autostart.is_enabled():
            autostart.disable()
    except Exception:
        log.exception("Автозапуск не выключен")
    _stop_installed_copies()
    for link in (start_menu_link(), desktop_link()):
        link.unlink(missing_ok=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    folders = [install_dir()]
    if remove_data:
        from pulsr.config import app_dir

        folders.append(app_dir())
    _remove_after_exit([f for f in folders if f.exists()])


def _remove_after_exit(folders: list[Path]) -> None:
    """Папку, из которой запущен этот Python, удалить изнутри нельзя: удалит cmd.exe,
    когда процесс завершится (пауза 3 секунды)."""
    own = (APP_NAME.lower(), legacy.OLD_NAME)
    folders = [f for f in folders if f.name.lower() in own and len(f.parts) > 3]  # только свои
    if not folders:
        return
    subprocess.Popen(
        removal_command(folders),
        creationflags=CREATE_NO_WINDOW,
        close_fds=True,
    )


def removal_command(folders: list[Path]) -> str:
    """Строка для cmd.exe. Именно строка, а не список: Python экранирует кавычки внутри
    списка как \\", а cmd.exe такого не понимает. /s — cmd снимает только внешние кавычки."""
    cmd = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe"
    parts = " & ".join(f'rmdir /s /q "{f}"' for f in folders)
    return f'"{cmd}" /d /s /c "ping -n 4 127.0.0.1 >nul & {parts}"'


def _stop_installed_copies(folder: Path | None = None) -> None:
    """Закрыть запущенные копии Pulsr из папки установки (окно, фоновое наблюдение):
    иначе Windows не даст удалить их файлы."""
    import psutil

    root = str((folder or install_dir()).resolve()).lower() + os.sep
    me = os.getpid()
    for proc in psutil.process_iter(["pid", "exe"]):
        exe = (proc.info.get("exe") or "").lower()
        if proc.info["pid"] != me and exe.startswith(root):
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except psutil.Error:
                pass


def cleanup_temp_source() -> None:
    """Если установку запустили из временной распаковки (%TEMP%\\pulsr-setup), убрать её
    после выхода: 50 МБ во временной папке ни к чему."""
    source = package_root()
    temp = Path(os.environ.get("TEMP", "")) / "pulsr-setup"
    if source is not None and temp.name and source.parent.resolve() == temp.resolve():
        _remove_after_exit([source])
