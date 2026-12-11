"""Разное железо: ноутбук и настольный ПК, Intel и AMD, с NVIDIA и без неё.

Настоящее железо не трогаем: подставляем то, что Windows вернула бы на других компьютерах.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from tests.test_snapshot import Const, make_sources

from pcdoctor import metrics as m
from pcdoctor.events import GPU_TDR, UNEXPECTED, EventGroup, EventsReport
from pcdoctor.findings import (
    ANY_COOLING,
    DESKTOP_COOLING,
    LAPTOP_COOLING,
    Context,
    evaluate,
)
from pcdoctor.history import History
from pcdoctor.panel import FAKE_TEMP_MIN_SAMPLES, board_temp_is_fake
from pcdoctor.rules_config import load_rules
from pcdoctor.sampler import _skip_partition
from pcdoctor.snapshot import collect
from pcdoctor.sources.base import DiskHealth, GpuCounters, GpuPower, Unavailable
from pcdoctor.sources.chassis import DESKTOP, LAPTOP, form_from_battery_flag
from pcdoctor.sources.gpu_power import (
    NO_NVIDIA,
    NVIDIA_ASLEEP,
    NVIDIA_AWAKE,
    NVIDIA_UNKNOWN,
    nvidia_decision,
)
from pcdoctor.sources.lhm import parse_lhm

NOW = 1_800_000_000
AMD = 0x1002
INTEL = 0x8086
NVIDIA = 0x10DE
MICROSOFT = 0x1414


# ---------- ноутбук или настольный ----------


@pytest.mark.parametrize(
    ("flag", "form"),
    [
        (128, DESKTOP),  # «нет системной батареи»
        (-128, DESKTOP),  # то же, если байт прочитан со знаком
        (0, LAPTOP),
        (1, LAPTOP),  # батарея заряжена больше чем на 66 %
        (8, LAPTOP),  # заряжается
        (255, None),  # Windows не знает
        (-1, None),
    ],
)
def test_form_from_battery(flag, form):
    assert form_from_battery_flag(flag) == form


# ---------- предел температуры процессора ----------


@pytest.mark.parametrize(
    ("cpu", "tjmax"),
    [
        ("12th Gen Intel(R) Core(TM) i7-12650H", 100),
        ("Intel(R) Core(TM) Ultra 7 256V", 100),
        ("Intel(R) Core(TM) i5-10400F CPU @ 2.90GHz", 100),
        ("Intel(R) Core(TM) Ultra 5 125H", 100),
        ("Intel(R) Celeron(R) N4020 CPU @ 1.10GHz", 100),
        ("Intel(R) Pentium(R) Silver N5030 CPU @ 1.10GHz", 100),
        ("Intel(R) Processor N100", 100),
        ("AMD Ryzen 5 5600X 6-Core Processor", 90),
        ("AMD Ryzen 7 7840HS w/ Radeon 780M Graphics", 90),
        ("AMD Ryzen 5 3500U with Radeon Vega Mobile Gfx", 90),
        ("AMD Athlon Silver 3050U with Radeon Graphics", 95),
        ("AMD FX(tm)-8350 Eight-Core Processor", None),  # предел неизвестен — не гадаем
        (None, None),
    ],
)
def test_tjmax_for_any_cpu(tmp_path, cpu, tjmax):
    spec = load_rules(tmp_path / "нет.toml").tjmax_for(cpu)
    assert (spec.tjmax if spec else None) == tjmax


# ---------- LibreHardwareMonitor на AMD ----------


def lhm_tree(hw_id: str, sensors: dict[str, float]) -> dict:
    return {
        "Text": "Sensor",
        "Children": [
            {
                "Text": "PC",
                "Children": [
                    {
                        "Text": "CPU",
                        "Children": [
                            {
                                "Text": "Temperatures",
                                "Children": [
                                    {
                                        "Text": name,
                                        "Value": f"{value:.1f} °C",
                                        "SensorId": f"/{hw_id}/0/temperature/{i}",
                                    }
                                    for i, (name, value) in enumerate(sensors.items())
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_lhm_amd_ryzen():
    reading = parse_lhm(lhm_tree("amdcpu", {"Core (Tctl/Tdie)": 52.0, "CCD1 (Tdie)": 48.0}))
    assert reading.cpu_temp_c == 52.0
    assert reading.tjmax_c is None  # AMD не сообщает — возьмём из таблицы


def test_lhm_old_ryzen_prefers_real_tdie_over_offset_tctl():
    reading = parse_lhm(lhm_tree("amdcpu", {"Core (Tctl)": 70.0, "Core (Tdie)": 50.0}))
    assert reading.cpu_temp_c == 50.0


def test_lhm_intel_package_and_tjmax():
    reading = parse_lhm(
        lhm_tree(
            "intelcpu",
            {"CPU Package": 60.0, "Core #1": 58.0, "Core #1 Distance to TjMax": 42.0},
        )
    )
    assert reading.cpu_temp_c == 60.0 and reading.tjmax_c == 100.0


# ---------- NVIDIA: опрашивать или нет ----------


@pytest.mark.parametrize(
    ("power", "decision"),
    [
        ([], NO_NVIDIA),
        ([GpuPower("Intel UHD", INTEL, 0)], NO_NVIDIA),  # ноутбук без NVIDIA
        ([GpuPower("Radeon", AMD, None)], NO_NVIDIA),  # AMD — NVML не нужен
        ([GpuPower("Intel", INTEL, 0), GpuPower("RTX", NVIDIA, 3)], NVIDIA_ASLEEP),
        ([GpuPower("Intel", INTEL, 0), GpuPower("RTX", NVIDIA, 0)], NVIDIA_AWAKE),
        ([GpuPower("Radeon", AMD, 0), GpuPower("RTX", NVIDIA, None)], NVIDIA_UNKNOWN),
        ([GpuPower("RTX", NVIDIA, None)], NVIDIA_AWAKE),  # ПК: единственная видеокарта
        ([GpuPower("RTX", NVIDIA, None), GpuPower("Базовый", MICROSOFT, 0)], NVIDIA_AWAKE),
        (None, NO_NVIDIA),
    ],
)
def test_nvidia_decision(power, decision):
    assert nvidia_decision(power) == decision


# ---------- снимок на чужом железе ----------


def test_amd_desktop_without_sensors_or_nvidia():
    """Настольный AMD: Ryzen + Radeon, датчиков в корпусе нет, LHM не запущен."""
    nvidia = Const(Unavailable("нет драйвера NVIDIA"))
    snap = collect(
        make_sources(
            thermal=Const(Unavailable("датчиков температуры в корпусе нет")),
            gpu_counters=Const([GpuCounters("AMD Radeon RX 6600", AMD, 12.0, 900.0, 8192.0, 50.0)]),
            gpu_power=Const([GpuPower("AMD Radeon RX 6600", AMD, None)]),
            nvidia=nvidia,
            lhm=Const(Unavailable("программа LibreHardwareMonitor не запущена")),
        )
    )
    assert nvidia.calls == 0
    assert snap.board_temp_c is None and snap.cpu_temp_c is None
    assert [g.name for g in snap.gpus] == ["AMD Radeon RX 6600"]
    assert snap.gpus[0].load_percent == 12.0 and snap.gpus[0].note is None


def test_laptop_with_integrated_graphics_only():
    """Обычный ноутбук: одна встроенная видеокарта Intel, никакой NVIDIA."""
    nvidia = Const(Unavailable("нет"))
    snap = collect(
        make_sources(
            gpu_counters=Const(
                [GpuCounters("Intel(R) UHD Graphics", INTEL, 3.0, 0.0, 128.0, 300.0)]
            ),
            gpu_power=Const([GpuPower("Intel(R) UHD Graphics", INTEL, 0)]),
            nvidia=nvidia,
        )
    )
    assert nvidia.calls == 0
    assert len(snap.gpus) == 1 and "gpus" not in snap.notes


def test_no_gpu_info_at_all():
    """Виртуальная машина или очень старый ПК: Windows не даёт ни счётчиков, ни устройств."""
    snap = collect(
        make_sources(
            gpu_counters=Const(Unavailable("видеокарта не найдена")),
            gpu_power=Const(Unavailable("не удалось узнать состояние видеокарты")),
        )
    )
    assert snap.gpus is None and snap.notes["gpus"] == "видеокарта не найдена"


# ---------- советы под форму компьютера ----------


@pytest.fixture
def busy_history(tmp_path):
    """История, в которой срабатывают все правила с советами по охлаждению и питанию."""
    h = History(tmp_path / "h.db")
    for i in range(16):
        h.add(
            NOW - 60 * i,
            {
                m.CPU_LOAD: 5,
                m.CPU_TEMP: 88,
                m.PASSIVE_LIMIT: 60,
                m.gpu("rtx", "temp"): 90,
            },
        )
    yield h
    h.close()


def every_text(found) -> str:
    return " ".join(" ".join([f.title, f.explanation, *f.check_first]) for f in found).lower()


@pytest.mark.parametrize("form", [DESKTOP, LAPTOP, None])
def test_advice_matches_computer_form(tmp_path, busy_history, form):
    t = datetime(2026, 12, 1, tzinfo=UTC)
    events = EventsReport(
        7,
        t,
        [
            EventGroup(UNEXPECTED, "компьютер выключился неправильно", 1, t, t, [], ""),
            EventGroup(GPU_TDR, "драйвер видеокарты перезапущен", 1, t, t, [], ""),
        ],
        {},
    )
    ctx = Context(
        tjmax=100,
        gpu_limits={"rtx": 90},
        form=form,
        events=events,
        disk_health=[DiskHealth("SSD", "SSD", "Healthy", temperature_c=70, temperature_max_c=70)],
    )
    found = evaluate(busy_history, ctx, load_rules(tmp_path / "нет.toml"), NOW)
    ids = {f.rule_id.split(":")[0] for f in found}
    assert {"cpu_temp_idle", "throttling", "gpu_temp", "disk_temp", "events"} <= ids
    text = every_text(found)
    expected = {DESKTOP: DESKTOP_COOLING, LAPTOP: LAPTOP_COOLING, None: ANY_COOLING}[form]
    assert expected[0].lower() in text
    if form == DESKTOP:
        for word in ("ноутбук", "батаре", "зарядн"):
            assert word not in text.replace("батареей отопления", "").replace(
                "батарее отопления", ""
            ), word
    if form == LAPTOP:
        assert "ноутбук" in text and "системный блок" not in text


# ---------- диски и датчики ----------


@pytest.mark.parametrize(
    ("opts", "fstype", "skip"),
    [
        ("rw,fixed", "NTFS", False),
        ("rw,removable", "FAT32", True),  # флешка
        ("rw,remote", "NTFS", True),  # сетевой диск может подвиснуть
        ("ro,cdrom", "UDF", True),
        ("rw,fixed", "", True),  # без файловой системы
    ],
)
def test_partitions(opts, fstype, skip):
    assert _skip_partition(opts, fstype) is skip


def test_fake_board_sensor_is_hidden(tmp_path):
    h = History(tmp_path / "h.db")
    try:
        for i in range(FAKE_TEMP_MIN_SAMPLES):
            h.add(NOW - 60 * i, {m.BOARD_TEMP: 27.8})
        assert board_temp_is_fake(h, NOW)
        h.add(NOW - 60 * FAKE_TEMP_MIN_SAMPLES, {m.BOARD_TEMP: 31.0})
        assert not board_temp_is_fake(h, NOW)
    finally:
        h.close()


def test_few_samples_are_not_called_fake(tmp_path):
    h = History(tmp_path / "h.db")
    try:
        for i in range(5):
            h.add(NOW - 60 * i, {m.BOARD_TEMP: 27.8})
        assert not board_temp_is_fake(h, NOW)
    finally:
        h.close()
