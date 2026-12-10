"""Загрузка правил: стандартный rules.toml из пакета + пользовательские значения поверх."""

from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from pcdoctor.config import app_dir

log = logging.getLogger(__name__)


@dataclass
class CpuSpec:
    match: str
    tjmax: float
    source: str


@dataclass
class RulesConfig:
    sections: dict[str, dict[str, float]]
    cpus: list[CpuSpec] = field(default_factory=list)
    warning: str | None = None

    def get(self, section: str, key: str) -> float:
        return float(self.sections[section][key])

    def tjmax_for(self, cpu_name: str | None) -> CpuSpec | None:
        if not cpu_name:
            return None
        name = cpu_name.lower()
        return next((c for c in self.cpus if c.match.lower() in name), None)


def user_rules_path() -> Path:
    return app_dir() / "rules.toml"


def _default_data() -> dict:
    text = resources.files("pcdoctor").joinpath("rules.toml").read_text(encoding="utf-8")
    return tomllib.loads(text)


def _parse(data: dict) -> RulesConfig:
    sections = {
        name: {k: float(v) for k, v in values.items()}
        for name, values in data.items()
        if isinstance(values, dict)
    }
    cpus = [
        CpuSpec(str(c["match"]), float(c["tjmax"]), str(c.get("source", "")))
        for c in data.get("cpu", [])
    ]
    return RulesConfig(sections, cpus)


def load_rules(user_path: Path | None = None) -> RulesConfig:
    """Стандартные правила, поверх — пользовательские. Ошибка в файле пользователя не роняет."""
    default = _default_data()
    path = user_path or user_rules_path()
    if not path.is_file():
        return _parse(default)
    try:
        with path.open("rb") as f:
            user = tomllib.load(f)
        merged = {k: (dict(v) if isinstance(v, dict) else v) for k, v in default.items()}
        for name, values in user.items():
            if name == "cpu":
                # Свои спецификации проверяются раньше стандартных.
                merged["cpu"] = list(values) + list(default.get("cpu", []))
            elif isinstance(values, dict) and isinstance(merged.get(name), dict):
                merged[name].update(values)
        return _parse(merged)
    except (OSError, tomllib.TOMLDecodeError, KeyError, TypeError, ValueError) as e:
        warning = f"Ошибка в {path}: {e}. Использую стандартные правила."
        log.warning(warning)
        cfg = _parse(default)
        cfg.warning = warning
        return cfg
