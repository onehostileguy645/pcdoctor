"""Окно приложения, живой замер, установка и удаление — без настоящего железа и реестра."""

from __future__ import annotations

import threading
import time
import tkinter as tk

import pytest

from pcdoctor import install
from pcdoctor import metrics as m
from pcdoctor.gui.texts import Texts, num
from pcdoctor.history import History
from pcdoctor.live import LiveDisk, LiveGpu, LiveThread, LiveTick

# ---------- тексты ----------


@pytest.mark.parametrize(
    ("n", "text"),
    [(1, "1 раз"), (2, "2 раза"), (5, "5 раз"), (11, "11 раз"), (22, "22 раза"), (25, "25 раз")],
)
def test_plural(n, text):
    assert Texts("ru").plural("times", n) == text


def test_texts_fallbacks():
    t = Texts("xx")  # нет такого языка — русский
    assert t.lang == "ru"
    assert t("app.tabs.overview") == "Обзор"
    assert t("нет.такого.ключа") == "нет.такого.ключа"
    assert t.ago(time.time() - 30) == "только что"
    assert num(9.56, 1) == "9,6" and num(None) == "—"


# ---------- живой замер ----------


class FakeSampler:
    def __init__(self) -> None:
        self.reads = 0
        self.closed = False

    def read(self) -> LiveTick:
        self.reads += 1
        return LiveTick(
            ts=time.time(),
            cpu=20.0 + self.reads,
            board_temp=41.0,
            ram_percent=55.0,
            ram_used_gb=8.8,
            ram_total_gb=16.0,
            gpus=[LiveGpu("Intel(R) UHD Graphics", 3.0), LiveGpu("NVIDIA RTX 3050", asleep=True)],
            disks=[LiveDisk("C:", 120.0, 476.0), LiveDisk("D:", 2.0, 100.0)],
            uptime_s=3 * 86400,
        )

    def close(self) -> None:
        self.closed = True


def test_live_thread_sleeps_while_paused():
    sampler = FakeSampler()
    live = LiveThread(lambda: sampler, interval=0.05)
    live.start()
    time.sleep(0.3)
    assert sampler.reads == 0  # пока окно не показано — ничего не замеряем
    live.resume()
    time.sleep(0.4)
    reads = sampler.reads
    assert reads >= 3
    live.pause()
    time.sleep(0.2)
    paused_at = sampler.reads
    time.sleep(0.4)
    assert sampler.reads == paused_at  # свёрнуто — тишина
    tick, cpu, ram, gpu = live.snapshot()
    assert tick is not None and len(cpu) == len(ram) == len(gpu) >= 3
    live.stop()
    live.join(timeout=2)
    assert sampler.closed


def test_live_thread_survives_broken_sampler():
    class Broken:
        def read(self):
            raise RuntimeError("датчик сломался")

        def close(self):
            pass

    live = LiveThread(Broken, interval=0.02)
    live.start()
    live.resume()
    time.sleep(0.2)
    assert live.is_alive() and live.latest is None
    live.stop()
    live.join(timeout=2)


# ---------- окно ----------


@pytest.fixture
def root():
    r = None
    for _ in range(3):  # Tcl иногда не успевает прочитать свои файлы (антивирус их держит)
        try:
            r = tk.Tk()
            break
        except tk.TclError as e:
            error = e
            time.sleep(0.5)
    if r is None:
        pytest.skip(f"Tk недоступен: {error}")
    r.withdraw()
    errors: list = []
    r.report_callback_exception = lambda *exc: errors.append(exc)
    r.errors = errors
    yield r
    try:
        r.destroy()
    except tk.TclError:
        pass
    del r
    # Убрать окна Tk здесь, в главном потоке. Иначе сборщик мусора может удалить их позже
    # в чужом потоке (например, в потоке веб-сервера из тестов панели), и Tcl аварийно падает.
    import gc

    gc.collect()


def fill_history(path, now):
    h = History(path)
    for i in range(30):
        ts = int(now) - 60 * i
        h.add(ts, {m.CPU_LOAD: 10 + i % 7, m.RAM: 60, m.BOARD_TEMP: 40 + i % 3,
                   m.disk("C:", "free_percent"): 25.0, m.disk("C:", "free_gb"): 120.0})  # fmt: skip
    h.set_state(
        "findings",
        int(now),
        [
            {
                "rule_id": "disk_free:D:",
                "severity": "red",
                "title": "Мало места на диске D:",
                "explanation": "Осталось 2 ГБ.",
                "check_first": ["Удалите ненужные файлы"],
                "evidence": "2 %",
            }
        ],
    )
    h.set_state("context", int(now), {"system_drive": "C:", "gpu_names": {}})
    h.set_state("disk_health", int(now), [{"name": "SSD", "health": "Healthy",
                                           "wear_percent": 3}])  # fmt: skip
    h.close()


def texts_on(canvas: tk.Canvas) -> str:
    return " ".join(
        canvas.itemcget(i, "text") for i in canvas.find_all() if canvas.type(i) == "text"
    )


