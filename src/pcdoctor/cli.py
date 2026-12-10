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
    for name, help_text in COMMANDS.items():
        sub.add_parser(name, help=help_text)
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

    print(f"Команда «{args.command}» ещё не реализована.")
    return 0
