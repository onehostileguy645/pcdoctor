"""Локальная веб-панель: http://127.0.0.1:<порт>, только для этого компьютера.

Панель сама ничего не замеряет: читает историю и состояние, которые пишет фоновое
наблюдение (Runner). Пока страницу никто не открыл, сервер только ждёт запросов.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import sys
import threading
import time
from contextlib import asynccontextmanager
from importlib import resources
from pathlib import Path

import psutil
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from pcdoctor import metrics as m
from pcdoctor.findings import RED, YELLOW, Finding
from pcdoctor.history import History
from pcdoctor.rules_config import RulesConfig, load_rules

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
STALE_AFTER = 5 * 60  # последний замер старше — «нет свежих данных»
PERIODS = {"24h": (24 * 3600, 300), "7d": (7 * 24 * 3600, 3600)}  # окно, шаг точки
LANGUAGES = ("ru",)  # новый язык: добавить web/i18n/<код>.json и код сюда

WEB = resources.files("pcdoctor") / "web"
# FastAPI умеет отправлять телеметрию (OpenTelemetry), если её включить переменной среды.
# Выключаем явно: никакая переменная среды не должна заставить панель что-то отправлять.
NO_TELEMETRY = {
    "auto_configure": False,
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
}
SECURITY_HEADERS = {
    # Только свои файлы, никаких внешних адресов; страницу нельзя встроить в чужой сайт.
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class _Guard(BaseHTTPMiddleware):
    """Запросы, меняющие что-то (POST), — только со страницы самой панели."""

    def __init__(self, app, port: int) -> None:
        super().__init__(app)
        self.origins = {f"http://{HOST}:{port}", f"http://localhost:{port}"}

    async def dispatch(self, request: Request, call_next):
        if request.method not in ("GET", "HEAD") and (
            request.headers.get("origin") not in self.origins
        ):
            return JSONResponse({"detail": "запрос не со страницы панели"}, status_code=403)
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response


# ---------- данные для страницы ----------


def _level(findings: list[dict], prefixes: tuple[str, ...]) -> str:
    """Худший цвет среди находок, чей rule_id начинается с одного из префиксов."""
    found = {f["severity"] for f in findings if f["rule_id"].startswith(prefixes)}
    return RED if RED in found else YELLOW if YELLOW in found else "ok"


def build_status(h: History, rules: RulesConfig, now: float, lang: str = "ru") -> dict:
    tick = h.latest_tick()
    state = h.get_state("findings")
    ctx = (h.get_state("context") or (0, {}))[1]
    findings: list[dict] = state[1] if state else []
    if tick is None:
        return {"status": "empty", "lang": lang, "cards": [], "updated": None}

    ts, values = tick
    age = now - ts
    levels = {f["severity"] for f in findings}
    if age > STALE_AFTER:
        status = "stale"
    else:
        status = RED if RED in levels else YELLOW if YELLOW in levels else "ok"

    cards: list[dict] = []
    board_ok = m.BOARD_TEMP in values and not board_temp_is_fake(h, now)
    temp_kind = "cpu" if m.CPU_TEMP in values else "board" if board_ok else None
    cards.append(
        {
            "id": "cpu",
            "level": _level(findings, ("cpu_temp", "throttling")),
            "load": values.get(m.CPU_LOAD),
            "temp": values.get(m.CPU_TEMP)
            if temp_kind == "cpu"
            else (values.get(m.BOARD_TEMP) if temp_kind == "board" else None),
            "temp_kind": temp_kind,
            "throttled": values.get(m.PASSIVE_LIMIT, 100) < 100,
        }
    )
    if m.RAM in values:
        cards.append(
            {
                "id": "ram",
                "level": _level(findings, ("ram",)),
                "percent": values[m.RAM],
                "swap": values.get(m.SWAP),
                "yellow": rules.get("ram", "yellow_percent"),
            }
        )
    system = ctx.get("system_drive", "C:")
    for name in sorted({k for k in values if k.startswith(m.DISK_PREFIX)}):
        parts = m.split(name)
        if not parts or parts[2] != "free_percent":
            continue
        mount = parts[1]
        cards.append(
            {
                "id": "disk",
                "mount": mount,
                "system": mount.lower() == system.lower(),
                "level": _level(findings, (f"disk_free:{mount}",)),
                "free_percent": values[name],
                "free_gb": values.get(m.disk(mount, "free_gb")),
                "yellow": rules.get("disk_free", "yellow_percent"),
            }
        )
    health = h.get_state("disk_health")
    if health and health[1]:
        cards.append(
            {
                "id": "disk_health",
                "level": _level(findings, ("disk_health", "disk_wear", "disk_temp", "disk_errors")),
                "disks": [
                    {"name": d["name"], "health": d["health"], "wear": d["wear_percent"]}
                    for d in health[1]
                ],
            }
        )
    gpu_names = ctx.get("gpu_names", {})
    slugs = {m.split(k)[1] for k in values if k.startswith(m.GPU_PREFIX) and m.split(k)}
    for slug in sorted(slugs):
        d_state = values.get(m.gpu(slug, "d_state"))
        cards.append(
            {
                "id": "gpu",
                "name": gpu_names.get(slug, slug),
                "level": _level(findings, (f"gpu_temp:{slug}",)),
                "load": values.get(m.gpu(slug, "load")),
                "temp": values.get(m.gpu(slug, "temp")),
                "asleep": d_state is not None and d_state >= 3,
            }
        )
    try:
        uptime_days = (now - psutil.boot_time()) / 86400
    except (psutil.Error, OSError):
        uptime_days = None
    cards.append(
        {
            "id": "uptime",
            "level": _level(findings, ("uptime",)),
            "days": uptime_days,
            "yellow": rules.get("uptime", "yellow_days"),
        }  # fmt: skip
    )
    return {
        "status": status,
        "lang": lang,
        "updated": ts,
        "age": age,
        "counts": {
            RED: sum(f["severity"] == RED for f in findings),
            YELLOW: sum(f["severity"] == YELLOW for f in findings),
        },  # fmt: skip
        "cards": cards,
    }


FAKE_TEMP_MIN_SAMPLES = 30


def board_temp_is_fake(h: History, now: float) -> bool:
    """У многих настольных плат «датчик» Windows — заглушка: всегда одно и то же число
    (часто 27,8 °C). Если за сутки значение ни разу не изменилось, ему нельзя верить."""
    temps = h.window(m.BOARD_TEMP, now - 86400)
    return len(temps) >= FAKE_TEMP_MIN_SAMPLES and max(temps) - min(temps) < 0.5


def build_series(h: History, rules: RulesConfig, period: str, now: float) -> dict:
    window, bucket = PERIODS[period]
    since = now - window
    ctx = (h.get_state("context") or (0, {}))[1]

    def line(metric: str, name: str = "") -> dict | None:
        points = h.series(metric, since, bucket)
        return {"name": name, "points": points} if points else None

    charts = []

    def chart(cid: str, unit: str, lines: list, zones: dict | None = None, **extra) -> None:
        lines = [x for x in lines if x]
        if lines:
            charts.append({"id": cid, "unit": unit, "lines": lines, "zones": zones, **extra})

    chart("cpu_load", "%", [line(m.CPU_LOAD)], {"max": 100})
    tjmax = ctx.get("tjmax")
    if h.metrics(m.CPU_TEMP, since):
        zones = None
        if tjmax:
            zones = {"yellow": tjmax - rules.get("cpu_temp", "idle_yellow_margin"),
                     "red": tjmax - rules.get("cpu_temp", "idle_red_margin"),
                     "limit": tjmax}  # fmt: skip
        chart("cpu_temp", "°C", [line(m.CPU_TEMP)], zones)
    elif not board_temp_is_fake(h, now):
        chart("board_temp", "°C", [line(m.BOARD_TEMP)])
    chart(
        "ram",
        "%",
        [line(m.RAM)],
        {
            "yellow": rules.get("ram", "yellow_percent"),
            "red": rules.get("ram", "red_percent"),
            "max": 100,
        },  # fmt: skip
    )
    disks = [
        line(name, m.split(name)[1])
        for name in h.metrics(m.DISK_PREFIX, since)
        if m.split(name) and m.split(name)[2] == "free_percent"
    ]
    chart(
        "disk_free",
        "%",
        disks,
        {
            "yellow": rules.get("disk_free", "yellow_percent"),
            "red": rules.get("disk_free", "red_percent"),
            "low_is_bad": True,
            "max": 100,
        },  # fmt: skip
    )
    gpu_names = ctx.get("gpu_names", {})
    gpus = [
        line(name, gpu_names.get(m.split(name)[1], m.split(name)[1]))
        for name in h.metrics(m.GPU_PREFIX, since)
        if m.split(name) and m.split(name)[2] == "load"
    ]
    chart("gpu_load", "%", gpus, {"max": 100})
    return {"period": period, "from": int(since), "to": int(now), "bucket": bucket,
            "charts": charts}  # fmt: skip


def build_findings(h: History, now: float) -> dict:
    from pcdoctor.report import past_findings

    state = h.get_state("findings")
    current = state[1] if state else []
    as_findings = [Finding(**f) for f in current]
    past = [
        {"title": p.title, "severity": p.worst, "times": p.times, "last": p.last.timestamp()}
        for p in past_findings(h, now, as_findings)
    ]
    return {"updated": state[0] if state else None, "current": current, "past": past}


def build_events(h: History) -> dict:
    from pcdoctor.events import CATEGORIES

    state = h.get_state("events")
    if not state:
        return {"updated": None, "categories": []}
    data = state[1]
    categories = []
    for cat in CATEGORIES:
        groups = [g for g in data.get("groups", []) if g["category"] == cat]
        categories.append(
            {
                "id": cat,
                "total": sum(g["count"] for g in groups),
                "groups": [
                    {k: g[k] for k in ("subject", "count", "last", "example")} for g in groups
                ],
            }
        )
    return {"updated": state[0], "error": data.get("error"), "categories": categories}


# ---------- приложение ----------


def create_app(
    db_path: Path | None = None,
    port: int = DEFAULT_PORT,
    lang: str = "ru",
    rules: RulesConfig | None = None,
    make_report=None,
    copy=None,
) -> FastAPI:
    history = History(db_path, any_thread=True)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        history.close()

    app = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
        telemetry=NO_TELEMETRY,
    )
    app.add_middleware(_Guard, port=port)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])

    db_lock = threading.Lock()
    report_lock = threading.Lock()
    rules = rules or load_rules()
    lang = lang if lang in LANGUAGES else "ru"
    app.state.history = history

    def read(fn, *args):
        with db_lock:
            return fn(history, *args)

    @app.get("/api/status")
    def status() -> dict:
        return read(build_status, rules, time.time(), lang)

    @app.get("/api/series")
    def series(period: str = "24h") -> dict:
        if period not in PERIODS:
            raise HTTPException(400, "period: 24h или 7d")
        return read(build_series, rules, period, time.time())

    @app.get("/api/findings")
    def findings() -> dict:
        return read(build_findings, time.time())

    @app.get("/api/events")
    def events() -> dict:
        return read(build_events)

    @app.post("/api/report")
    def report() -> dict:
        nonlocal make_report, copy
        if make_report is None:
            from pcdoctor.report import collect_report_data, render

            def make_report() -> str:
                return render(collect_report_data(lang))

        if copy is None:
            from pcdoctor.clipboard import copy_text as copy
        if not report_lock.acquire(blocking=False):
            raise HTTPException(409, "отчёт уже собирается")
        try:
            text = make_report()
        except Exception as e:
            log.exception("Отчёт для ИИ не собрался")
            raise HTTPException(500, "отчёт не собрался, подробности в журнале") from e
        finally:
            report_lock.release()
        try:
            copy(text)
            return {"copied": True, "chars": len(text)}
        except Exception as e:  # буфер занят и т. п. — отдадим текст для ручного копирования
            log.warning("Не удалось скопировать отчёт: %s", e)
            return {"copied": False, "chars": len(text), "text": text}

    def static(name: str, media: str):
        def handler() -> Response:
            return FileResponse(str(WEB / name), media_type=media)

        return handler

    app.get("/", include_in_schema=False)(static("index.html", "text/html; charset=utf-8"))
    app.get("/app.js", include_in_schema=False)(static("app.js", "text/javascript"))
    app.get("/style.css", include_in_schema=False)(static("style.css", "text/css"))

    @app.get("/i18n/{code}.json", include_in_schema=False)
    def texts(code: str) -> Response:
        if code not in LANGUAGES:
            raise HTTPException(404)
        return FileResponse(str(WEB / "i18n" / f"{code}.json"), media_type="application/json")

    return app


# ---------- запуск ----------


def free_port(start: int = DEFAULT_PORT, attempts: int = 20) -> int:
    for port in range(start, start + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, port))
                return port
            except OSError:
                continue
    raise OSError(f"нет свободного порта в диапазоне {start}–{start + attempts - 1}")


def _server_class():
    import uvicorn

    class QuietServer(uvicorn.Server):
        """uvicorn просыпается 10 раз в секунду; нам хватит раза в секунду."""

        async def main_loop(self) -> None:
            while not await self.on_tick(0):
                await asyncio.sleep(1.0)

    return uvicorn, QuietServer


def serve(
    port: int = DEFAULT_PORT,
    db_path: Path | None = None,
    open_browser: bool = True,
    interval: float = 60,
    lang: str = "ru",
) -> int:
    from pcdoctor.config import app_dir
    from pcdoctor.runner import Runner, SingleInstance, _lower_priority

    _lower_priority()
    port = free_port(port)
    url = f"http://{HOST}:{port}/"

    stop = threading.Event()
    observer = None
    lock = None
    if db_path is None:  # своя база (демо, тесты) — без фонового наблюдения
        try:
            lock = SingleInstance(app_dir() / "run.lock")
        except OSError:
            print("Фоновое наблюдение уже запущено отдельно — панель будет показывать его данные.")
        if lock is not None:

            def observe() -> None:
                try:
                    runner = Runner(interval=interval, out=lambda text: log.info(text.strip()))
                except Exception as e:  # без наблюдения панель покажет «нет свежих данных»
                    log.exception("Фоновое наблюдение не запустилось")
                    print(f"Фоновое наблюдение не запустилось: {e}", file=sys.stderr)
                    return
                try:
                    runner.loop(stop)
                finally:
                    runner.close()

            observer = threading.Thread(target=observe, name="observer", daemon=True)
            observer.start()

    uvicorn, server_class = _server_class()
    config = uvicorn.Config(
        create_app(db_path, port, lang),
        host=HOST,
        port=port,
        log_level="warning",
        access_log=False,
        lifespan="on",
    )
    server = server_class(config)
    if open_browser:
        import webbrowser

        def open_when_ready() -> None:
            for _ in range(100):
                if server.started:
                    webbrowser.open(url)
                    return
                time.sleep(0.1)

        threading.Thread(target=open_when_ready, daemon=True).start()

    print(f"Панель pcdoctor: {url}\nОткройте этот адрес в браузере. Остановить — Ctrl+C.")
    try:
        server.run()
    finally:
        stop.set()
        if observer is not None:
            observer.join(timeout=10)
        if lock is not None:
            lock.release()
    return 0
