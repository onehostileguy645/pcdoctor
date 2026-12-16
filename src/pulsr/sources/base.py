"""Интерфейсы источников и общие типы данных.

Источник либо возвращает данные, либо бросает Unavailable с понятной причиной.
Любое другое исключение тоже перехватывается при сборе снимка, но считается ошибкой.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

NVIDIA_VENDOR_ID = 0x10DE


class Unavailable(Exception):  # noqa: N818 — это не ошибка, а «данных нет»
    """Данных нет по понятной причине. Текст показывается пользователю."""


@dataclass
class MemoryReading:
    ram_total_gb: float
    ram_used_gb: float
    ram_percent: float
    swap_total_gb: float
    swap_used_gb: float
    swap_percent: float


@dataclass
class DiskSpace:
    mount: str
    total_gb: float
    free_gb: float
    used_percent: float


@dataclass
class GpuCounters:
    """Данные счётчиков Windows по одной видеокарте."""

    name: str
    vendor_id: int
    load_percent: float | None
    dedicated_used_mb: float | None
    dedicated_total_mb: float | None
    shared_used_mb: float | None


@dataclass
class GpuPower:
    """Состояние питания видеокарты: 0 — работает (D0), 3 — спит (D3)."""

    name: str
    vendor_id: int | None
    d_state: int | None


@dataclass
class NvidiaReading:
    name: str
    temperature_c: float | None
    load_percent: float | None
    vram_used_mb: float | None
    vram_total_mb: float | None
    max_operating_c: float | None = None  # пороги, которые сообщает сама видеокарта
    slowdown_c: float | None = None


@dataclass
class LhmReading:
    cpu_temp_c: float | None
    gpu_temps_c: dict[str, float]
    tjmax_c: float | None = None  # температура + «Distance to TjMax»


@dataclass
class DiskHealth:
    name: str
    media: str | None
    health: str | None  # Healthy / Warning / Unhealthy / Unknown
    temperature_c: float | None = None
    wear_percent: float | None = None
    power_on_hours: int | None = None
    read_errors: int | None = None
    note: str | None = None
    temperature_max_c: float | None = None  # предельная рабочая температура по данным диска


class SystemSource(Protocol):
    def cpu_per_core(self) -> list[float]: ...
    def memory(self) -> MemoryReading: ...
    def disk_spaces(self) -> list[DiskSpace]: ...
    def uptime_seconds(self) -> float: ...


class ThermalZoneSource(Protocol):
    def read(self) -> list[float]:
        """Температуры ACPI-зон в °C."""
        ...


class GpuCountersSource(Protocol):
    def read(self) -> list[GpuCounters]: ...


class GpuPowerSource(Protocol):
    def read(self) -> list[GpuPower]: ...


class NvidiaSource(Protocol):
    def read(self) -> list[NvidiaReading]: ...


class LhmSource(Protocol):
    def read(self) -> LhmReading: ...


class DiskHealthSource(Protocol):
    def read(self) -> list[DiskHealth]: ...
