"""Тексты окна: те же файлы web/i18n/<язык>.json, что и у веб-панели."""

from __future__ import annotations

import time

from pcdoctor import i18n

_DECIMAL = [","]  # разделитель дробной части текущего языка (в английском — точка)


class Texts:
    def __init__(self, lang: str = "ru") -> None:
        self.lang = lang if lang in i18n.LANGS else "ru"
        self.data = i18n.load(self.lang)
        _DECIMAL[0] = self.data.get("rules", {}).get("decimal", ",")

    def raw(self, key: str):
        node = self.data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return key
            node = node[part]
        return i18n.tk_safe(node, self.lang)

    def safe(self, value):
        """Текст не из файлов перевода (находки, названия программ) — для рисования."""
        return i18n.tk_safe(value, self.lang)

    def __call__(self, key: str, **kw) -> str:
        value = self.raw(key)
        if isinstance(value, list):
            value = value[0]
        text = str(value)
        for k, v in kw.items():
            text = text.replace("{" + k + "}", str(v))
        return i18n.tk_safe(text, self.lang)

    def pair(self, key: str) -> tuple[str, str]:
        value = self.raw(key)
        if isinstance(value, list) and len(value) >= 2:
            return str(value[0]), str(value[1])
        return str(value), ""

    def plural(self, kind: str, n: int) -> str:
        forms = self.raw(f"plural.{kind}")
        if not isinstance(forms, dict):
            return str(n)
        form = i18n.plural_form(self.lang, n)
        text = str(forms.get(form, forms.get("other", "{n}"))).replace("{n}", str(n))
        return i18n.tk_safe(text, self.lang)

    def subject(self, text: str) -> str:
        return i18n.tk_safe(i18n.translate_subject(text, self.lang), self.lang)

    def ago(self, ts: float | None, now: float | None = None) -> str:
        if ts is None:
            return "—"
        sec = max(0.0, (now or time.time()) - ts)
        if sec < 90:
            return self("ago.now")
        if sec < 3600:
            return self("ago.min", n=round(sec / 60))
        if sec < 86400:
            return self("ago.hour", n=round(sec / 3600))
        return self("ago.day", days=self.plural("days", round(sec / 86400)))


def num(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}".replace(".", _DECIMAL[0])
