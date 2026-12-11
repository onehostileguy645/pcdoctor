"""Настройки окна, которые человек меняет сам (тема, показана ли подсказка про значок).

Файл %LOCALAPPDATA%\\pcdoctor\\settings.json. Испорченный файл не роняет программу:
тогда просто используются значения по умолчанию.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from pcdoctor.config import app_dir

log = logging.getLogger(__name__)


def settings_path() -> Path:
    return app_dir() / "settings.json"


def load(path: Path | None = None) -> dict:
    path = path or settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data: dict, path: Path | None = None) -> None:
    path = path or settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        log.exception("Настройки не сохранены")


def get(key: str, default=None, path: Path | None = None):
    return load(path).get(key, default)


def put(key: str, value, path: Path | None = None) -> None:
    data = load(path)
    data[key] = value
    save(data, path)


def theme(path: Path | None = None) -> str:
    """'light', 'dark' или 'system' (как в Windows, пока человек не выбрал сам)."""
    value = get("theme", "system", path)
    return value if value in ("light", "dark") else "system"
