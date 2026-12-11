"""CPU, память, место на дисках, uptime — через psutil."""

from __future__ import annotations

import time

import psutil

from pcdoctor.sources.base import DiskSpace, MemoryReading

GB = 1024**3


class PsutilSystem:
    def __init__(self, cpu_interval: float = 1.0) -> None:
        # Первый вызов cpu_percent без интервала бессмысленен (документация psutil),
        # поэтому меряем за интервал.
        self.cpu_interval = cpu_interval

    def cpu_per_core(self) -> list[float]:
        return list(psutil.cpu_percent(interval=self.cpu_interval, percpu=True))

    def memory(self) -> MemoryReading:
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        return MemoryReading(
            ram_total_gb=vm.total / GB,
            ram_used_gb=(vm.total - vm.available) / GB,
            ram_percent=vm.percent,
            swap_total_gb=sw.total / GB,
            swap_used_gb=sw.used / GB,
            swap_percent=sw.percent,
        )

    def disk_spaces(self) -> list[DiskSpace]:
        result = []
        for part in psutil.disk_partitions(all=False):
            if not part.fstype or {"cdrom", "remote"} & set(part.opts.split(",")):
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue  # например, картридер без карты
            result.append(
                DiskSpace(
                    mount=part.mountpoint,
                    total_gb=usage.total / GB,
                    free_gb=usage.free / GB,
                    used_percent=usage.percent,
                )
            )
        return result

    def uptime_seconds(self) -> float:
        return time.time() - psutil.boot_time()
