"""Лёгкий замер раз в минуту для фонового режима (без PowerShell).

Загрузка CPU и видеокарты — средняя с прошлого замера, то есть за всю минуту.
Видеокарту NVIDIA опрашиваем через NVML, только если она не спит, и сразу отпускаем.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import psutil

from pcdoctor import metrics as m
from pcdoctor.sources.base import NVIDIA_VENDOR_ID, Unavailable
from pcdoctor.sources.gpu_power import NVIDIA_AWAKE, CfgMgrGpuPower, nvidia_decision
from pcdoctor.sources.lhm import HttpLhm
from pcdoctor.sources.nvidia import NvmlNvidia
from pcdoctor.sources.pdh import (
    DEDICATED_PATH,
    ENGINE_PATH,
    THERMAL_PATH,
    PdhQuery,
    gpu_load_by_luid,
    list_adapters,
    memory_by_luid,
    tenths_kelvin_to_celsius,
)

log = logging.getLogger(__name__)


def _skip_partition(opts: str, fstype: str) -> bool:
    """Только внутренние диски: без CD, флешек и сетевых дисков (те могут подвиснуть)."""
    kinds = set(opts.split(","))
    return not fstype or bool(kinds & {"cdrom", "removable", "remote"})


PASSIVE_PATH = r"\Thermal Zone Information(*)\% Passive Limit"
PERF_LIMIT_PATH = r"\Processor Information(_Total)\% Performance Limit"
GB = 1024**3
MB = 1024**2


@dataclass
class Tick:
    metrics: dict[str, float] = field(default_factory=dict)
    gpu_limits: dict[str, float] = field(default_factory=dict)
    gpu_names: dict[str, str] = field(default_factory=dict)
    tjmax: float | None = None  # от LibreHardwareMonitor, если он запущен


class Sampler:
    def __init__(self, nvidia=None, lhm=None, gpu_power=None) -> None:
        self.nvidia = nvidia or NvmlNvidia()
        self.lhm = lhm or HttpLhm(timeout=0.3)
        self.gpu_power = gpu_power or CfgMgrGpuPower()
        psutil.cpu_percent()  # первый вызов только запоминает точку отсчёта
        try:
            self.pdh: PdhQuery | None = PdhQuery(
                [ENGINE_PATH, DEDICATED_PATH, THERMAL_PATH, PASSIVE_PATH, PERF_LIMIT_PATH]
            )
        except Unavailable:
            self.pdh = None
        # Список видеокарт читаем один раз: он не меняется, а лишние обращения ни к чему.
        try:
            self.adapters = list_adapters()
        except Unavailable:
            self.adapters = []

    def close(self) -> None:
        if self.pdh:
            self.pdh.close()

    def tick(self) -> Tick:
        t = Tick()
        for part in (self._system, self._disks, self._counters, self._nvidia, self._lhm):
            try:
                part(t)
            except Exception:
                log.exception("Замер: часть %s не удалась", part.__name__)
        return t

    def _system(self, t: Tick) -> None:
        t.metrics[m.CPU_LOAD] = psutil.cpu_percent()
        t.metrics[m.RAM] = psutil.virtual_memory().percent
        t.metrics[m.SWAP] = psutil.swap_memory().percent
        battery = psutil.sensors_battery()
        if battery is not None and battery.percent is not None:
            t.metrics[m.BATTERY] = float(battery.percent)

    def _disks(self, t: Tick) -> None:
        for part in psutil.disk_partitions(all=False):
            if _skip_partition(part.opts, part.fstype):
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            mount = part.device.rstrip("\\")
            t.metrics[m.disk(mount, "free_percent")] = 100.0 - usage.percent
            t.metrics[m.disk(mount, "free_gb")] = usage.free / GB

    def _counters(self, t: Tick) -> None:
        if self.pdh is None:
            return
        data = self.pdh.collect()
        temps = [tenths_kelvin_to_celsius(v) for v in data.get(THERMAL_PATH, {}).values() if v > 0]
        temps = [x for x in temps if 0 < x < 120]
        if temps:
            t.metrics[m.BOARD_TEMP] = max(temps)
        passive = data.get(PASSIVE_PATH, {})
        if passive:
            t.metrics[m.PASSIVE_LIMIT] = min(passive.values())
        perf = data.get(PERF_LIMIT_PATH, {})
        if perf:
            t.metrics[m.PERF_LIMIT] = min(perf.values())
        load = gpu_load_by_luid(data.get(ENGINE_PATH, {}))
        dedicated = memory_by_luid(data.get(DEDICATED_PATH, {}))
        for name, _vendor, vram, luid in self.adapters:
            key = m.slug(name)
            t.gpu_names[key] = name
            if data.get(ENGINE_PATH):
                t.metrics[m.gpu(key, "load")] = load.get(luid, 0.0)
            if luid in dedicated and vram >= 512 * MB:
                t.metrics[m.gpu(key, "vram_percent")] = dedicated[luid] / vram * 100

    def _nvidia(self, t: Tick) -> None:
        try:
            power = self.gpu_power.read()
        except Unavailable:
            return
        for p in power:
            if p.vendor_id == NVIDIA_VENDOR_ID and p.d_state is not None:
                t.metrics[m.gpu(m.slug(p.name), "d_state")] = float(p.d_state)
        if nvidia_decision(power) != NVIDIA_AWAKE:
            return  # NVIDIA нет, она спит или её состояние неизвестно — не будим
        try:
            readings = self.nvidia.read()
        except Unavailable:
            return
        for r in readings:
            key = m.slug(r.name)
            t.gpu_names[key] = r.name
            if r.temperature_c is not None:
                t.metrics[m.gpu(key, "temp")] = r.temperature_c
            if r.load_percent is not None:
                t.metrics[m.gpu(key, "load")] = r.load_percent
            if r.vram_used_mb is not None and r.vram_total_mb:
                t.metrics[m.gpu(key, "vram_percent")] = r.vram_used_mb / r.vram_total_mb * 100
            limit = r.max_operating_c or r.slowdown_c
            if limit:
                t.gpu_limits[key] = limit

    def _lhm(self, t: Tick) -> None:
        try:
            reading = self.lhm.read()
        except Unavailable:
            return
        if reading.cpu_temp_c is not None:
            t.metrics[m.CPU_TEMP] = reading.cpu_temp_c
        t.tjmax = reading.tjmax_c
