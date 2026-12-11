"""Снимок на подставных источниках: настоящее железо в тестах не трогаем."""

from __future__ import annotations

import pytest

from pcdoctor.snapshot import GPU_ASLEEP, GPU_POWER_UNKNOWN, SOURCE_ERROR, Sources, collect
from pcdoctor.snapshot_table import NO_DATA, render
from pcdoctor.sources.base import (
    DiskHealth,
    DiskSpace,
    GpuCounters,
    GpuPower,
    LhmReading,
    MemoryReading,
    NvidiaReading,
    Unavailable,
)

INTEL = 0x8086
NVIDIA = 0x10DE


class FakeSystem:
    def cpu_per_core(self):
        return [10.0, 30.0]

    def memory(self):
        return MemoryReading(16.0, 8.0, 50.0, 4.0, 1.0, 25.0)

    def disk_spaces(self):
        return [DiskSpace("C:\\", 500.0, 20.0, 96.0)]

    def uptime_seconds(self):
        return 5 * 86400 + 3600


class Const:
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def read(self):
        self.calls += 1
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


class Broken:
    def __getattr__(self, name):
        def fail():
            raise RuntimeError("boom")

        return fail


def make_sources(**over) -> Sources:
    base = dict(
        system=FakeSystem(),
        thermal=Const([35.0, 42.0]),
        gpu_counters=Const(
            [
                GpuCounters("Intel Arc", INTEL, 5.0, 0.0, 128.0, 800.0),
                GpuCounters("NVIDIA GeForce RTX 3050 Laptop GPU", NVIDIA, 0.0, 0.0, 4096.0, 0.0),
            ]
        ),
        gpu_power=Const(
            [GpuPower("Intel Arc", INTEL, 0), GpuPower("NVIDIA GeForce RTX 3050", NVIDIA, 0)]
        ),
        nvidia=Const(
            [NvidiaReading("NVIDIA GeForce RTX 3050 Laptop GPU", 55.0, 20.0, 600.0, 4096.0)]
        ),
        lhm=Const(LhmReading(cpu_temp_c=61.0, gpu_temps_c={})),
        disk_health=Const([DiskHealth("SSD", "SSD", "Healthy", 40.0, 3.0, 1200, 0)]),
    )
    base.update(over)
    return Sources(**base)


def test_all_sources_ok():
    snap = collect(make_sources())
    assert snap.cpu_total == 20.0
    assert snap.cpu_temp_c == 61.0
    assert snap.board_temp_c == 42.0
    assert snap.memory.ram_percent == 50.0
    nv = snap.gpus[1]
    assert (nv.temperature_c, nv.load_percent, nv.vram_used_mb) == (55.0, 20.0, 600.0)
    assert snap.notes == {}


def test_unavailable_gives_none_and_reason():
    snap = collect(
        make_sources(
            thermal=Const(Unavailable("датчиков нет")),
            lhm=Const(Unavailable("LHM не запущен")),
            disk_health=Const(Unavailable("нужны права администратора")),
        )
    )
    assert snap.board_temp_c is None and snap.notes["board_temp_c"] == "датчиков нет"
    assert snap.cpu_temp_c is None and snap.notes["cpu_temp_c"] == "LHM не запущен"
    assert snap.disk_health is None and snap.notes["disk_health"] == "нужны права администратора"


def test_crashing_source_does_not_break_snapshot():
    snap = collect(make_sources(system=Broken(), gpu_counters=Const(RuntimeError("x"))))
    assert snap.cpu_per_core is None and snap.notes["cpu_per_core"] == SOURCE_ERROR
    assert snap.memory is None and snap.uptime_seconds is None
    # остальные источники отработали
    assert snap.cpu_temp_c == 61.0
    assert snap.gpus is not None and snap.disk_health is not None


def test_sleeping_nvidia_is_not_woken():
    nvidia = Const([NvidiaReading("RTX", 50.0, 1.0, 1.0, 1.0)])
    power = Const([GpuPower("Intel Arc", INTEL, 0), GpuPower("RTX", NVIDIA, 3)])
    snap = collect(make_sources(nvidia=nvidia, gpu_power=power))
    assert nvidia.calls == 0
    nv = snap.gpus[1]
    assert nv.asleep and nv.note == GPU_ASLEEP and nv.load_percent is None
    # Проверка «не проснулась ли» читает питание второй раз.
    assert power.calls == 2


def test_unknown_power_state_means_do_not_query():
    """Ноутбук с двумя видеокартами: состояние NVIDIA неизвестно — не трогаем."""
    nvidia = Const([NvidiaReading("RTX", 50.0, 1.0, 1.0, 1.0)])
    power = Const([GpuPower("Intel Arc", INTEL, 0), GpuPower("RTX", NVIDIA, None)])
    snap = collect(make_sources(nvidia=nvidia, gpu_power=power))
    assert nvidia.calls == 0
    assert snap.gpus[1].note == GPU_POWER_UNKNOWN


def test_only_nvidia_with_unknown_state_is_read():
    """Настольный ПК, где NVIDIA — единственная видеокарта: она рисует экран и не спит."""
    nvidia = Const([NvidiaReading("RTX", 50.0, 1.0, 1.0, 1.0)])
    power = Const([GpuPower("RTX", NVIDIA, None), GpuPower("Базовый", 0x1414, 0)])
    snap = collect(make_sources(nvidia=nvidia, gpu_power=power))
    assert nvidia.calls == 1
    assert snap.gpus[1].temperature_c == 50.0


def test_no_nvidia_means_no_nvml_call():
    nvidia = Const(Unavailable("нет драйвера"))
    snap = collect(
        make_sources(
            nvidia=nvidia,
            gpu_power=Const([GpuPower("Intel Arc", INTEL, 0)]),
            gpu_counters=Const([GpuCounters("Intel Arc", INTEL, 5.0, 0.0, 128.0, 800.0)]),
        )
    )
    assert nvidia.calls == 0
    assert len(snap.gpus) == 1


def test_table_with_everything_missing():
    snap = collect(
        make_sources(
            system=Broken(),
            thermal=Const(Unavailable("a")),
            gpu_counters=Const(Unavailable("b")),
            gpu_power=Const(Unavailable("c")),
            lhm=Const(Unavailable("d")),
            disk_health=Const(Unavailable("e")),
        )
    )
    text = render(snap)
    assert text.count(NO_DATA) >= 6
    assert "ПРОЦЕССОР" in text and "ВРЕМЯ РАБОТЫ" in text


def test_table_explains_problems_plainly():
    text = render(collect(make_sources()))
    assert "мало места" in text  # свободно 4 % на C:
    assert "Перезагрузка" in text  # 5 дней без перезагрузки
    assert "в порядке" in text
    assert "61,0 °C" in text


@pytest.mark.parametrize("state", [0, 3])
def test_table_gpu_rows(state):
    power = Const([GpuPower("Intel Arc", INTEL, 0), GpuPower("RTX", NVIDIA, state)])
    text = render(collect(make_sources(gpu_power=power)))
    assert ("спит" in text) == (state == 3)
