"""События Windows на сохранённых образцах: настоящий журнал в тестах не читаем."""

from __future__ import annotations

import json
import os
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pcdoctor import events as ev_mod
from pcdoctor.events import (
    APP_CRASH,
    BSOD,
    DISK,
    GPU_TDR,
    SHUTDOWN_SUBJECTS,
    TDR_SUBJECT,
    UNEXPECTED,
    UNEXPECTED_SUBJECT,
    WHEA,
    EventsReport,
    RawEvent,
    build_query,
    collect_events,
    count_dumps,
    group_events,
    parse_raw,
    shutdown_cause,
)
from pcdoctor.events_text import render, times, to_json_dict
from pcdoctor.powershell import PowerShellError
from pcdoctor.sanitize import PC, USER_DIR, PrivateValues, clean

SAMPLE = Path(__file__).parent / "data" / "events_sample.json"


@pytest.fixture
def raw():
    return parse_raw(json.loads(SAMPLE.read_text(encoding="utf-8")))


@pytest.fixture
def groups(raw):
    return {(g.category, g.subject): g for g in group_events(raw)}


def test_broken_items_are_skipped(raw):
    assert len(raw) == 20  # 21 запись, одна без Id


def test_unexpected_shutdown_pairs_are_one_case(groups):
    # 41 + 6008 в одну минуту — один случай, плюс отдельный 41 через два дня.
    unexpected = {subj: g for (cat, subj), g in groups.items() if cat == UNEXPECTED}
    assert sum(g.count for g in unexpected.values()) == 2
    assert UNEXPECTED_SUBJECT not in unexpected  # у каждого выключения есть причина
    assert unexpected[SHUTDOWN_SUBJECTS["bluescreen"]].count == 1
    assert not any("EventLog 6008" in g.sources for g in unexpected.values())


@pytest.mark.parametrize(
    ("data", "cause"),
    [
        ({"BugcheckCode": "159", "SleepInProgress": "4"}, "bluescreen"),
        ({"BugcheckCode": "0", "WHEABootErrorCount": "2"}, "hardware"),
        ({"BugcheckCode": "0", "LongPowerButtonPressDetected": "true"}, "power_button"),
        ({"PowerButtonTimestamp": "133797120000000000"}, "power_button"),
        ({"SleepInProgress": "6", "PowerButtonTimestamp": "0"}, "sleep"),
        ({"ConnectedStandbyInProgress": "true"}, "sleep"),
        (
            {
                "BugcheckCode": "0",
                "SleepInProgress": "0",
                "PowerButtonTimestamp": "0",
                "LongPowerButtonPressDetected": "false",
            },
            "power_loss",
        ),  # fmt: skip
        ({}, "power_loss"),  # старая Windows: полей нет
        ({"BugcheckCode": "мусор"}, "power_loss"),
    ],
)
def test_shutdown_cause_from_event_41(data, cause):
    assert shutdown_cause(data) == cause


def test_lonely_6008_still_counts():
    # 41 не записалось (бывает) — 6008 остаётся единственным следом, без причины
    t = datetime(2026, 12, 1, 8, tzinfo=UTC)
    lone = [RawEvent("System", "EventLog", 6008, 2, t, "", {})]
    (g,) = group_events(lone)
    assert (g.category, g.subject, g.count) == (UNEXPECTED, UNEXPECTED_SUBJECT, 1)


def test_bsod_code_decimal_and_hex_merge(groups):
    # BugcheckCode=159 (десятичный) в 41 и 0x0000009f в 1001 — одна и та же ошибка 0x9F.
    g = groups[(BSOD, "синий экран, код ошибки 0x9F")]
    assert g.count == 1
    assert len(g.sources) == 2


def test_whea_split_by_severity(groups):
    assert groups[(WHEA, "исправленная ошибка: процессор")].count == 3
    assert groups[(WHEA, "неустранимая ошибка: процессор")].count == 1


def test_tdr_display_and_live_kernel_event_are_one_case(groups):
    g = groups[(GPU_TDR, TDR_SUBJECT)]
    assert g.count == 1
    assert sorted(g.sources) == ["Display 4101", "Windows Error Reporting 1001"]


