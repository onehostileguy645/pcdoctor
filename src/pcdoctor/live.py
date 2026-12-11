"""Живые показания для окна приложения: раз в секунду, пока окно видно.

Отдельный поток. Когда окно свёрнуто, поток спит и ничего не замеряет.
В историю живые показания не пишутся: историю раз в минуту пишет Runner.
Тяжёлое (температура NVIDIA, LibreHardwareMonitor, место на дисках) — реже.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field

import psutil

from pcdoctor.sources.base import NVIDIA_VENDOR_ID, Unavailable

log = logging.getLogger(__name__)

GB = 1024**3
MB = 1024**2
HISTORY_SECONDS = 120  # сколько секунд держим для мини-графиков


@dataclass
class LiveGpu:
    name: str
    load: float | None = None
    temp: float | None = None
    asleep: bool = False


@dataclass
class LiveDisk:
    mount: str
    free_gb: float
    total_gb: float

    @property
    def free_percent(self) -> float:
        return self.free_gb / self.total_gb * 100 if self.total_gb else 0.0


@dataclass
class LiveTick:
    ts: float
    cpu: float | None = None
    cpu_temp: float | None = None
    board_temp: float | None = None
    throttled: bool = False
    ram_percent: float | None = None
    ram_used_gb: float | None = None
    ram_total_gb: float | None = None
    gpus: list[LiveGpu] = field(default_factory=list)
    disks: list[LiveDisk] = field(default_factory=list)
    uptime_s: float | None = None
    battery: object | None = None  # sources.battery.BatteryInfo; None — батареи нет
    apps: list = field(default_factory=list)  # sources.apps.AppUsage, самые «тяжёлые»
    net: str | None = None  # sources.network: online / local / offline; None — неизвестно


class LiveSampler:
    """Один замер — вызов read(). Источники открываются один раз и переиспользуются."""

    SLOW_EVERY = 5.0  # LHM, NVIDIA, диски

    def __init__(self, lhm=None, nvidia=None, gpu_power=None) -> None:
        from pcdoctor.sampler import PASSIVE_PATH, _skip_partition
        from pcdoctor.sources.gpu_power import CfgMgrGpuPower
        from pcdoctor.sources.lhm import HttpLhm
        from pcdoctor.sources.nvidia import NvmlNvidia
        from pcdoctor.sources.pdh import ENGINE_PATH, THERMAL_PATH, PdhQuery, list_adapters

        self._paths = (ENGINE_PATH, THERMAL_PATH, PASSIVE_PATH)
        self._skip = _skip_partition
        self.lhm = lhm or HttpLhm(timeout=0.2)
        self.nvidia = nvidia or NvmlNvidia()
        self.gpu_power = gpu_power or CfgMgrGpuPower()
        psutil.cpu_percent()
        try:
            self.pdh = PdhQuery(list(self._paths))
        except Unavailable:
            self.pdh = None
        try:
            self.adapters = list_adapters()
        except Unavailable:
            self.adapters = []
        self._next_slow = 0.0
        self._slow: dict = {"cpu_temp": None, "nvidia": {}, "asleep": set(), "disks": [],
                            "battery": None, "apps": []}  # fmt: skip
        self._health_at = 0.0  # износ батареи меняется медленно — читаем раз в 10 минут
        self._health: tuple | None = None
        try:
            from pcdoctor.sources.apps import AppsSampler

            self.apps: object | None = AppsSampler()
        except Exception:
            log.exception("Список программ недоступен")
            self.apps = None

    def close(self) -> None:
        if self.pdh:
            self.pdh.close()
        from pcdoctor.sources import network

        network.close()

    def read(self) -> LiveTick:
        from pcdoctor.sources.pdh import gpu_load_by_luid, tenths_kelvin_to_celsius

        now = time.time()
        t = LiveTick(ts=now)
        t.cpu = psutil.cpu_percent()
        vm = psutil.virtual_memory()
        t.ram_percent = vm.percent
        t.ram_total_gb = vm.total / GB
        t.ram_used_gb = (vm.total - vm.available) / GB
        t.uptime_s = now - psutil.boot_time()

        engine, thermal, passive = self._paths
        data = {}
        if self.pdh:
            try:
                data = self.pdh.collect()
            except Exception:
                log.exception("Живой замер: счётчики Windows")
        temps = [tenths_kelvin_to_celsius(v) for v in data.get(thermal, {}).values() if v > 0]
        temps = [x for x in temps if 0 < x < 120]
        t.board_temp = max(temps) if temps else None
        limits = data.get(passive, {})
        t.throttled = bool(limits) and min(limits.values()) < 100
        loads = gpu_load_by_luid(data.get(engine, {}))

        if now >= self._next_slow:
            self._next_slow = now + self.SLOW_EVERY
            self._read_slow()
        t.cpu_temp = self._slow["cpu_temp"]
        t.disks = self._slow["disks"]
        t.battery = self._slow["battery"]
        t.apps = self._slow["apps"]
        t.net = self._slow.get("net")
        for name, _vendor, _vram, luid in self.adapters:
            g = LiveGpu(name=name, load=loads.get(luid, 0.0) if data.get(engine) else None)
            if name in self._slow["asleep"]:
                g.asleep, g.load = True, None
            g.temp = _match_temp(name, self._slow["nvidia"])
            t.gpus.append(g)
        return t

    def _read_slow(self) -> None:
        from pcdoctor.sources.gpu_power import NVIDIA_AWAKE, nvidia_decision

        try:
            lhm = self.lhm.read()
            self._slow["cpu_temp"] = lhm.cpu_temp_c
            gpu_temps = dict(lhm.gpu_temps_c)
        except Unavailable:
            self._slow["cpu_temp"] = None
            gpu_temps = {}
        except Exception:
            log.exception("Живой замер: LibreHardwareMonitor")
            gpu_temps = {}
        try:
            power = self.gpu_power.read()
        except Exception:
            power = []
        # «Спит» бывает только у отдельной видеокарты NVIDIA на ноутбуке. Встроенная видеокарта
        # тоже может отчитываться как D3, но экран она при этом рисует.
        self._slow["asleep"] = {
            p.name
            for p in power
            if p.vendor_id == NVIDIA_VENDOR_ID and p.d_state is not None and p.d_state >= 3
        }
        if nvidia_decision(power) == NVIDIA_AWAKE:
            try:
                for r in self.nvidia.read():
                    if r.temperature_c is not None:
                        gpu_temps[r.name] = r.temperature_c
            except Unavailable:
                pass
            except Exception:
                log.exception("Живой замер: NVIDIA")
        self._slow["nvidia"] = gpu_temps
        disks = []
        for part in psutil.disk_partitions(all=False):
            if self._skip(part.opts, part.fstype):
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            disks.append(LiveDisk(part.device.rstrip("\\"), usage.free / GB, usage.total / GB))
        self._slow["disks"] = disks
        self._slow["battery"] = self._read_battery()
        try:
            from pcdoctor.sources.network import read_connectivity

            self._slow["net"] = read_connectivity()
        except Unavailable:
            self._slow["net"] = None
        if self.apps is not None:
            try:
                self._slow["apps"] = self.apps.read()
            except Exception:
                log.exception("Живой замер: список программ")

    def _read_battery(self):
        from pcdoctor.sources.battery import read_battery

        now = time.monotonic()
        fresh = now - self._health_at > 600 or self._health is None
        try:
            info = read_battery(with_health=fresh)
        except Unavailable:
            return None
        except Exception:
            log.exception("Живой замер: батарея")
            return None
        if fresh:
            self._health_at = now
            self._health = (info.design_mwh, info.full_mwh, info.cycles)
        elif self._health:
            info.design_mwh, info.full_mwh, info.cycles = self._health
        return info


def _match_temp(name: str, temps: dict[str, float]) -> float | None:
    low = name.lower()
    for hw, temp in temps.items():
        if hw.lower() in low or low in hw.lower():
            return temp
    return None


class LiveThread(threading.Thread):
    """Замер раз в interval секунд, пока resume() не сменится на pause()."""

    def __init__(self, sampler_factory=LiveSampler, interval: float = 1.0) -> None:
        super().__init__(name="live", daemon=True)
        self.interval = interval
        self._factory = sampler_factory
        self._active = threading.Event()
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self.latest: LiveTick | None = None
        self.cpu_trace: deque[float] = deque(maxlen=HISTORY_SECONDS)
        self.ram_trace: deque[float] = deque(maxlen=HISTORY_SECONDS)
        self.gpu_trace: deque[float] = deque(maxlen=HISTORY_SECONDS)
        self.error: str | None = None

    def resume(self) -> None:
        self._active.set()

    def pause(self) -> None:
        self._active.clear()

    def stop(self) -> None:
        self._stop_event.set()
        self._active.set()

    @property
    def paused(self) -> bool:
        return not self._active.is_set()

    def snapshot(self) -> tuple[LiveTick | None, list[float], list[float], list[float]]:
        with self._lock:
            return self.latest, list(self.cpu_trace), list(self.ram_trace), list(self.gpu_trace)

    def run(self) -> None:
        try:
            sampler = self._factory()
        except Exception as e:
            log.exception("Живой замер не запустился")
            self.error = str(e)
            return
        try:
            next_at = time.monotonic()
            while not self._stop_event.is_set():
                if not self._active.is_set():
                    self._active.wait()
                    next_at = time.monotonic()
                    continue
                try:
                    tick = sampler.read()
                except Exception:
                    log.exception("Живой замер не удался")
                else:
                    with self._lock:
                        self.latest = tick
                        if tick.cpu is not None:
                            self.cpu_trace.append(tick.cpu)
                        if tick.ram_percent is not None:
                            self.ram_trace.append(tick.ram_percent)
                        loads = [g.load for g in tick.gpus if g.load is not None]
                        self.gpu_trace.append(max(loads) if loads else 0.0)
                next_at += self.interval
                delay = next_at - time.monotonic()
                if delay < 0:
                    next_at = time.monotonic()
                    delay = 0
                self._stop_event.wait(delay)
        finally:
            sampler.close()
