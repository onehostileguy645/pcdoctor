"""История в SQLite: миграции, запись, свёртка в часовые агрегаты."""

from __future__ import annotations

import sqlite3

import pytest

from pcdoctor.history import MIGRATIONS, History, HistoryError, migrate

DAY = 86400
NOW = 1_800_000_000  # фиксированные «часы» для тестов, ровно на границе часа


def version(conn) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def tables(conn) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_fresh_database_gets_latest_schema(tmp_path):
    h = History(tmp_path / "h.db")
    assert version(h.conn) == len(MIGRATIONS)
    assert {"samples", "hourly", "findings_log"} <= tables(h.conn)


def test_upgrade_from_version_1_keeps_data(tmp_path):
    path = tmp_path / "h.db"
    conn = sqlite3.connect(path, isolation_level=None)
    migrate(conn, MIGRATIONS[:1])
    conn.execute("INSERT INTO samples VALUES ('cpu.load', 1, 50)")
    conn.close()

    h = History(path)
    assert version(h.conn) == len(MIGRATIONS)
    assert "findings_log" in tables(h.conn)
    assert h.latest("cpu.load") == 50


def test_failed_migration_rolls_back(tmp_path):
    conn = sqlite3.connect(tmp_path / "h.db", isolation_level=None)
    with pytest.raises(HistoryError):
        migrate(conn, [MIGRATIONS[0], "CREATE TABLE ok (x); CREATE TABLE broken ("])
    assert version(conn) == 1
    assert "ok" not in tables(conn)


def test_newer_schema_is_refused(tmp_path):
    conn = sqlite3.connect(tmp_path / "h.db", isolation_level=None)
    conn.execute("PRAGMA user_version = 99")
    with pytest.raises(HistoryError):
        migrate(conn)


def test_window_latest_and_prefix(tmp_path):
    h = History(tmp_path / "h.db")
    for i in range(5):
        h.add(NOW - 60 * i, {"cpu.load": float(i), "disk.C:.free_percent": 50.0})
    h.add(NOW, {"disk_x.other": 1.0})  # «_» в LIKE не должен совпадать с «.»
    assert h.window("cpu.load", NOW - 120) == [2.0, 1.0, 0.0]
    assert h.latest("cpu.load") == 0.0
    assert h.metrics("disk.", NOW - 3600) == ["disk.C:.free_percent"]


def test_none_values_are_not_stored(tmp_path):
    h = History(tmp_path / "h.db")
    h.add(NOW, {"cpu.temp": None, "cpu.load": 5.0})
    assert h.latest("cpu.temp") is None and h.latest("cpu.load") == 5.0


def test_rollup_after_30_days(tmp_path):
    h = History(tmp_path / "h.db")
    old_hour = NOW - 40 * DAY  # NOW кратно часу, значит и old_hour тоже
    h.add(old_hour + 60, {"cpu.temp": 50.0})
    h.add(old_hour + 120, {"cpu.temp": 70.0})
    h.add(old_hour + 3600 + 60, {"cpu.temp": 40.0})
    h.add(NOW - 10 * DAY, {"cpu.temp": 60.0})  # свежий — остаётся сырым
    h.add(NOW - 400 * DAY, {"cpu.temp": 99.0})  # старше года — исчезнет совсем

    h.maintain(now=NOW)

    assert h.hourly("cpu.temp") == [
        (old_hour, 60.0, 70.0, 50.0, 2),
        (old_hour + 3600, 40.0, 40.0, 40.0, 1),
    ]
    assert h.window("cpu.temp", 0) == [60.0]


def test_rollup_is_repeatable(tmp_path):
    h = History(tmp_path / "h.db")
    h.add(NOW - 40 * DAY, {"cpu.load": 10.0})
    h.maintain(now=NOW)
    h.maintain(now=NOW)
    assert len(h.hourly("cpu.load")) == 1
