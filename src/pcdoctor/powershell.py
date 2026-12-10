"""Запуск коротких PowerShell-скриптов с выводом в JSON."""

from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000


class PowerShellError(Exception):
    pass


def _powershell_exe() -> str:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    path = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(path)


def run_json(script: str, timeout: float = 30) -> object:
    """Выполнить скрипт и разобрать JSON из его вывода.

    Скрипт должен сам вывести JSON. Кодировка вывода — UTF-8.
    """
    full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8\n" + script
    encoded = base64.b64encode(full.encode("utf-16-le")).decode("ascii")
    try:
        proc = subprocess.run(
            [_powershell_exe(), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise PowerShellError(f"PowerShell не запустился: {e}") from e
    out = proc.stdout.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0 or not out:
        err = proc.stderr.decode("utf-8", errors="replace").strip()[:300]
        raise PowerShellError(f"PowerShell вернул код {proc.returncode}: {err}")
    try:
        return json.loads(out)
    except json.JSONDecodeError as e:
        raise PowerShellError(f"PowerShell вернул не JSON: {out[:200]}") from e
