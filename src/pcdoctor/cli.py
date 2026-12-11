"""Командная строка: python -m pcdoctor ..."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from pcdoctor import __version__
from pcdoctor.config import load_config
from pcdoctor.logging_setup import log_uncaught, setup_logging

log = logging.getLogger(__name__)

COMMANDS = {
    "app": "открыть окно приложения (то же, что запуск без команды)",
    "snapshot": "снять снимок состояния ПК",
    "events": "собрать события из журналов Windows",
    "report": "отчёт для ИИ-помощника в формате Markdown",
    "run": "фоновое наблюдение: замер раз в минуту",
    "panel": "панель в браузере (только на этом компьютере)",
    "autostart": "автозапуск наблюдения при входе в Windows: on, off или status",
    "setup": "установить pcdoctor как приложение (окно установки)",
    "uninstall": "удалить установленный pcdoctor (окно удаления)",
    "update-apply": "служебная: поставить скачанное обновление (запускает сама программа)",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pcdoctor", description="Диагностика ПК")
    parser.add_argument("--version", action="version", version=f"pcdoctor {__version__}")
    parser.add_argument("--config", type=Path, help="путь к config.toml")
    sub = parser.add_subparsers(dest="command", metavar="команда")
    subparsers = {
        name: sub.add_parser(name, help=help_text) for name, help_text in COMMANDS.items()
    }
    events = subparsers["events"]
    events.add_argument("--days", type=int, default=7, help="за сколько дней (по умолчанию 7)")
    events.add_argument("--json", action="store_true", help="вывести в формате JSON")
    report = subparsers["report"]
    report.add_argument("--copy", action="store_true", help="скопировать отчёт в буфер обмена")
    report.add_argument("--out", type=Path, help="сохранить отчёт в файл")
    report.add_argument("--ask-ai", action="store_true", help="отправить отчёт ИИ (пока выключено)")
    subparsers["app"].add_argument("--db", type=Path, help=argparse.SUPPRESS)
    subparsers["app"].add_argument(
        "--tray", action="store_true", help="запуститься сразу в значок возле часов"
    )
    panel = subparsers["panel"]
    panel.add_argument("--port", type=int, default=8765, help="порт (по умолчанию 8765)")
    panel.add_argument("--no-browser", action="store_true", help="не открывать браузер")
    panel.add_argument("--db", type=Path, help=argparse.SUPPRESS)  # демо и проверки
    subparsers["run"].add_argument(
        "--interval", type=float, default=60, help="секунд между замерами (по умолчанию 60)"
    )
    subparsers["run"].add_argument("--hidden", action="store_true", help=argparse.SUPPRESS)
    auto = subparsers["autostart"]
    auto.add_argument("action", choices=["on", "off", "status"])
    apply = subparsers["update-apply"]
    apply.add_argument("--wait-pid", type=int, required=True)
    apply.add_argument("--start", choices=["app", "tray", "none"], default="app")
    auto.add_argument("--yes", action="store_true", help="не спрашивать подтверждение")
    return parser


def _ensure_streams() -> None:
    """Без консоли (pythonw, планировщик задач) sys.stdout равен None и print падает."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115


def main(argv: list[str] | None = None) -> int:
    _ensure_streams()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        # Запуск без команды (ярлык, двойной щелчок) — открываем окно приложения.
        args = parser.parse_args(["app"])

    cfg, error = load_config(args.config)
    log_file = setup_logging(cfg)
    log_uncaught()
    if error:
        log.warning(error)
    log.info("Команда %s, версия %s", args.command, __version__)
    try:
        return _dispatch(args, cfg)
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        log.exception("Команда %s упала", args.command)
        where = f" Подробности в журнале: {log_file}" if log_file else ""
        print(f"Что-то пошло не так: {e}.{where}", file=sys.stderr)
        if args.command in ("app", "setup", "uninstall"):
            _show_error(f"Что-то пошло не так: {e}.{where}")
        elif getattr(sys, "frozen", False) and args.command == "panel":
            try:  # иначе окно исчезнет без объяснений
                input("Нажмите Enter, чтобы закрыть окно.")
            except (EOFError, OSError, RuntimeError):
                pass
        return 1


def _show_error(text: str) -> None:
    """У окна приложения нет консоли: ошибку показываем обычным окном Windows."""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "pcdoctor", 0x10)
    except (OSError, AttributeError):
        pass


def _dispatch(args: argparse.Namespace, cfg) -> int:
    if args.command == "app":
        from pcdoctor.gui.main import run_app

        return run_app(db_path=args.db, tray_only=args.tray)

    if args.command == "update-apply":
        from pcdoctor.update import apply

        return apply(args.wait_pid, args.start)

    if args.command in ("setup", "uninstall"):
        from pcdoctor.gui.setup import run_setup, run_uninstall

        return run_setup() if args.command == "setup" else run_uninstall()

    if args.command == "snapshot":
        from pcdoctor.snapshot import collect
        from pcdoctor.snapshot_table import render

        print(render(collect()))
        return 0

    if args.command == "events":
        import json

        from pcdoctor.events import collect_events
        from pcdoctor.events_text import render as render_events
        from pcdoctor.events_text import to_json_dict

        days = max(1, min(args.days, 90))
        report = collect_events(days)
        if args.json:
            print(json.dumps(to_json_dict(report), ensure_ascii=False, indent=2))
        else:
            print(render_events(report))
        return 1 if report.error else 0

    if args.command == "autostart":
        from pcdoctor.autostart import command

        return command(args.action, assume_yes=args.yes)

    if args.command == "run":
        from pcdoctor.runner import run

        if args.hidden and getattr(sys, "frozen", False):
            import ctypes

            ctypes.windll.kernel32.FreeConsole()  # запуск из Планировщика — без окна

        return run(interval=max(5.0, args.interval))

    if args.command == "panel":
        from pcdoctor.panel import serve

        return serve(
            port=args.port,
            db_path=args.db,
            open_browser=not args.no_browser,
            lang=cfg.language or "ru",
        )

    if args.command == "report":
        return report_command(args, cfg)

    print(f"Команда «{args.command}» ещё не реализована.")
    return 0


def report_command(args: argparse.Namespace, cfg, collect=None, copy=None) -> int:
    from pcdoctor.ai import AiUnavailable, get_client
    from pcdoctor.clipboard import ClipboardError, copy_text
    from pcdoctor.report import collect_report_data, render

    collect = collect or collect_report_data
    copy = copy or copy_text
    if args.ask_ai:
        client = get_client(cfg.ai_enabled)
        try:
            # Выключенный клиент отвечает сразу, отчёт ради этого не собираем.
            report = render(collect(cfg.language or "ru")) if cfg.ai_enabled else ""
            print(client.ask(report))
            return 0
        except AiUnavailable as e:
            print(e)
            return 2

    text = render(collect(cfg.language or "ru"))
    if args.out:
        try:
            args.out.write_text(text, encoding="utf-8")
        except OSError as e:
            print(f"Не удалось сохранить отчёт в {args.out}: {e}")
            return 1
        print(f"Отчёт сохранён: {args.out}")
    if args.copy:
        try:
            copy(text)
        except ClipboardError as e:
            print(f"Не удалось скопировать: {e}.")
            return 1
        print(
            f"Отчёт скопирован ({len(text)} символов). "
            "Откройте чат с ИИ и нажмите Ctrl+V, затем Enter."
        )
    if not args.out and not args.copy:
        print(text)
    return 0
