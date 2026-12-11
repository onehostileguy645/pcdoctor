"""Снимок состояния компьютера.

Каждый источник опрашивается отдельно: если источник недоступен, соответствующее
поле остаётся None, а в notes записывается понятная причина. Снимок не падает никогда.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import TypeVar

from pcdoctor.sources.base import (
    NVIDIA_VENDOR_ID,
    DiskHealth,
    DiskHealthSource,
    DiskSpace,
    GpuCounters,
    GpuCountersSource,
    GpuPower,
    GpuPowerSource,
    LhmReading,
    LhmSource,
    MemoryReading,
    NvidiaReading,
    NvidiaSource,
    SystemSource,
    ThermalZoneSource,
    Unavailable,
)
from pcdoctor.sources.gpu_power import (
    NVIDIA_ASLEEP,
    NVIDIA_AWAKE,
    NVIDIA_UNKNOWN,
    nvidia_decision,
)

log = logging.getLogger(__name__)
T = TypeVar("T")

GPU_ASLEEP = "видеокарта отдыхает (выключена для экономии) — это нормально, не будили"
GPU_POWER_UNKNOWN = "не удалось проверить, спит ли видеокарта, поэтому её не опрашивали"
SOURCE_ERROR = "не удалось получить данные (подробности в журнале программы)"


@dataclass
class GpuInfo:
    name: str
    load_percent: float | None = None
    vram_used_mb: float | None = None
    vram_total_mb: float | None = None
    shared_used_mb: float | None = None
    temperature_c: float | None = None
    asleep: bool = False
    note: str | None = None


@dataclass
class Snapshot:
    taken_at: datetime
    cpu_per_core: list[float] | None = None
    cpu_temp_c: float | None = None
    board_temp_c: float | None = None
    memory: MemoryReading | None = None
    disks: list[DiskSpace] | None = None
    uptime_seconds: float | None = None
    gpus: list[GpuInfo] | None = None
    disk_health: list[DiskHealth] | None = None
    # поле -> причина, почему данных нет
    notes: dict[str, str] = field(default_factory=dict)

    @property
    def cpu_total(self) -> float | None:
        if not self.cpu_per_core:
            return None
        return sum(self.cpu_per_core) / len(self.cpu_per_core)


@dataclass
class Sources:
    system: SystemSource
    thermal: ThermalZoneSource
    gpu_counters: GpuCountersSource
    gpu_power: GpuPowerSource
    nvidia: NvidiaSource
    lhm: LhmSource
    disk_health: DiskHealthSource


def default_sources() -> Sources:
    from pcdoctor.sources.gpu_power import CfgMgrGpuPower
    from pcdoctor.sources.lhm import HttpLhm
    from pcdoctor.sources.nvidia import NvmlNvidia
    from pcdoctor.sources.pdh import PdhGpuCounters, PdhThermalZones
    from pcdoctor.sources.storage import PsDiskHealth
    from pcdoctor.sources.system import PsutilSystem

    return Sources(
        system=PsutilSystem(),
        thermal=PdhThermalZones(),
        gpu_counters=PdhGpuCounters(),
        gpu_power=CfgMgrGpuPower(),
        nvidia=NvmlNvidia(),
        lhm=HttpLhm(),
        disk_health=PsDiskHealth(),
    )


def _try(fn: Callable[[], T], what: str) -> tuple[T | None, str | None]:
    try:
        return fn(), None
    except Unavailable as e:
        log.info("%s: %s", what, e)
        return None, str(e)
    except Exception:
        log.exception("Источник «%s» упал", what)
        return None, SOURCE_ERROR


@dataclass
class _GpuResult:
    counters: list[GpuCounters] | None = None
    counters_note: str | None = None
    power: list[GpuPower] | None = None
    nvidia: list[NvidiaReading] | None = None
    nvidia_note: str | None = None
    nvidia_asleep: bool = False


def _nvidia_devices(power: list[GpuPower] | None) -> list[GpuPower]:
    return [p for p in power or [] if p.vendor_id == NVIDIA_VENDOR_ID]


def _collect_gpu(s: Sources) -> _GpuResult:
    """Видеокарты: сначала узнаём, спит ли NVIDIA, и только потом решаем, опрашивать ли её."""
    r = _GpuResult()
    r.power, _ = _try(s.gpu_power.read, "питание видеокарт")
    nvidia = _nvidia_devices(r.power)
    for p in nvidia:
        log.info("Видеокарта %s до снимка: D%s", p.name, p.d_state)

    r.counters, r.counters_note = _try(s.gpu_counters.read, "счётчики видеокарт")

    decision = nvidia_decision(r.power)
    if decision == NVIDIA_ASLEEP:
        r.nvidia_asleep = True
        r.nvidia_note = GPU_ASLEEP
    elif decision == NVIDIA_UNKNOWN:
        r.nvidia_note = GPU_POWER_UNKNOWN
    elif decision == NVIDIA_AWAKE:
        r.nvidia, r.nvidia_note = _try(s.nvidia.read, "NVML")
    return r


def _match(name: str, readings: list[NvidiaReading]) -> NvidiaReading | None:
    for reading in readings:
        if reading.name.lower() in name.lower() or name.lower() in reading.name.lower():
            return reading
    return readings[0] if len(readings) == 1 else None


def _merge_gpus(r: _GpuResult, lhm: LhmReading | None) -> list[GpuInfo] | None:
    gpus: list[GpuInfo] = []
    for c in r.counters or []:
        g = GpuInfo(
            name=c.name,
            load_percent=c.load_percent,
            vram_used_mb=c.dedicated_used_mb,
            vram_total_mb=c.dedicated_total_mb,
            shared_used_mb=c.shared_used_mb,
        )
        if c.vendor_id == NVIDIA_VENDOR_ID:
            _apply_nvidia(g, r)
        gpus.append(g)

    if r.counters is None:
        # Счётчики Windows недоступны — берём то, что знаем из NVML или списка устройств.
        for n in r.nvidia or []:
            gpus.append(
                GpuInfo(
                    name=n.name,
                    load_percent=n.load_percent,
                    vram_used_mb=n.vram_used_mb,
                    vram_total_mb=n.vram_total_mb,
                    temperature_c=n.temperature_c,
                )
            )
        if r.nvidia is None:
            for p in _nvidia_devices(r.power):
                g = GpuInfo(name=p.name)
                _apply_nvidia(g, r)
                gpus.append(g)

    if lhm:
        for g in gpus:
            if g.temperature_c is None and not g.asleep:
                for hw, temp in lhm.gpu_temps_c.items():
                    if hw.lower() in g.name.lower() or g.name.lower() in hw.lower():
                        g.temperature_c = temp
    return gpus or None


def _apply_nvidia(g: GpuInfo, r: _GpuResult) -> None:
    if r.nvidia_asleep:
        g.asleep = True
        g.load_percent = g.vram_used_mb = g.shared_used_mb = None
        g.note = GPU_ASLEEP
        return
    reading = _match(g.name, r.nvidia) if r.nvidia else None
    if reading is None:
        g.note = r.nvidia_note
        return
    g.temperature_c = reading.temperature_c
    if reading.load_percent is not None:
        g.load_percent = reading.load_percent
    if reading.vram_used_mb is not None:
        g.vram_used_mb = reading.vram_used_mb
    if reading.vram_total_mb is not None:
        g.vram_total_mb = reading.vram_total_mb


def collect(sources: Sources | None = None) -> Snapshot:
    s = sources or default_sources()
    snap = Snapshot(taken_at=datetime.now())
    notes = snap.notes

    # Загрузку CPU меряем первой и в одиночку: иначе в неё попадёт работа самих источников
    # (запуск PowerShell и т. п.), и процессор покажется занятым сильнее, чем на самом деле.
    cpu, cpu_note = _try(s.system.cpu_per_core, "загрузка CPU")

    with ThreadPoolExecutor(max_workers=5) as ex:
        f_gpu = ex.submit(_collect_gpu, s)
        f_disk_health = ex.submit(_try, s.disk_health.read, "здоровье дисков")
        f_lhm = ex.submit(_try, s.lhm.read, "LibreHardwareMonitor")
        f_thermal = ex.submit(_try, s.thermal.read, "датчики в корпусе")
        mem, mem_note = _try(s.system.memory, "память")
        disks, disks_note = _try(s.system.disk_spaces, "место на дисках")
        uptime, uptime_note = _try(s.system.uptime_seconds, "время работы")

        gpu = f_gpu.result()
        health, health_note = f_disk_health.result()
        lhm, lhm_note = f_lhm.result()
        zones, zones_note = f_thermal.result()

    snap.cpu_per_core = cpu
    snap.memory = mem
    snap.disks = disks
    snap.uptime_seconds = uptime
    snap.disk_health = health
    snap.board_temp_c = max(zones) if zones else None
    snap.cpu_temp_c = lhm.cpu_temp_c if lhm else None
    snap.gpus = _merge_gpus(gpu, lhm)

    for key, note in (
        ("cpu_per_core", cpu_note),
        ("memory", mem_note),
        ("disks", disks_note),
        ("uptime_seconds", uptime_note),
        ("disk_health", health_note),
        ("board_temp_c", zones_note),
        ("gpus", gpu.counters_note if snap.gpus is None else None),
    ):
        if note:
            notes[key] = note
    if snap.cpu_temp_c is None:
        notes["cpu_temp_c"] = lhm_note or "программа LibreHardwareMonitor не нашла датчик"
    if lhm_note:
        notes["gpu_temp"] = lhm_note

    _log_gpu_after(s, gpu)
    return snap


def _log_gpu_after(s: Sources, gpu: _GpuResult) -> None:
    """Проверка: не разбудил ли снимок спящую видеокарту NVIDIA. Результат — в журнал."""
    before = {p.name: p.d_state for p in _nvidia_devices(gpu.power)}
    if not any(state is not None and state >= 3 for state in before.values()):
        return
    after, _ = _try(s.gpu_power.read, "питание видеокарт (после)")
    for p in _nvidia_devices(after):
        if before.get(p.name) is not None and before[p.name] >= 3 and p.d_state == 0:
            log.warning("Видеокарта %s проснулась во время снимка: D3 -> D0", p.name)
        else:
            log.info("Видеокарта %s после снимка: D%s", p.name, p.d_state)
