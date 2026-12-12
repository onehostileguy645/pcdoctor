"""Исправления аудита: автозапуск только с согласия, без сети наружу, без тихих падений."""

from __future__ import annotations

import ast
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from pcdoctor import autostart
from pcdoctor.cli import main
from pcdoctor.sources.lhm import HttpLhm

SRC = Path(__file__).parents[1] / "src" / "pcdoctor"
NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


# ---------- автозапуск ----------


@pytest.fixture
def fake_tasks(monkeypatch):
    calls = []
    state = {"exists": False}

    class Proc:
        def __init__(self, code):
            self.returncode, self.stdout, self.stderr = code, b"", b""

    def run(*args):
        calls.append(args)
        if args[0] == "/Query":
            return Proc(0 if state["exists"] else 1)
        if args[0] == "/Create":
            state["exists"] = True
        if args[0] == "/Delete":
            state["exists"] = False
        return Proc(0)

    monkeypatch.setattr(autostart, "_run", run)
    return calls, state


def test_autostart_needs_explicit_yes(fake_tasks):
    calls, state = fake_tasks
    out = []
    for answer in ["", "нет", "ок", "y es"]:
        assert autostart.command("on", ask=lambda q, a=answer: a, out=out.append) == 1
    assert not state["exists"] and not [c for c in calls if c[0] == "/Create"]
    assert "Ничего не изменено." in out


def test_autostart_on_and_off(fake_tasks):
    calls, state = fake_tasks
    out = []
    link = autostart.startup_link()
    assert "Startup" in str(link) and str(link).startswith(os.environ["APPDATA"])
    assert autostart.command("on", ask=lambda q: "да", out=out.append) == 0
    assert link.is_file() and not state["exists"] and "Выключить" in out[-1]
    assert autostart.command("status", out=out.append) == 0 and out[-1] == "Автозапуск включён."
    assert autostart.command("off", out=out.append) == 0 and not link.exists()
    assert autostart.command("off", out=out.append) == 0 and out[-1] == "Автозапуск и так выключен."


def test_old_scheduler_task_moves_to_startup_shortcut(fake_tasks):
    calls, state = fake_tasks
    state["exists"] = True  # стоит версия до 2.6: задача Планировщика
    assert autostart.is_enabled()
    assert autostart.migrate() is True
    assert autostart.startup_link().is_file() and not state["exists"]
    assert autostart.migrate() is False  # второй раз — ничего
    autostart.disable()


def test_autostart_no_console_answer_means_no(fake_tasks):
    def no_stdin(q):
        raise EOFError

    assert autostart.command("on", ask=no_stdin, out=lambda s: None) == 1
    assert not fake_tasks[1]["exists"]


def test_task_xml_is_safe_and_runs_forever():
    xml = autostart.task_xml(r"C:\p & q\pythonw.exe", "-m pcdoctor run --hidden", "PC\\Иван")
    root = ET.fromstring(xml.encode("utf-16"))
    assert root.find(".//t:Principal/t:RunLevel", NS).text == "LeastPrivilege"
    assert root.find(".//t:LogonTrigger/t:UserId", NS).text == "PC\\Иван"
    assert root.find(".//t:Exec/t:Command", NS).text == r"C:\p & q\pythonw.exe"
    assert root.find(".//t:ExecutionTimeLimit", NS).text == "PT0S"  # иначе убьют через 72 ч
    assert root.find(".//t:DisallowStartIfOnBatteries", NS).text == "false"
    assert root.find(".//t:StopIfGoingOnBatteries", NS).text == "false"


def test_background_command_has_no_window():
    program, args = autostart.background_command()
    assert program.lower().endswith("pythonw.exe")
    assert args.endswith("app --tray")


# ---------- сеть: только этот компьютер ----------


def test_lhm_refuses_remote_hosts():
    with pytest.raises(ValueError):
        HttpLhm("http://192.168.1.5:8085/data.json")
    HttpLhm("http://localhost:8085/data.json")


