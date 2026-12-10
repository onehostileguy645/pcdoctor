"""Очистка текстов от личных данных.

Два слоя:
1. известные значения этого ПК (имя пользователя, имя ПК, серийные номера, MAC, IP) —
   точная замена без учёта регистра;
2. шаблоны на случай, если что-то пришло из текстов Windows: пути, MAC, IP, e-mail, SID, GUID.
Лишняя замена безопаснее пропущенной.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

USER = "<ПОЛЬЗОВАТЕЛЬ>"
PC = "<ИМЯ_ПК>"
SERIAL = "<СЕРИЙНЫЙ_НОМЕР>"
MAC = "<MAC>"
IP = "<IP>"
EMAIL = "<E-MAIL>"
SID = "<SID>"
GUID = "<ID>"
USER_DIR = "<ПАПКА_ПОЛЬЗОВАТЕЛЯ>"
PATH = "<ПУТЬ>"
FILE = "<файл>"

MAX_LEN = 200

# Слишком общие имена: замена по всему тексту испортила бы обычные слова.
_GENERIC = {
    "user", "admin", "administrator", "guest", "пользователь", "администратор",
    "default string", "to be filled by o.e.m.", "system serial number", "none", "n/a",
    "0", "00000000",
}  # fmt: skip
_MIN_LEN = 3

_INVISIBLE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\x00-\x08\x0b\x0c\x0e-\x1f]")
_SPACES = re.compile(r"\s+")

# Папка с пробелами («Мои фото») — часть пути, только если за ней идёт ещё «\».
_SEGMENT = r"[^\\\r\n\"'<>|:*?]{1,64}?"
_REST = rf"(?:{_SEGMENT}\\)*[^\s\"'<>|]*"
# Папка профиля целиком: C:\Users\<имя>\... — в пути бывают имена личных папок и файлов.
_USER_DIR = re.compile(rf"(?i)\b[a-z]:\\users\\{_REST}")
_ANY_PATH = re.compile(rf"(?i)(?:\b[a-z]:\\|\\\\[\w.$-]+\\){_REST}")
_SYSTEM_PREFIXES = (
    "c:\\windows",
    "c:\\program files",
    "c:\\programdata\\microsoft",
)
_KEEP_FILE = re.compile(r"(?i)\.(exe|dll|sys|drv|dmp)$")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SID = re.compile(r"\bS-1-5-21(?:-\d+){3,4}\b")
_GUID = re.compile(r"(?i)\{?\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b\}?")
_MAC = re.compile(r"(?i)(?<![0-9a-f:-])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f:-])")
_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
_IPV4 = re.compile(rf"(?<![\d.]){_OCTET}(?:\.{_OCTET}){{3}}(?![\d.])")
_IPV6 = re.compile(r"(?i)(?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?:%\w+)?(?![\w:])")


@dataclass
class PrivateValues:
    """Конкретные значения этого компьютера, которые нельзя показывать."""

    users: list[str] = field(default_factory=list)
    computers: list[str] = field(default_factory=list)
    serials: list[str] = field(default_factory=list)
    macs: list[str] = field(default_factory=list)
    ips: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> PrivateValues:
        users = [os.environ.get("USERNAME", ""), Path.home().name]
        computers = [os.environ.get("COMPUTERNAME", ""), os.environ.get("USERDOMAIN", "")]
        return cls(users=users, computers=computers)

    def merged(self, other: PrivateValues) -> PrivateValues:
        return PrivateValues(
            self.users + other.users,
            self.computers + other.computers,
            self.serials + other.serials,
            self.macs + other.macs,
            self.ips + other.ips,
        )


def _usable(value: str) -> bool:
    v = (value or "").strip()
    return len(v) >= _MIN_LEN and v.lower() not in _GENERIC


def _path_replacer(placeholder: str, keep_system: bool):
    def replace(match: re.Match) -> str:
        path = match.group(0).rstrip(".,;:)")
        tail = match.group(0)[len(path) :]
        if keep_system and path.lower().startswith(_SYSTEM_PREFIXES):
            return match.group(0)
        if re.fullmatch(r"(?i)[a-z]:\\?", path):
            return match.group(0)  # просто буква диска: «C:\»
        name = re.split(r"[\\/]", path)[-1]
        if name and _KEEP_FILE.search(name):
            return f"{placeholder}\\…\\{name}{tail}"
        return f"{placeholder}{tail}"

    return replace


def _replace_ipv6(match: re.Match) -> str:
    text = match.group(0)
    hexdigits = re.sub(r"[^0-9a-fA-F]", "", text.split("%")[0])
    if hexdigits and ("::" in text or text.count(":") >= 5):
        return IP
    return text  # например, время 17:30:45


def _replace_known(text: str, values: list[str], placeholder: str, whole_word: bool) -> str:
    # Длинные значения первыми: «Ivan Petrov» раньше, чем «Ivan».
    for value in sorted({v.strip() for v in values if _usable(v)}, key=len, reverse=True):
        escaped = re.escape(value)
        pattern = rf"(?<![\w-]){escaped}(?![\w-])" if whole_word else escaped
        text = re.sub(pattern, placeholder, text, flags=re.IGNORECASE)
    return text


def scrub(text: str, private: PrivateValues | None = None) -> str:
    """Убрать личные данные, сохранив переводы строк (подходит для всего отчёта)."""
    if not text:
        return ""
    private = private or PrivateValues.from_env()
    text = _INVISIBLE.sub("", text)
    # Сначала пути целиком (вместе с именем пользователя внутри), потом точные значения.
    text = _USER_DIR.sub(_path_replacer(USER_DIR, keep_system=False), text)
    text = _ANY_PATH.sub(_path_replacer(PATH, keep_system=True), text)
    # Длинные значения раньше коротких: «Ivan Petrov» уйдёт целиком, а не по частям.
    text = _replace_known(text, private.serials, SERIAL, whole_word=False)
    text = _replace_known(text, private.macs, MAC, whole_word=False)
    text = _replace_known(text, private.ips, IP, whole_word=False)
    text = _replace_known(text, private.users, USER, whole_word=True)
    text = _replace_known(text, private.computers, PC, whole_word=True)
    text = _EMAIL.sub(EMAIL, text)
    text = _SID.sub(SID, text)
    text = _GUID.sub(GUID, text)
    text = _MAC.sub(MAC, text)
    text = _IPV4.sub(IP, text)
    text = _IPV6.sub(_replace_ipv6, text)
    return text


def clean(text: str | None, private: PrivateValues | None = None, max_len: int = MAX_LEN) -> str:
    """Очистить короткий текст (сообщение события): убрать личное, схлопнуть пробелы, обрезать."""
    text = _SPACES.sub(" ", scrub(text or "", private)).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text
