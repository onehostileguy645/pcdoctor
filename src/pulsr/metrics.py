"""Имена метрик в истории — общие для сборщика и правил."""

from __future__ import annotations

import re

CPU_LOAD = "cpu.load"
CPU_TEMP = "cpu.temp"
BOARD_TEMP = "board.temp"
PASSIVE_LIMIT = "thermal.passive_min"  # минимальный % Passive Limit по ACPI-зонам
PERF_LIMIT = "cpu.perf_limit"
RAM = "ram.percent"
SWAP = "swap.percent"
BATTERY = "battery.percent"  # заряд батареи ноутбука
BATTERY_HEALTH = "battery.health"  # ёмкость относительно новой, %; раз в час

DISK_PREFIX = "disk."
GPU_PREFIX = "gpu."


def disk(mount: str, what: str) -> str:
    """what: free_percent, free_gb."""
    return f"{DISK_PREFIX}{mount}.{what}"


def gpu(slug: str, what: str) -> str:
    """what: load, temp, vram_percent, d_state."""
    return f"{GPU_PREFIX}{slug}.{what}"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "gpu"


def split(metric: str) -> tuple[str, str, str] | None:
    """'disk.C:.free_percent' -> ('disk', 'C:', 'free_percent')."""
    parts = metric.split(".")
    if len(parts) != 3:
        return None
    return parts[0], parts[1], parts[2]
