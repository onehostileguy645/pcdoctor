"""Командная строка: python -m pcdoctor ..."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from pcdoctor import __version__
from pcdoctor.config import load_config
from pcdoctor.logging_setup import setup_logging

log = logging.getLogger(__name__)

COMMANDS = {
    "snapshot": "снять снимок состояния ПК",
    "events": "собрать события из журналов Windows",
    "report": "сформировать понятный отчёт",
    "run": "всё сразу: снимок, события и отчёт",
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
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    cfg, error = load_config(args.config)
    setup_logging(cfg)
    if error:
        log.warning(error)
    log.info("Команда %s, версия %s", args.command, __version__)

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

    print(f"Команда «{args.command}» ещё не реализована.")
    return 0
