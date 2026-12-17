"""Интернет, автозагрузка, место на диске, обновления, недельная сводка."""

from __future__ import annotations

import json
import time

import pytest

from pulsr import settings, update
from pulsr.gui.texts import Texts
from pulsr.sources import network, space, startup


def test_connectivity_classes():
    assert network.classify(network.IPV4_INTERNET | network.IPV4_LOCAL) == network.ONLINE
    assert network.classify(network.IPV6_INTERNET) == network.ONLINE
    assert network.classify(network.IPV4_LOCAL) == network.LOCAL
    assert network.classify(network.IPV4_NOTRAFFIC) == network.LOCAL
    assert network.classify(0) == network.OFFLINE


def test_real_connectivity_does_not_crash():
    try:
        assert network.read_connectivity() in (network.ONLINE, network.LOCAL, network.OFFLINE)
    except network.Unavailable:
        pass
    finally:
        network.close()


@pytest.mark.parametrize(
    ("command", "exe"),
    [
        ('"C:\\Program Files\\App\\app.exe" --tray', "C:\\Program Files\\App\\app.exe"),
        ("C:\\Tools\\thing.exe -silent", "C:\\Tools\\thing.exe"),
        ("C:\\Program Files\\Spaced App\\run.exe /min", "C:\\Program Files\\Spaced App\\run.exe"),
    ],
)
def test_exe_from_startup_command(command, exe):
    assert startup.exe_of(command) == exe


def test_startup_reads_real_registry():
    items = startup.read_startup()
    assert all(isinstance(i.name, str) and i.name for i in items)
    enabled = [i.enabled for i in items]
    assert enabled == sorted(enabled, reverse=True)  # включённые сначала


def test_folder_size_counts_and_stops_in_time(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "f.bin").write_bytes(b"x" * 1000)
    (tmp_path / "g.bin").write_bytes(b"y" * 24)
    assert space.folder_size(tmp_path) == (1024, 2, True)
    size, files, done = space.folder_size(tmp_path, budget_s=-1)
    assert not done


def test_read_space_real():
    keys = {f.key for f in space.read_space(budget_s=0.5)}
    assert {"downloads", "temp"} <= keys


def test_update_parsing_is_strict():
    base = "https://pulsr-x.vercel.app/version.json"
    info = update.parse(json.dumps({"version": "9.1", "notes": {"uk": "нове"}}).encode(), base)
    assert info and info.page == "https://pulsr-x.vercel.app/" and info.notes["uk"] == "нове"
    other = json.dumps({"version": "9.1", "page": "https://evil.example/x"}).encode()
    assert update.parse(other, base) is None  # загрузка только с того же сайта
    assert update.parse(b"{not json", base) is None
    assert update.parse(json.dumps({"version": "9.1; rm"}).encode(), base) is None
    assert update.newer("10.0.0", "9.9.9") and not update.newer("2.3.0", "2.3.0")
    assert update.check("") is None and update.check("http://plain.example/v.json") is None


@pytest.fixture
def tmp_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "settings.json")
    return tmp_path


class FakeTray:
    def __init__(self):
        self.shown = []

    def notify(self, title, text, warning=False):
        self.shown.append((title, text))


def test_weekly_summary_once_a_week(tmp_settings, tmp_path):
    from pulsr.gui.window import WEEK, weekly_summary
    from pulsr.history import History

    h = History(tmp_path / "h.db")
    tray, t, now = FakeTray(), Texts("uk"), time.time()
    assert weekly_summary(h, tray, t, now) is None  # первый раз только запоминаем дату
    assert weekly_summary(h, tray, t, now + 3600) is None
    text = weekly_summary(h, tray, t, now + WEEK + 1)
    assert text and "усе добре" in text and len(tray.shown) == 1
    finding = {
        "rule_id": "ram",
        "severity": "yellow",
        "title": "Бракує пам’яті",
        "explanation": "",
        "check_first": [],
        "evidence": "",
    }
    h.set_state("findings", int(now), [finding])
    text = weekly_summary(h, tray, t, now + 2 * WEEK + 2)
    assert "1 річ" in text and "Бракує пам’яті" in text
    settings.put("weekly", False)
    assert weekly_summary(h, tray, t, now + 4 * WEEK) is None
    assert weekly_summary(h, None, t, now + 5 * WEEK) is None
    h.close()


# ---------- самообновление ----------


class _Resp:
    def __init__(self, data: bytes, url: str):
        import io

        self._buf, self._url = io.BytesIO(data), url

    def read(self, n=-1):
        return self._buf.read(n)

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _zip_bytes(names: dict) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in names.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_update_download_checks_hash_and_size(tmp_path, monkeypatch):
    import hashlib

    base = "https://pulsr-x.vercel.app/version.json"
    data = _zip_bytes({"Pulsr/python/pythonw.exe": b"MZ", "Pulsr/app/Pulsr/__init__.py": b""})
    doc = {"version": "99.0", "zip": "pulsr.zip", "size": len(data),
           "sha256": hashlib.sha256(data).hexdigest()}  # fmt: skip
    info = update.parse(json.dumps(doc).encode(), base)
    assert info.zip == "https://pulsr-x.vercel.app/pulsr.zip"
    served = {"body": data, "url": info.zip}
    monkeypatch.setattr(update.urllib.request, "urlopen",
                        lambda req, timeout: _Resp(served["body"], served["url"]))  # fmt: skip
    root = update.extract(update.download(info, tmp_path / "u"))
    assert (root / "python" / "pythonw.exe").read_bytes() == b"MZ"
    served["body"] = data[:-1] + b"X"  # испорчен
    with pytest.raises(ValueError):
        update.download(info, tmp_path / "u2")
    assert not list((tmp_path / "u2").glob("*.zip"))
    served["body"], served["url"] = data, "https://evil.example/pulsr.zip"
    with pytest.raises(ValueError):
        update.download(info, tmp_path / "u3")
    bad = dict(doc, zip="https://evil.example/pulsr.zip")
    assert update.parse(json.dumps(bad).encode(), base).zip == ""  # чужой архив не принимаем


def test_update_extract_rejects_escape(tmp_path):
    archive = tmp_path / "a.zip"
    archive.write_bytes(_zip_bytes({"../../evil.txt": b"x"}))
    with pytest.raises(ValueError):
        update.extract(archive)
    archive.write_bytes(_zip_bytes({"something/else.txt": b"x"}))
    with pytest.raises(ValueError):
        update.extract(archive)


def test_pc_info_names():
    from pulsr import pcinfo

    assert pcinfo.short_cpu("12th Gen Intel(R) Core(TM) i7-12650H") == "Intel Core i7-12650H"
    assert pcinfo.short_cpu("AMD Ryzen 5 5600H with Radeon Graphics") == "AMD Ryzen 5 5600H"
    assert pcinfo.short_cpu("Intel(R) Core(TM) i5-4590 CPU @ 3.30GHz") == "Intel Core i5-4590"
    assert pcinfo.short_cpu(None) == ""
    assert pcinfo.windows_name(26100, "24H2") == "Windows 11 24H2"
    assert pcinfo.windows_name(19045, "22H2") == "Windows 10 22H2"
    assert pcinfo.windows_name(None, None) == "Windows 10"
    info = pcinfo.read()  # на любом ПК не падает
    assert info.ram_gb is None or info.ram_gb > 0
    assert pcinfo.clean("Intel(R) Arc(TM) 140V GPU (8GB)") == "Intel Arc 140V GPU (8GB)"
