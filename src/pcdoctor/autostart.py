"""Автозапуск фонового наблюдения через Планировщик заданий Windows.

Включается только командой `autostart on` и только после явного «да» пользователя.
Задача — одна, для текущего пользователя, без прав администратора: запуск при входе в
Windows, без ограничения по времени и с работой от батареи. Удаляется `autostart off`.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

TASK_NAME = "pcdoctor"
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
    if getattr(sys, "frozen", False):  # собранный pcdoctor.exe
        return str(exe), "app --tray"
    pythonw = exe.with_name("pythonw.exe")  # pythonw — без окна консоли
    return str(pythonw if pythonw.is_file() else exe), "-m pcdoctor app --tray"


def task_xml(program: str, arguments: str, user: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>pcdoctor: наблюдение за состоянием компьютера (только чтение). \
Отключить: pcdoctor autostart off</Description>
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


def is_enabled() -> bool:
    return _run("/Query", "/TN", TASK_NAME).returncode == 0


def enable() -> None:
    program, arguments = background_command()
    xml = task_xml(program, arguments, current_user())
    fd, path = tempfile.mkstemp(suffix=".xml")
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as f:
            f.write(xml)
        proc = _run("/Create", "/TN", TASK_NAME, "/XML", path, "/F")
    finally:
        Path(path).unlink(missing_ok=True)
    if proc.returncode != 0:
        raise AutostartError(_text(proc.stderr) or _text(proc.stdout) or "ошибка Планировщика")


def disable() -> bool:
    """Удалить задачу. False — её и не было."""
    if not is_enabled():
        return False
    proc = _run("/Delete", "/TN", TASK_NAME, "/F")
    if proc.returncode != 0:
        raise AutostartError(_text(proc.stderr) or "ошибка Планировщика")
    return True


EXPLAIN = """\
Автозапуск: pcdoctor будет сам включаться через минуту после входа в Windows и
раз в минуту записывать состояние компьютера (только чтение, ничего не меняет и
никуда не отправляет). Для этого в Планировщике заданий появится задача «pcdoctor».
Окна не будет — только значок возле часов. Выключить в любой момент: pcdoctor autostart off"""


def command(action: str, ask=input, out=print, assume_yes: bool = False) -> int:
    try:
        if action == "status":
            out("Автозапуск включён." if is_enabled() else "Автозапуск выключен.")
            return 0
        if action == "off":
            out(
                "Автозапуск выключен, задача удалена."
                if disable()
                else "Автозапуск и так выключен."
            )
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
        out("Автозапуск включён. Выключить: pcdoctor autostart off")
        return 0
    except AutostartError as e:
        out(f"Не получилось: {e}")
        return 1
