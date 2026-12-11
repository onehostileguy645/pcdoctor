"""Есть ли новая версия — единственное место, где программа сама выходит в интернет.

Раз в сутки читается маленький файл version.json с сайта программы (UPDATE_URL). Ничего не
отправляется: ни данных о компьютере, ни идентификаторов — обычный запрос страницы. Ничего не
скачивается и не устанавливается само: окно только предлагает открыть страницу загрузки.
Ссылка на загрузку принимается только с того же сайта, что и version.json.
"""

from __future__ import annotations

import json
import logging
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass

from pcdoctor import __version__

log = logging.getLogger(__name__)

# Адрес задаётся при выпуске версии (сайт на Vercel). Пусто — проверка выключена.
UPDATE_URL = ""
CHECK_EVERY = 24 * 3600
MAX_BYTES = 16 * 1024


@dataclass
class UpdateInfo:
    version: str
    page: str  # страница загрузки (открывается в браузере)
    notes: dict  # язык -> что нового


def parse_version(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", text)[:4]) or (0,)


def newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def same_site(url: str, base: str) -> bool:
    a, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(base)
    return a.scheme == "https" and a.netloc.lower() == b.netloc.lower()


def parse(data: bytes, base: str) -> UpdateInfo | None:
    """Разобрать version.json. Что-то не так — None (а не исключение)."""
    try:
        doc = json.loads(data.decode("utf-8"))
        version = str(doc["version"])
        page = urllib.parse.urljoin(base, str(doc.get("page") or "./"))
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return None
    if not same_site(page, base) or not re.fullmatch(r"\d+(\.\d+){0,3}", version):
        return None
    notes = doc.get("notes") if isinstance(doc.get("notes"), dict) else {}
    return UpdateInfo(version, page, {k: str(v)[:300] for k, v in notes.items()})


def check(url: str = UPDATE_URL, timeout: float = 10.0) -> UpdateInfo | None:
    """Новая версия или None (нет новой, нет адреса, нет интернета — всё равно None)."""
    if not url or not url.startswith("https://"):
        return None
    request = urllib.request.Request(url, headers={"User-Agent": f"pcdoctor/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:  # noqa: S310 — только https
            if not same_site(resp.geturl(), url):
                return None  # перенаправили на чужой сайт — не верим
            data = resp.read(MAX_BYTES + 1)
    except (OSError, ValueError) as e:
        log.info("Проверка обновлений: %s", e)
        return None
    if len(data) > MAX_BYTES:
        return None
    info = parse(data, url)
    return info if info and newer(info.version) else None
