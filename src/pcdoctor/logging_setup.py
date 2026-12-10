"""Логирование в файл с ротацией."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from pcdoctor.config import Config, app_dir


def setup_logging(cfg: Config, log_dir: Path | None = None) -> Path | None:
    """Включить запись лога в файл. Возвращает путь к файлу или None, если писать некуда."""
    root = logging.getLogger()
    root.setLevel(logging.getLevelNamesMapping().get(cfg.log_level, logging.INFO))
    log_dir = log_dir or app_dir() / "logs"
    log_file = log_dir / "pcdoctor.log"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_file,
            maxBytes=cfg.log_max_bytes,
            backupCount=cfg.log_backup_count,
            encoding="utf-8",
        )
    except OSError:
        # Нет прав или диск недоступен — работаем без файла лога, но не падаем.
        root.addHandler(logging.NullHandler())
        return None
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    return log_file
