"""Очистка текстов от личных данных и обрезка до разумной длины."""

from __future__ import annotations

import os
import re

HIDDEN = "<скрыто>"
MAX_LEN = 200

# Слишком общие имена учётных записей: замена по всему тексту испортила бы обычные слова.
_GENERIC_NAMES = {"user", "admin", "administrator", "пользователь", "администратор", "guest"}

_USERS_PATH = re.compile(r"(?i)([a-z]:\\users\\)[^\\/\s\"'<>]+")
_SID = re.compile(r"\bS-1-5-21(?:-\d+){3,4}\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SPACES = re.compile(r"\s+")
# Невидимые символы направления текста (Windows вставляет их в даты) и управляющие символы.
_INVISIBLE = re.compile(r"[‎‏‪-‮⁦-⁩\x00-\x08\x0b\x0c\x0e-\x1f]")


def _identity_words() -> list[str]:
    words = []
    for var in ("USERNAME", "COMPUTERNAME", "USERDOMAIN"):
        value = os.environ.get(var, "").strip()
        if len(value) >= 3 and value.lower() not in _GENERIC_NAMES:
            words.append(value)
    return words


def clean(text: str | None, extra_words: list[str] | None = None, max_len: int = MAX_LEN) -> str:
    """Убрать имя пользователя, имя компьютера, SID и e-mail; схлопнуть пробелы; обрезать."""
    if not text:
        return ""
    text = _INVISIBLE.sub("", text)
    text = _USERS_PATH.sub(r"\1" + HIDDEN, text)
    text = _SID.sub(HIDDEN, text)
    text = _EMAIL.sub(HIDDEN, text)
    words = _identity_words() if extra_words is None else extra_words
    for word in words:
        text = re.sub(rf"(?i)(?<![\w-]){re.escape(word)}(?![\w-])", HIDDEN, text)
    text = _SPACES.sub(" ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text
