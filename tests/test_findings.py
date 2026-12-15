"""Правила на синтетической истории: перегрев, троттлинг, переполненный диск и т. д."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from pcdoctor import metrics as m
from pcdoctor.events import BSOD, UNEXPECTED, EventGroup, EventsReport
from pcdoctor.findings import RED, YELLOW, Context, evaluate
from pcdoctor.history import History
from pcdoctor.rules_config import load_rules
from pcdoctor.runner import Runner
from pcdoctor.sampler import Tick
from pcdoctor.sources.base import DiskHealth

NOW = 1_800_000_000


@pytest.fixture
def rules(tmp_path):
    return load_rules(tmp_path / "нет-такого.toml")


@pytest.fixture
def history(tmp_path):
    h = History(tmp_path / "h.db")
    yield h
    h.close()


def series(h: History, metric: str, values: list[float], end: int = NOW) -> None:
    """Значения раз в минуту, последнее — в момент end."""
    for i, v in enumerate(reversed(values)):
        h.add(end - 60 * i, {metric: v})


def run_rules(h, rules, **ctx):
    found = evaluate(h, Context(**ctx), rules, NOW)
    return {f.rule_id: f for f in found}


# ---------- перегрев процессора ----------


def test_overheat_in_idle_is_red(history, rules):
    series(history, m.CPU_LOAD, [5] * 6)
    series(history, m.CPU_TEMP, [88] * 6)
    f = run_rules(history, rules, tjmax=100)["cpu_temp_idle"]
    assert f.severity == RED
    assert "Диспетчер задач" in f.check_first[0]
    assert "100 °C" in f.explanation


def test_warm_in_idle_is_yellow(history, rules):
    series(history, m.CPU_LOAD, [5] * 6)
    series(history, m.CPU_TEMP, [75] * 6)
    assert run_rules(history, rules, tjmax=100)["cpu_temp_idle"].severity == YELLOW


def test_same_temperature_under_load_is_fine(history, rules):
    series(history, m.CPU_LOAD, [80] * 6)
    series(history, m.CPU_TEMP, [88] * 6)
    assert run_rules(history, rules, tjmax=100) == {}


def test_near_tjmax_under_load_is_yellow_not_red(history, rules):
    series(history, m.CPU_LOAD, [90] * 6)
    series(history, m.CPU_TEMP, [96, 97, 98, 96, 97, 99])
    f = run_rules(history, rules, tjmax=100)["cpu_temp_load"]
    assert f.severity == YELLOW


def test_short_spike_under_load_is_ignored(history, rules):
    series(history, m.CPU_LOAD, [90] * 6)
    series(history, m.CPU_TEMP, [80, 80, 99, 80, 80, 80])
    assert run_rules(history, rules, tjmax=100) == {}


def test_unknown_cpu_gets_no_temperature_verdict(history, rules):
    series(history, m.CPU_LOAD, [5] * 6)
    series(history, m.CPU_TEMP, [99] * 6)
    assert run_rules(history, rules, tjmax=None) == {}


def test_too_few_samples(history, rules):
    series(history, m.CPU_LOAD, [5] * 2)
    series(history, m.CPU_TEMP, [95] * 2)
    assert run_rules(history, rules, tjmax=100) == {}


# ---------- троттлинг ----------


@pytest.mark.parametrize(("limited", "severity"), [(0, None), (1, YELLOW), (6, RED)])
def test_throttling(history, rules, limited, severity):
    series(history, m.PASSIVE_LIMIT, [100] * (15 - limited) + [70] * limited)
    f = run_rules(history, rules).get("throttling")
    assert (f.severity if f else None) == severity


# ---------- видеокарта ----------


@pytest.mark.parametrize(("temp", "severity"), [(80, None), (84, YELLOW), (88, RED)])
def test_gpu_temperature_uses_device_limit(history, rules, temp, severity):
    series(history, m.gpu("rtx", "temp"), [temp] * 5)
    f = run_rules(history, rules, gpu_limits={"rtx": 87}).get("gpu_temp:rtx")
    assert (f.severity if f else None) == severity


def test_gpu_without_known_limit(history, rules):
    series(history, m.gpu("rtx", "temp"), [99] * 5)
    assert run_rules(history, rules) == {}


# ---------- память ----------


@pytest.mark.parametrize(("value", "severity"), [(70, None), (90, YELLOW), (97, RED)])
def test_ram(history, rules, value, severity):
    series(history, m.RAM, [value] * 15)
    f = run_rules(history, rules).get("ram")
    assert (f.severity if f else None) == severity


# ---------- диск заполняется ----------


def fill_disk(h, mount, percents, total_gb):
    for i, p in enumerate(percents):
        ts = NOW - 60 * (len(percents) - 1 - i)
        h.add(ts, {m.disk(mount, "free_percent"): p, m.disk(mount, "free_gb"): p * total_gb / 100})


def test_disk_filling_up_turns_yellow_then_red(history, rules):
    fill_disk(history, "C:", [40, 30, 20, 12], total_gb=500)  # 12 % = 60 ГБ
    assert run_rules(history, rules)["disk_free:C:"].severity == YELLOW
    fill_disk(history, "C:", [8, 6, 4], total_gb=500)
    f = run_rules(history, rules)["disk_free:C:"]
    assert f.severity == RED
    assert "Windows не может обновиться" in f.explanation


def test_system_disk_checked_in_gigabytes(history, rules):
    fill_disk(history, "C:", [18], total_gb=100)  # 18 % — по процентам нормально, но 18 ГБ мало
    assert run_rules(history, rules)["disk_free:C:"].severity == YELLOW


def test_other_disk_only_in_percent(history, rules):
    fill_disk(history, "G:", [30], total_gb=15)  # 4,5 ГБ, но 30 % — не системный, ок
    assert run_rules(history, rules) == {}


def test_old_disk_metrics_ignored(history, rules):
    history.add(NOW - 2 * 3600, {m.disk("E:", "free_percent"): 1.0})  # диск давно отключён
    assert run_rules(history, rules) == {}


# ---------- здоровье диска, uptime, события ----------


def test_disk_health(history, rules):
    disks = [
        DiskHealth(
            "SSD", "SSD", "Warning", wear_percent=85, temperature_c=66, temperature_max_c=70
        ),
        DiskHealth("HDD", "HDD", "Healthy", read_errors=3),
    ]
    found = run_rules(history, rules, disk_health=disks)
    assert found["disk_health:SSD"].severity == YELLOW
    assert found["disk_wear:SSD"].severity == YELLOW
    assert found["disk_temp:SSD"].severity == YELLOW
    assert found["disk_errors:HDD"].severity == YELLOW


def test_uptime(history, rules):
    assert run_rules(history, rules, uptime_days=8)["uptime"].severity == YELLOW
    assert run_rules(history, rules, uptime_days=2) == {}


def group(cat, subject, count):
    t = datetime(2026, 12, 1, tzinfo=UTC)
    return EventGroup(cat, subject, count, t, t, [], "")


def test_events(history, rules):
    report = EventsReport(
        7,
        datetime(2026, 12, 1, tzinfo=UTC),
        [
            group(BSOD, "синий экран, код ошибки 0x9F", 1),
            group(UNEXPECTED, "компьютер выключился неправильно", 3),
        ],
        {},
    )
    found = run_rules(history, rules, events=report)
    assert found["events:bsod"].severity == RED
    assert found["events:unexpected"].severity == RED
    assert "0x9F" in found["events:bsod"].evidence


def test_unexpected_shutdown_explains_why(history, rules):
    from pcdoctor.events import SHUTDOWN_SUBJECTS

    report = EventsReport(
        7,
        datetime(2026, 12, 1, tzinfo=UTC),
        [
            group(UNEXPECTED, SHUTDOWN_SUBJECTS["power_loss"], 2),
            group(UNEXPECTED, SHUTDOWN_SUBJECTS["power_button"], 1),
        ],
        {},
    )
    desktop = run_rules(history, rules, events=report, form="desktop")["events:unexpected"]
    assert "питание пропало внезапно — 2 раза" in desktop.explanation
    assert "завис, и его выключили кнопкой питания — 1 раз" in desktop.explanation
    assert "блок питания" in desktop.explanation  # объяснение главной причины
    assert any("блоку питания" in s for s in desktop.check_first)
    laptop = run_rules(history, rules, events=report, form="laptop")["events:unexpected"]
    assert not any("блоку питания" in s for s in laptop.check_first)
    en = run_rules(history, rules, events=report, form="desktop", lang="en")
    assert "power was lost suddenly — 2 times" in en["events:unexpected"].explanation


def test_red_findings_come_first(history, rules):
    series(history, m.RAM, [90] * 15)
    series(history, m.PASSIVE_LIMIT, [50] * 15)
    found = evaluate(history, Context(), rules, NOW)
    assert [f.severity for f in found] == [RED, YELLOW]


# ---------- правила из TOML ----------


def test_user_rules_override(tmp_path):
    user = tmp_path / "rules.toml"
    user.write_text(
        '[ram]\nyellow_percent = 50\n[[cpu]]\nmatch = "Ryzen 7 7840HS"\n'
        'tjmax = 100\nsource = "x"\n',
        encoding="utf-8",
    )
    cfg = load_rules(user)
    assert cfg.get("ram", "yellow_percent") == 50
    assert cfg.get("ram", "red_percent") == 95  # остальное — стандартное
    assert cfg.tjmax_for("AMD Ryzen 7 7840HS w/ Radeon 780M").tjmax == 100
    assert cfg.tjmax_for("12th Gen Intel(R) Core(TM) i7-12650H").tjmax == 100
    assert cfg.tjmax_for("Some Unknown CPU") is None


def test_broken_user_rules_fall_back(tmp_path):
    user = tmp_path / "rules.toml"
    user.write_text("[ram\nyellow = ", encoding="utf-8")
    cfg = load_rules(user)
    assert cfg.warning and cfg.get("ram", "yellow_percent") == 85


# ---------- фоновый цикл: появление и исчезновение находки ----------


class FakeSampler:
    def __init__(self):
        self.temp = 90.0

    def tick(self):
        return Tick(metrics={m.CPU_LOAD: 3.0, m.CPU_TEMP: self.temp}, tjmax=100)

    def close(self):
        pass


def test_runner_reports_new_and_resolved_findings(history, rules):
    out: list[str] = []
    sampler = FakeSampler()
    r = Runner(interval=60, history=history, rules=rules, sampler=sampler, out=out.append)
    r.next_disk = r.next_events = r.next_maintain = float("inf")  # без PowerShell
    for i in range(5):
        r.step(now=NOW + 60 * i)
    assert sum("КРАСНЫЙ" in line for line in out) == 1  # сообщили один раз, а не каждую минуту
    sampler.temp = 40.0
    for i in range(5, 12):
        r.step(now=NOW + 60 * i)
    assert any("Прошло: cpu_temp_idle" in line for line in out)
    log = history.conn.execute(
        "SELECT severity FROM findings_log WHERE rule_id = 'cpu_temp_idle' ORDER BY ts"
    ).fetchall()
    # Остывание видно по среднему за 5 минут: красный → жёлтый → прошло.
    assert [row[0] for row in log] == ["red", "yellow", "ok"]


def test_battery_worn_only_below_threshold():
    from pcdoctor.findings import Context, evaluate
    from pcdoctor.rules_config import load_rules

    rules = load_rules()

    class Empty:
        def window(self, metric, since_ts):
            return []

        def latest(self, metric):
            return None

        def metrics(self, prefix, since_ts):
            return []

    def ids(battery, lang="ru"):
        ctx = Context(battery=battery, lang=lang)
        return {f.rule_id: f for f in evaluate(Empty(), ctx, rules, 0)}

    assert "battery_worn" not in ids(None)
    assert "battery_worn" not in ids({"design_mwh": 68000, "full_mwh": 67010, "cycles": 9})
    found = ids({"design_mwh": 68000, "full_mwh": 30000, "cycles": 820}, "uk")["battery_worn"]
    assert found.severity == "yellow"
    assert "44 %" in found.explanation and "820" in found.evidence