def test_lhm_ignores_system_proxy(monkeypatch):
    """Системный прокси указывает в никуда — запрос всё равно идёт напрямую на 127.0.0.1."""
    import importlib
    import json
    import threading
    import urllib.request
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from pcdoctor.sources import lhm

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"Text": "Sensor", "Children": []}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    dead = {"http": "http://127.0.0.1:1", "https": "http://127.0.0.1:1"}
    monkeypatch.setattr(urllib.request, "getproxies", lambda: dead)
    monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: False)
    try:
        importlib.reload(lhm)
        url = f"http://127.0.0.1:{server.server_port}/data.json"
        lhm.HttpLhm(url, timeout=2).read()  # с прокси здесь было бы «не запущена»
    finally:
        server.shutdown()
        monkeypatch.undo()
        importlib.reload(lhm)


def _imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_network_code_only_where_expected():
    """Сеть: LHM (127.0.0.1), панель (127.0.0.1) и проверка обновлений (только чтение)."""
    allowed = {"sources/lhm.py", "panel.py", "update.py"}
    net = {"urllib.request", "http.client", "socket", "requests", "httpx", "smtplib", "ftplib"}
    found = {p.relative_to(SRC).as_posix() for p in SRC.rglob("*.py") if _imports(p) & net}
    assert found <= allowed, found


def test_powershell_scripts_only_read():
    """Ни одной команды PowerShell, которая что-то меняет."""
    import re

    verbs = re.compile(
        r"\b(Set|Remove|New|Clear|Stop|Start|Restart|Invoke|Enable|Disable|Format|Install|"
        r"Uninstall|Register|Unregister|Add|Rename|Move|Copy|Update|Reset|Repair)-[A-Z]"
    )
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not verbs.search(text), f"{path.name}: {verbs.search(text).group(0)}"


# ---------- без тихих падений ----------


def test_unexpected_error_is_reported(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    def boom(*a, **kw):
        raise RuntimeError("сломалось")

    monkeypatch.setattr("pcdoctor.snapshot.collect", boom)
    assert main(["snapshot"]) == 1
    err = capsys.readouterr().err
    assert "сломалось" in err and "журнале" in err
    assert "сломалось" in (tmp_path / "pcdoctor" / "logs" / "pcdoctor.log").read_text("utf-8")


def test_no_console_streams(monkeypatch, tmp_path):
    """Запуск без консоли (pythonw): print не должен ронять программу."""
    import sys

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    assert main(["autostart", "status"]) in (0, 1)


def test_fastapi_telemetry_is_off_even_with_env(monkeypatch, tmp_path):
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector.example:4318")
    from pcdoctor.panel import create_app

    app = create_app(tmp_path / "h.db")
    cfg = app._telemetry
    assert cfg["auto_configure"] is False
    assert not any(cfg[k] for k in ("tracing", "metrics", "logs", "operation_spans"))


def test_portable_build_has_no_dev_packages():
    import importlib.util

    spec = importlib.util.spec_from_file_location("build", SRC.parents[1] / "tools" / "build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    names = {d.metadata["Name"].lower() for d in build.runtime_distributions()}
    assert {"fastapi", "uvicorn", "psutil", "nvidia-ml-py"} <= names
    assert not names & {"pytest", "ruff", "pyinstaller", "httpx2", "pip"}


def test_launchers_explain_unextracted_zip():
    """Запуск .cmd прямо из zip: Python рядом нет — запускалка ищет архив или объясняет."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("build", SRC.parents[1] / "tools" / "build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    for launcher in (build.LAUNCH_SETUP, build.LAUNCH_APP):
        assert launcher.index("pythonw.exe") < launcher.index("start ")
        assert "Спочатку розпакуйте" in launcher and "Сначала распакуйте" in launcher
        assert "chcp 65001" in launcher and "\r\n" in launcher
    assert "tar.exe" in build.LAUNCH_SETUP and "Telegram Desktop" in build.LAUNCH_SETUP


def test_tests_never_touch_the_real_profile():
    """Тесты не пишут в настоящий %LOCALAPPDATA%\\pcdoctor (журнал, история, настройки)."""
    from pcdoctor.config import app_dir

    real = Path(os.path.expandvars(r"%USERPROFILE%\AppData\Local")) / "pcdoctor"
    assert app_dir().resolve() != real.resolve()
