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

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from pcdoctor.dashboard import (  # noqa: F401 — часть API панели и тестов
    FAKE_TEMP_MIN_SAMPLES,
    PERIODS,
    STALE_AFTER,
    board_temp_is_fake,
    build_events,
    build_findings,
    build_series,
    build_status,
)
from pcdoctor.history import History
from pcdoctor.i18n import LANGS
from pcdoctor.rules_config import RulesConfig, load_rules

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
LANGUAGES = LANGS  # новый язык: добавить web/i18n/<код>.json и код в i18n.LANGS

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
