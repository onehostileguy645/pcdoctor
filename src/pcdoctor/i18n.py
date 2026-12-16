"""Языки интерфейса: русский, украинский, английский, узбекский, испанский, китайский,
корейский, японский и хинди.

Тексты лежат в web/i18n/<язык>.json. Если в переводе чего-то нет, берётся русский текст:
лучше русская фраза, чем пустое место. Язык выбирает человек при первом запуске
(сохраняется в settings.json), до выбора — как в Windows.
"""

from __future__ import annotations

import ctypes
import json
import re
from functools import cache
from importlib import resources

LANGS = ("ru", "uk", "en", "uz", "es", "zh", "ko", "ja", "hi")
NAMES = {
    "ru": "Русский",
    "uk": "Українська",
    "en": "English",
    "uz": "O‘zbekcha",
    "es": "Español",
    "zh": "中文",
    "ko": "한국어",
    "ja": "日本語",
    "hi": "हिन्दी",
}
PICK_ORDER = ("uk", "ru", "en", "uz", "es", "hi", "zh", "ja", "ko")  # кнопки первого запуска
CHOOSE = (
    "Оберіть мову · Выберите язык · Choose your language · Tilni tanlang\n"
    "Elige tu idioma · भाषा चुनें · 选择语言 · 言語を選択 · 언어 선택"
)
CHANGE_LATER = (
    "Мову можна змінити в «Налаштуваннях» · Язык можно поменять в «Настройках» · "
    "You can change it later in Settings"
)
# Языки, где слово после числа не меняется: «3 天», «3 일», «3 日».
_ONE_FORM = ("uz", "zh", "ko", "ja")


def _folder():
    return resources.files("pcdoctor") / "web" / "i18n"


def _merge(base, other):
    if isinstance(base, dict) and isinstance(other, dict):
        return {k: _merge(base[k], other[k]) if k in other else base[k] for k in base} | {
            k: v for k, v in other.items() if k not in base
        }
    return other


@cache
def load(lang: str) -> dict:
    ru = json.loads((_folder() / "ru.json").read_text(encoding="utf-8"))
    if lang == "ru" or lang not in LANGS:
        return ru
    path = _folder() / f"{lang}.json"
    if not path.is_file():
        return ru
    return _merge(ru, json.loads(path.read_text(encoding="utf-8")))


def plural_form(lang: str, n: int) -> str:
    """one / few / many — как в русском и украинском; в английском one / many;
    в узбекском, китайском, корейском и японском после числа слово не меняется — одна форма."""
    if lang in _ONE_FORM:
        return "one"
    if lang in ("en", "es"):
        return "one" if n == 1 else "many"
    if lang == "hi":  # в хинди «один» — и 0, и 1
        return "one" if n in (0, 1) else "many"
    n10, n100 = n % 10, n % 100
    if n10 == 1 and n100 != 11:
        return "one"
    if 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        return "few"
    return "many"


# Tk в Windows рисует строку кусками примерно по 200 байт. Буква деванагари — 3 байта, и
# граница куска иногда режет слог («र्ट» → «र◌्ट»). Невидимый U+FEFF, которого нет в шрифте
# Nirmala UI, заставляет Tk начинать новый кусок; ставим его после каждого пробела — тогда
# граница всегда между словами. Только для экрана, в отчёт и буфер обмена не попадает.
_TK_SPLIT = "\ufeff"
_SPACE = re.compile(" (?!\ufeff)")


def tk_safe(value, lang: str):
    """Строка (или список/словарь строк), безопасная для рисования в Tk на этом языке."""
    if lang != "hi":
        return value
    if isinstance(value, str):
        return _SPACE.sub(" " + _TK_SPLIT, value)
    if isinstance(value, list):
        return [tk_safe(v, lang) for v in value]
    if isinstance(value, dict):
        return {k: tk_safe(v, lang) for k, v in value.items()}
    return value


def windows_language() -> str:
    """Язык Windows, если он один из наших; иначе английский."""
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except (OSError, AttributeError):
        return "en"
    return {0x19: "ru", 0x22: "uk", 0x43: "uz", 0x0A: "es", 0x04: "zh", 0x12: "ko",
            0x11: "ja", 0x39: "hi"}.get(lang_id, "en")  # fmt: skip


def current_language(config_language: str = "") -> str:
    """Выбор человека (settings.json) → config.toml → язык Windows."""
    from pcdoctor import settings

    chosen = settings.get("lang")
    if chosen in LANGS:
        return chosen
    if config_language in LANGS:
        return config_language
    return windows_language()


def language_chosen() -> bool:
    from pcdoctor import settings

    return settings.get("lang") in LANGS


# ---------- названия событий Windows ----------
# События описываются по-русски в events.py (так их понимают правила и отчёт для ИИ).
# Для экрана переводим по шаблонам из раздела "event_subjects".


@cache
def _subject_patterns() -> list[tuple[str, re.Pattern]]:
    ru = load("ru")["event_subjects"]
    patterns = []
    for key in ("bsod_code", "whea_fatal", "whea_corrected", "app_error", "app_hang"):
        regex = re.escape(ru[key])
        for name in ("code", "part", "app"):
            regex = regex.replace(re.escape("{" + name + "}"), f"(?P<{name}>.+?)")
        patterns.append((key, re.compile(f"^{regex}$")))
    return patterns


_DISK_SUFFIX = re.compile(r"^(?P<text>.+) \(диск (?P<n>\d+)\)$")


def translate_subject(subject: str, lang: str) -> str:
    if lang == "ru" or lang not in LANGS:
        return subject
    ru, tr = load("ru")["event_subjects"], load(lang)["event_subjects"]
    for key in ru:  # простые названия: «unexpected», «tdr», «bsod», «shutdown_…»
        if isinstance(ru[key], str) and subject == ru[key] and key in tr:
            return tr[key]
    suffix = ""
    m = _DISK_SUFFIX.match(subject)
    if m:
        subject, suffix = m.group("text"), tr["disk_suffix"].format(n=m.group("n"))
    if subject in tr["disk"]:
        return tr["disk"][subject] + suffix
    for key, pattern in _subject_patterns():
        m = pattern.match(subject)
        if m:
            params = m.groupdict()
            if "part" in params:
                params["part"] = tr["parts"].get(params["part"], params["part"])
            return tr[key].format(**params)
    return subject + suffix
