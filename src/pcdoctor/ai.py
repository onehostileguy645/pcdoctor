"""Интерфейс для прямого вызова ИИ. Сейчас — только заглушка, выключенная по умолчанию.

Сетевого кода здесь нет. Отчёт передаётся ИИ вручную: report --copy и вставка в чат.
"""

from __future__ import annotations

from typing import Protocol


class AiUnavailable(Exception):  # noqa: N818 — это не ошибка, а «функция выключена»
    pass


class AiClient(Protocol):
    def ask(self, report: str) -> str: ...


class DisabledAi:
    def ask(self, report: str) -> str:
        raise AiUnavailable(
            "Прямой вызов ИИ выключен. Скопируйте отчёт командой "
            "«python -m pcdoctor report --copy» и вставьте его в чат с ИИ (Ctrl+V)."
        )


class StubAi:
    """Место для будущей реализации. Ничего никуда не отправляет."""

    def ask(self, report: str) -> str:
        raise AiUnavailable("Прямой вызов ИИ пока не реализован.")


def get_client(enabled: bool) -> AiClient:
    return StubAi() if enabled else DisabledAi()
