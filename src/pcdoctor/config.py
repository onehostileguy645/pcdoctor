"""Чтение настроек из TOML-файла.

Если файла нет или он повреждён, используются значения по умолчанию:
программа не должна падать из-за конфига.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


def app_dir() -> Path:
    """Папка программы с данными пользователя: %LOCALAPPDATA%\\pcdoctor."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "pcdoctor"


def default_config_path() -> Path:
    return app_dir() / "config.toml"


@dataclass
class Config:
    language: str = ""  # "ru", "uk", "en" или "uz"; обычно язык выбирают в окне (settings.json)
    log_level: str = "INFO"
    log_max_bytes: int = 1_000_000
    log_backup_count: int = 3
    ai_enabled: bool = False  # прямой вызов ИИ; пока только заглушка


def load_config(path: Path | None = None) -> tuple[Config, str | None]:
    """Загрузить конфиг. Возвращает (конфиг, текст ошибки или None)."""
    path = path or default_config_path()
    cfg = Config()
    if not path.is_file():
        return cfg, None
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        return cfg, f"Не удалось прочитать {path}: {e}"

    try:
        general = data.get("general", {})
        logging_ = data.get("logging", {})
        ai = data.get("ai", {})
        loaded = Config(
            language=str(general.get("language", cfg.language)),
            log_level=str(logging_.get("level", cfg.log_level)).upper(),
            log_max_bytes=int(logging_.get("max_bytes", cfg.log_max_bytes)),
            log_backup_count=int(logging_.get("backup_count", cfg.log_backup_count)),
            ai_enabled=ai.get("enabled", cfg.ai_enabled) is True,
        )
    except (AttributeError, TypeError, ValueError) as e:
        return cfg, f"Ошибка в настройках {path}: {e}"
    return loaded, None