def test_disk_events_filtered_by_provider_and_level(groups):
    disk = {s for (c, s) in groups if c == DISK}
    assert disk == {
        "сбойный участок на диске (диск 0)",
        "контроллер диска сброшен из-за зависания",  # stornvme, а не Hyper-V
        "том нужно проверить на ошибки (chkdsk)",  # только уровень «ошибка», не «сведения»
    }


def test_app_crashes_counted_per_app(groups):
    assert groups[(APP_CRASH, "game.exe — закрылась с ошибкой")].count == 2
    assert groups[(APP_CRASH, "SnippingTool.exe — зависла и была закрыта")].count == 1


def test_unrelated_events_ignored(groups):
    assert all("unrelated" not in g.example for g in groups.values())
    assert all("Store" not in g.example for g in groups.values())


def test_examples_are_cleaned(raw, monkeypatch):
    monkeypatch.setenv("COMPUTERNAME", "DESKTOP-IVAN")
    monkeypatch.setenv("USERNAME", "Ivan Petrov")
    g = next(g for g in group_events(raw) if g.subject.startswith("game.exe"))
    assert "Ivan" not in g.example and "DESKTOP-IVAN" not in g.example
    assert "<" in g.example  # на месте личных данных метки


# ---------- очистка ----------


def test_clean_removes_personal_data():
    text = (
        r"C:\Users\Ivan\Documents\a.txt S-1-5-21-1-2-3-1001 mail ivan@mail.ru "
        "on PC-IVAN"
    )
    out = clean(text, PrivateValues(computers=["PC-IVAN"]))
    assert out == f"{USER_DIR} <SID> mail <E-MAIL> on {PC}"


def test_clean_keeps_generic_names_and_words(monkeypatch):
    monkeypatch.setenv("USERNAME", "User")
    monkeypatch.setenv("COMPUTERNAME", "PC")  # короче 3 символов — не трогаем
    assert clean("User32 User Profile Service on PC") == "User32 User Profile Service on PC"


def test_clean_truncates_and_strips_invisible():
    out = clean("а\u200e" + "б" * 500, PrivateValues())
    assert len(out) == 200 and out.endswith("…") and "\u200e" not in out


def test_clean_empty():
    assert clean(None) == ""


# ---------- запрос, дампы, сбои ----------


def test_query_is_valid_xml():
    root = ET.fromstring(build_query(7))
    paths = [el.get("Path") for el in root.iter() if el.tag in ("Select", "Suppress")]
    assert paths == ["System", "Application", "Application"]
    assert "604800000" in build_query(7)


def test_count_dumps(tmp_path):
    since = datetime.now(UTC).replace(microsecond=0)
    old = tmp_path / "Minidump" / "old.dmp"
    new = tmp_path / "Minidump" / "new.dmp"
    old.parent.mkdir()
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    (tmp_path / "Minidump" / "note.txt").write_bytes(b"x")
    past = time.time() - 30 * 86400
    os.utime(old, (past, past))
    info = count_dumps([tmp_path / "Minidump", tmp_path / "MEMORY.DMP", tmp_path / "nope"], since)
    assert (info.count, info.note) == (1, None)


def test_count_dumps_access_denied(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(ev_mod.os, "walk", denied)
    info = count_dumps([tmp_path], datetime.now(UTC))
    assert info.count is None and "администратора" in info.note


def test_powershell_failure_is_reported_not_raised(monkeypatch):
    def fail(days):
        raise PowerShellError("нет PowerShell")

    monkeypatch.setattr(ev_mod, "read_events", fail)
    report = collect_events(7)
    assert report.error and report.groups == []
    assert "Не получилось" in render(report)


# ---------- вывод ----------


@pytest.mark.parametrize(
    ("n", "text"), [(1, "1 раз"), (2, "2 раза"), (5, "5 раз"), (12, "12 раз"), (22, "22 раза")]
)
def test_times(n, text):
    assert times(n) == text


def test_render_and_json(raw):
    report = EventsReport(7, datetime(2026, 12, 1, tzinfo=UTC), group_events(raw), {})
    text = render(report)
    assert "СИНИЕ ЭКРАНЫ: 1 раз" in text
    assert "АППАРАТНЫЕ ОШИБКИ: 4 раза" in text
    assert "Что это:" in text
    json.dumps(to_json_dict(report), ensure_ascii=False)


def test_render_nothing_found():
    text = render(EventsReport(7, datetime(2026, 12, 1, tzinfo=UTC), [], {}))
    assert text.count("не было") == 6
