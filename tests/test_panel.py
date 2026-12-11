"""Панель: статус, графики, находки, защита localhost — на синтетической истории."""

from __future__ import annotations

import time
from dataclasses import asdict

import pytest
from fastapi.testclient import TestClient

from pcdoctor import metrics as m
from pcdoctor.findings import RED, YELLOW, Finding
from pcdoctor.history import History
from pcdoctor.panel import STALE_AFTER, create_app, free_port
from pcdoctor.rules_config import load_rules

PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
ORIGIN = {"Origin": BASE}


@pytest.fixture
def db(tmp_path):
    return tmp_path / "h.db"


def fill(db, findings=(), age=30, minutes=120, events=None):
    """История: замер раз в минуту, последний — age секунд назад."""
    now = int(time.time())
    h = History(db)
    for i in range(minutes):
        ts = now - age - 60 * i
        h.add(ts, {m.CPU_LOAD: 10 + i % 5, m.BOARD_TEMP: 40 + i % 3, m.RAM: 60,
                   m.disk("C:", "free_percent"): 50, m.disk("C:", "free_gb"): 100,
                   m.disk("D:", "free_percent"): 90, m.gpu("arc", "load"): 2,
                   m.gpu("rtx", "d_state"): 3, m.PASSIVE_LIMIT: 100})  # fmt: skip
    h.set_state("findings", now - age, [asdict(f) for f in findings])
    h.set_state("context", now - age, {"tjmax": 100, "gpu_names": {"arc": "Intel Arc"},
                                       "system_drive": "C:"})  # fmt: skip
    if events is not None:
        h.set_state("events", now - age, events)
    h.close()


def client(db, **kw) -> TestClient:
    app = create_app(db, PORT, rules=load_rules(db.parent / "нет.toml"), **kw)
    return TestClient(app, base_url=BASE)


RED_DISK = Finding(
    "disk_free:C:", RED, "На диске C: почти нет места", "Объяснение.", ["Шаг"], "3 ГБ"
)
YELLOW_RAM = Finding("ram", YELLOW, "Памяти мало", "Объяснение.", [], "")


# ---------- статус ----------


@pytest.mark.parametrize(
    ("findings", "age", "expected"),
    [
        ([], 30, "ok"),
        ([YELLOW_RAM], 30, YELLOW),
        ([YELLOW_RAM, RED_DISK], 30, RED),
        ([RED_DISK], STALE_AFTER + 60, "stale"),
    ],
)
def test_overall_status(db, findings, age, expected):
    fill(db, findings, age)
    with client(db) as c:
        assert c.get("/api/status").json()["status"] == expected


def test_empty_history(db):
    with client(db) as c:
        s = c.get("/api/status").json()
        assert s["status"] == "empty" and s["cards"] == []
        assert c.get("/api/series?period=7d").json()["charts"] == []
        assert c.get("/api/findings").json()["current"] == []
        assert c.get("/api/events").json()["updated"] is None


def test_cards_carry_levels_from_findings(db):
    fill(db, [RED_DISK])
    with client(db) as c:
        cards = c.get("/api/status").json()["cards"]
    by_id = {(x["id"], x.get("mount") or x.get("name")): x for x in cards}
    assert by_id[("disk", "C:")]["level"] == RED and by_id[("disk", "C:")]["system"]
    assert by_id[("disk", "D:")]["level"] == "ok" and not by_id[("disk", "D:")]["system"]
    assert by_id[("gpu", "Intel Arc")]["load"] == 2
    assert by_id[("gpu", "rtx")]["asleep"] is True
    cpu = by_id[("cpu", None)]
    assert cpu["temp_kind"] == "board" and cpu["throttled"] is False


# ---------- графики ----------


def test_series_are_bucketed(db):
    fill(db, minutes=24 * 60)
    with client(db) as c:
        day = c.get("/api/series?period=24h").json()
        week = c.get("/api/series?period=7d").json()
        assert c.get("/api/series?period=1y").status_code == 400
    load = next(x for x in day["charts"] if x["id"] == "cpu_load")
    assert 280 <= len(load["lines"][0]["points"]) <= 290  # 5-минутные точки за сутки
    assert len(next(x for x in week["charts"] if x["id"] == "cpu_load")["lines"][0]["points"]) <= 26
    disks = next(x for x in day["charts"] if x["id"] == "disk_free")
    assert [x["name"] for x in disks["lines"]] == ["C:", "D:"]
    assert disks["zones"]["low_is_bad"] and disks["zones"]["yellow"] == 15
    ram = next(x for x in day["charts"] if x["id"] == "ram")
    assert ram["zones"]["yellow"] == 85
    assert {x["id"] for x in day["charts"]} >= {"cpu_load", "board_temp", "ram", "gpu_load"}


