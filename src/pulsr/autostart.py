"""Автозапуск Pulsr при входе в Windows.

Ярлык «Pulsr» в папке «Автозагрузка» текущего пользователя (без прав администратора).
Так программа видна там, где люди её ищут: Диспетчер задач → «Автозагрузка» и
Параметры → Приложения → Автозагрузка, — и там же её можно выключить.
Раньше (до 2.6) для этого была задача Планировщика: её убираем и переносим на ярлык.
Включается только после явного «да» пользователя. Выключается `autostart off`.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

LINK_NAME = "Pulsr"
TASK_NAME = "pcdoctor"  # задача Планировщика из версий до 2.6 (тогда программа звалась pcdoctor)
CREATE_NO_WINDOW = 0x08000000


class AutostartError(Exception):
    pass


def _schtasks() -> str:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return str(Path(root) / "System32" / "schtasks.exe")


def background_command() -> tuple[str, str]:
    """(программа, аргументы) для запуска наблюдения без окна."""
    exe = Path(sys.executable)
    # Приложение стартует сразу в значок возле часов: наблюдает и видно, что оно работает.
    if getattr(sys, "frozen", False):  # собранный Pulsr.exe
        return str(exe), "app --tray"
    pythonw = exe.with_name("pythonw.exe")  # pythonw — без окна консоли
    return str(pythonw if pythonw.is_file() else exe), "-m pulsr app --tray"


def task_xml(program: str, arguments: str, user: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Pulsr: наблюдение за состоянием компьютера (только чтение). \
Отключить: Pulsr autostart off</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{escape(user)}</UserId>
      <Delay>PT1M</Delay>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <StartWhenAvailable>false</StartWhenAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd></IdleSettings>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(program)}</Command>
      <Arguments>{escape(arguments)}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def _run(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            [_schtasks(), *args],
            capture_output=True,
            timeout=30,
            creationflags=CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AutostartError(f"Планировщик заданий не ответил: {e}") from e


def _text(raw: bytes) -> str:
    for enc in ("utf-8", "cp866", "cp1251"):
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("ascii", errors="replace").strip()


def current_user() -> str:
    domain = os.environ.get("USERDOMAIN", "")
    user = os.environ.get("USERNAME", "")
    return f"{domain}\\{user}" if domain else user


def startup_link() -> Path:
    roaming = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(roaming, "Microsoft", "Windows", "Start Menu", "Programs", "Startup",
                f"{LINK_NAME}.lnk")  # fmt: skip


def _task_exists() -> bool:
    try:
        return _run("/Query", "/TN", TASK_NAME).returncode == 0
    except AutostartError:
        return False


def _remove_task() -> None:
    if _task_exists():
        _run("/Delete", "/TN", TASK_NAME, "/F")


def is_enabled() -> bool:
    return startup_link().is_file() or _task_exists()


def enable() -> None:
    from pulsr.shortcut import create_shortcut

    program, arguments = background_command()
    exe = Path(program)
    root = exe.parent.parent  # …\Pulsr\python\pythonw.exe → …\Pulsr
    icon = root / "app" / "pulsr" / "assets" / "pulsr.ico"
    if not icon.is_file():
        icon = Path(__file__).with_name("assets") / "pulsr.ico"
    try:
        create_shortcut(startup_link(), target=exe, arguments=arguments,
                        icon=icon if icon.is_file() else None, workdir=root,
                        description="Pulsr — здоровье компьютера")  # fmt: skip
    except OSError as e:
        raise AutostartError(f"не получилось создать ярлык автозагрузки: {e}") from e
    try:
        _remove_task()  # старый способ — не нужен, иначе запустится дважды
    except AutostartError:
        pass


def disable() -> bool:
    """Убрать автозапуск. False — его и не было."""
    if not is_enabled():
        return False
    startup_link().unlink(missing_ok=True)
    _remove_task()
    return True


def migrate() -> bool:
    """Была задача Планировщика (до 2.6) — заменить на ярлык в «Автозагрузке».
    True — перенесли."""
    if startup_link().is_file() or not _task_exists():
        return False
    enable()
    return True


EXPLAIN = """\
Автозапуск: Pulsr будет сам включаться при входе в Windows и
раз в минуту записывать состояние компьютера (только чтение, ничего не меняет и
никуда не отправляет). Для этого в папке «Автозагрузка» появится ярлык «Pulsr».
Окна не будет — только значок возле часов. Выключить в любой момент: Pulsr autostart off"""


def command(action: str, ask=input, out=print, assume_yes: bool = False) -> int:
    try:
        if action == "status":
            out("Автозапуск включён." if is_enabled() else "Автозапуск выключен.")
            return 0
        if action == "off":
            out("Автозапуск выключен, ярлык удалён." if disable() else "Автозапуск и так выключен.")
            return 0
        out(EXPLAIN)
        if not assume_yes:
            try:
                answer = ask("Включить автозапуск? Напишите «да» и нажмите Enter: ")
            except (EOFError, OSError, RuntimeError):
                answer = ""
            if answer.strip().lower() not in ("да", "д", "yes", "y", "ha"):
                out("Ничего не изменено.")
                return 1
        enable()
        out("Автозапуск включён. Выключить: Pulsr autostart off")
        return 0
    except AutostartError as e:
        out(f"Не получилось: {e}")
        return 1