def pump(root, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def test_window_shows_live_values_and_findings(root, tmp_path):
    from pcdoctor.gui import window

    db = tmp_path / "h.db"
    fill_history(db, time.time())
    sampler = FakeSampler()
    app = window.App(root, db_path=db, live_factory=lambda: sampler, observe=False, tray=False)
    root.deiconify()
    root.geometry("1100x800")
    app.live.interval = 0.05
    pump(root, 1.6)
    assert sampler.reads >= 1
    cpu = texts_on(app.card_cpu)
    assert "Процессор" in cpu and "%" in cpu and "в корпусе" in cpu
    assert "55 %" in texts_on(app.card_ram)
    gpu = texts_on(app.card_gpu)
    assert "3 %" in gpu and "спит" in gpu  # NVIDIA спит, Intel работает
    disks = texts_on(app.card_disks)
    assert "C:" in disks and "Windows" in disks and "2,0 ГБ" in disks
    assert "В порядке" in texts_on(app.card_health)
    assert "3 дня" in texts_on(app.card_uptime)
    assert "Есть проблема" in texts_on(app.status_box)
    finding = app.findings_box.winfo_children()[0]
    assert "Мало места на диске D:" in texts_on(finding)
    assert "Удалите ненужные файлы" not in texts_on(finding)
    app._toggle_finding("disk_free:D:")
    pump(root, 0.2)
    assert "Удалите ненужные файлы" in texts_on(app.findings_box.winfo_children()[0])

    app.show_page("history")
    pump(root, 0.3)
    assert app.live.paused  # на других вкладках живой замер спит
    assert "cpu_load" in app.charts
    app.charts["cpu_load"].event_generate("<Motion>", x=300, y=150)
    app.show_page("journal")
    pump(root, 0.3)
    app.show_page("overview")
    pump(root, 1.3)
    assert not app.live.paused
    assert root.errors == []
    app.close()
    app.live.join(timeout=2)
    assert sampler.closed


def test_window_with_empty_history(root, tmp_path):
    from pcdoctor.gui import window

    app = window.App(root, db_path=tmp_path / "empty.db", live_factory=FakeSampler,
                     observe=False, tray=False)  # fmt: skip
    pump(root, 0.5)
    assert "Первая проверка" in texts_on(app.status_box)
    app.show_page("history")
    app.show_page("journal")
    pump(root, 0.3)
    assert root.errors == []
    app.close()


# ---------- установка ----------


class FakeReg:
    HKEY_CURRENT_USER = "HKCU"
    REG_SZ, REG_DWORD = 1, 4

    def __init__(self) -> None:
        self.keys: dict[str, dict] = {}

    def CreateKey(self, root, key):  # noqa: N802 — как в winreg
        store = self.keys.setdefault(key, {})

        class Key:
            def __enter__(self_inner):
                return store

            def __exit__(self_inner, *a):
                return False

        return Key()

    def SetValueEx(self, store, name, _r, _kind, value):  # noqa: N802
        store[name] = value

    def DeleteKey(self, root, key):  # noqa: N802
        self.keys.pop(key)


@pytest.fixture
def fake_system(tmp_path, monkeypatch):
    local, roaming, desk = tmp_path / "Local", tmp_path / "Roaming", tmp_path / "Desktop"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setattr(install, "desktop_link", lambda: desk / "pcdoctor.lnk")
    package = tmp_path / "распаковано" / "pcdoctor"
    (package / "python").mkdir(parents=True)
    (package / "python" / "pythonw.exe").write_bytes(b"MZ")
    (package / "app" / "pcdoctor" / "assets").mkdir(parents=True)
    (package / "app" / "pcdoctor" / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(install, "package_root", lambda: package)
    links: dict = {}

    def fake_shortcut(lnk, **kw):
        lnk.parent.mkdir(parents=True, exist_ok=True)
        lnk.write_bytes(b"lnk")
        links[lnk] = kw

    import pcdoctor.shortcut

    monkeypatch.setattr(pcdoctor.shortcut, "create_shortcut", fake_shortcut)
    reg = FakeReg()
    monkeypatch.setattr(install, "winreg", reg)
    removed: list = []
    monkeypatch.setattr(install, "_remove_after_exit", lambda folders: removed.extend(folders))
    stopped: list = []
    monkeypatch.setattr(install, "_stop_installed_copies", lambda: stopped.append(1))
    import pcdoctor.autostart

    monkeypatch.setattr(pcdoctor.autostart, "is_enabled", lambda: False)
    return {"links": links, "reg": reg, "removed": removed, "desk": desk, "stopped": stopped}


def test_install_and_uninstall(fake_system):
    py = install.install(install.Options(desktop=True, autostart=False))
    target = install.install_dir()
    assert py == target / "python" / "pythonw.exe" and py.is_file()
    assert (target / "app" / "pcdoctor" / "__init__.py").is_file()
    links = fake_system["links"]
    assert install.start_menu_link() in links and fake_system["desk"] / "pcdoctor.lnk" in links
    args = links[install.start_menu_link()]
    assert args["target"] == py and args["arguments"] == "-m pcdoctor"
    entry = fake_system["reg"].keys[install.UNINSTALL_KEY]
    assert entry["DisplayName"] == "pcdoctor"
    assert entry["UninstallString"].endswith("-m pcdoctor uninstall")

    before = len(fake_system["stopped"])
    install.install(install.Options(desktop=False))  # повторная установка = обновление
    assert install.is_installed()
    # Обновление сначала закрывает работающий pcdoctor, иначе его файлы заняты.
    assert len(fake_system["stopped"]) > before

    install.uninstall(remove_data=False)
    assert install.UNINSTALL_KEY not in fake_system["reg"].keys
    assert not install.start_menu_link().exists()
    assert fake_system["removed"] == [target]


def test_uninstall_can_remove_history(fake_system):
    install.install(install.Options(desktop=False))
    from pcdoctor.config import app_dir

    app_dir().mkdir(parents=True)
    install.uninstall(remove_data=True)
    assert app_dir() in fake_system["removed"]


def test_remove_after_exit_only_touches_own_folders(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(install.subprocess, "Popen", lambda *a, **k: calls.append(a))
    install._remove_after_exit([tmp_path / "чужая папка", tmp_path])
    assert calls == []


def test_real_shortcut_has_app_id(tmp_path):
    from pcdoctor.shortcut import create_shortcut

    lnk = tmp_path / "ярлык.lnk"
    create_shortcut(lnk, tmp_path / "pythonw.exe", "-m pcdoctor", description="тест")
    data = lnk.read_bytes()
    assert "pcdoctor.app".encode("utf-16-le") in data
    assert "-m pcdoctor".encode("utf-16-le") in data


def test_icon_is_valid_ico():
    from pcdoctor.gui.window import icon_path

    path = icon_path()
    assert path is not None
    data = path.read_bytes()
    assert data[:4] == b"\0\0\1\0" and int.from_bytes(data[4:6], "little") >= 6


def test_app_is_default_command(monkeypatch):
    from pcdoctor import cli

    called = threading.Event()
    import pcdoctor.gui.main

    monkeypatch.setattr(
        pcdoctor.gui.main, "run_app", lambda db_path=None, tray_only=False: called.set() or 0
    )
    assert cli.main([]) == 0
    assert called.is_set()


def test_removal_command_quotes_paths_for_cmd(tmp_path):
    folder = tmp_path / "папка с пробелом" / "pcdoctor"
    line = install.removal_command([folder])
    assert line.startswith('"') and " /d /s /c " in line
    assert f'rmdir /s /q "{folder}"' in line and '\\"' not in line


# ---------- тема, значок возле часов ----------


def test_theme_setting_roundtrip(tmp_path):
    from pcdoctor import settings

    path = tmp_path / "settings.json"
    assert settings.theme(path) == "system"
    settings.put("theme", "dark", path)
    assert settings.theme(path) == "dark"
    path.write_text("{испорчено", encoding="utf-8")
    assert settings.theme(path) == "system"  # испорченный файл не роняет


def test_theme_switch_rebuilds_window(root, tmp_path, monkeypatch):
    from pcdoctor import settings
    from pcdoctor.gui import window

    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "settings.json")
    app = window.App(root, db_path=tmp_path / "h.db", live_factory=FakeSampler,
                     observe=False, tray=False)  # fmt: skip
    pump(root, 0.3)
    was_dark = app.pal.dark
    app.show_page("journal")
    app.theme_switch.toggle()
    pump(root, 0.3)
    assert app.pal.dark is not was_dark
    assert settings.theme() == ("dark" if not was_dark else "light")
    assert app.page == "journal" and app.theme_switch.value is app.pal.dark
    assert root.errors == []
    app.close()


def test_close_button_without_tray_quits(root, tmp_path):
    from pcdoctor.gui import window

    app = window.App(root, db_path=tmp_path / "h.db", live_factory=FakeSampler,
                     observe=False, tray=False)  # fmt: skip
    app.hide_to_tray()  # значка нет — крестик просто закрывает, невидимым не остаётся
    assert app._closing


def test_real_tray_icon_appears_and_goes_away():
    import ctypes

    from pcdoctor.gui.tray import WINDOW_CLASS, Tray
    from pcdoctor.gui.window import _asset, icon_path

    opened = []
    for _ in range(2):  # второй раз в том же процессе — проверка перерегистрации класса окна
        tray = Tray({"ok": icon_path(), "red": _asset("tray-red.ico")}, "pcdoctor — тест",
                    {"open": "Открыть", "quit": "Выйти"}, opened.append, opened.append)  # fmt: skip
        tray.start()
        assert tray.ready.wait(5) and tray.ok
        assert ctypes.windll.user32.FindWindowW(WINDOW_CLASS, None)
        tray.set_status("red", "pcdoctor — есть проблема")
        time.sleep(0.2)
        tray.stop()
        assert not tray.is_alive()
        assert not ctypes.windll.user32.FindWindowW(WINDOW_CLASS, None)