# ---------- находки, события, отчёт ----------


def test_findings_current_and_past(db):
    fill(db, [RED_DISK])
    h = History(db)
    h.log_finding(int(time.time()) - 3600, "ram", YELLOW, "Памяти мало", "")
    h.log_finding(int(time.time()) - 1800, "ram", "ok", "прошло", "")
    h.close()
    with client(db) as c:
        f = c.get("/api/findings").json()
    assert f["current"][0]["check_first"] == ["Шаг"]
    assert [p["title"] for p in f["past"]] == ["Памяти мало"]


def test_events_by_category(db):
    group = {"category": "app_crash", "subject": "game.exe", "count": 2, "example": "текст",
             "last": "2027-01-01T10:00:00+00:00", "first": "", "sources": []}  # fmt: skip
    events = {"error": None, "groups": [group]}
    fill(db, events=events)
    with client(db) as c:
        cats = {x["id"]: x for x in c.get("/api/events").json()["categories"]}
    assert cats["app_crash"]["total"] == 2 and cats["bsod"]["total"] == 0


def test_report_copied_on_server(db):
    copied = []
    with client(db, make_report=lambda: "отчёт", copy=copied.append) as c:
        r = c.post("/api/report", headers=ORIGIN).json()
    assert r == {"copied": True, "chars": 5} and copied == ["отчёт"]


def test_report_falls_back_to_text(db):
    def broken(text):
        raise RuntimeError("буфер занят")

    with client(db, make_report=lambda: "отчёт", copy=broken) as c:
        r = c.post("/api/report", headers=ORIGIN).json()
    assert r["copied"] is False and r["text"] == "отчёт"


# ---------- защита: только этот компьютер ----------


def test_foreign_host_is_rejected(db):
    """DNS rebinding: чужое имя сайта, указывающее на 127.0.0.1."""
    with client(db) as c:
        assert c.get("/api/status", headers={"Host": "evil.example:8765"}).status_code == 400
        assert c.get("/api/status", headers={"Host": f"localhost:{PORT}"}).status_code == 200


@pytest.mark.parametrize("origin", [None, "http://evil.example", "http://127.0.0.1:9999"])
def test_post_from_other_pages_is_rejected(db, origin):
    calls = []
    headers = {"Origin": origin} if origin else {}
    with client(db, make_report=lambda: calls.append(1) or "x", copy=lambda t: None) as c:
        assert c.post("/api/report", headers=headers).status_code == 403
    assert calls == []


def test_security_headers_and_no_docs(db):
    with client(db) as c:
        r = c.get("/")
        assert r.status_code == 200 and "app.js" in r.text
        assert "default-src 'self'" in r.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert c.get("/docs").status_code == 404
        assert c.get("/openapi.json").status_code == 404
        assert c.get("/i18n/ru.json").json()["lang"] == "ru"
        assert c.get("/i18n/..%2fapp.json").status_code == 404


def test_static_files_have_no_external_urls():
    from pcdoctor.panel import WEB

    for name in ("index.html", "app.js", "style.css"):
        text = (WEB / name).read_text(encoding="utf-8")
        assert "http://" not in text.replace("http://www.w3.org/2000/svg", "")
        assert "https://" not in text


def test_free_port_skips_busy():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        busy = s.getsockname()[1]
        assert free_port(busy) != busy


def test_runner_writes_state_for_panel(tmp_path):
    from pcdoctor.runner import Runner
    from pcdoctor.sampler import Tick

    class FakeSampler:
        def tick(self):
            return Tick({m.CPU_LOAD: 5, m.RAM: 50}, {}, {"arc": "Intel Arc"}, None)

        def close(self):
            pass

    h = History(tmp_path / "h.db")
    r = Runner(history=h, rules=load_rules(tmp_path / "нет.toml"), sampler=FakeSampler(),
               out=lambda s: None)  # fmt: skip
    r.next_disk = r.next_events = float("inf")  # без PowerShell
    r.step()
    assert h.get_state("findings")[1] is not None
    assert h.get_state("context")[1]["gpu_names"] == {"arc": "Intel Arc"}
    h.close()
