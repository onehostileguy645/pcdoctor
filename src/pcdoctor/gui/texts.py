"""Тексты окна: те же файлы web/i18n/<язык>.json, что и у веб-панели."""

from __future__ import annotations

import json
import time
from importlib import resources


class Texts:
    def __init__(self, lang: str = "ru") -> None:
        folder = resources.files("pcdoctor") / "web" / "i18n"
        path = folder / f"{lang}.json"
        if not path.is_file():
            path = folder / "ru.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))
        self.lang = self.data.get("lang", "ru")

    def raw(self, key: str):
        node = self.data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return key
            node = node[part]
        return node

    def __call__(self, key: str, **kw) -> str:
        value = self.raw(key)
        if isinstance(value, list):
            value = value[0]
        text = str(value)
        for k, v in kw.items():
            text = text.replace("{" + k + "}", str(v))
        return text

    def pair(self, key: str) -> tuple[str, str]:
        value = self.raw(key)
        if isinstance(value, list) and len(value) >= 2:
            return str(value[0]), str(value[1])
        return str(value), ""

    def plural(self, kind: str, n: int) -> str:
        forms = self.raw(f"plural.{kind}")
        if not isinstance(forms, dict):
            return str(n)
        n10, n100 = n % 10, n % 100
        if n10 == 1 and n100 != 11:
            form = "one"
        elif 2 <= n10 <= 4 and not 12 <= n100 <= 14:
            form = "few"
        else:
            form = "many"
        return str(forms.get(form, forms.get("other", "{n}"))).replace("{n}", str(n))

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
        return self("ago.day", n=round(sec / 86400))


def num(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}".replace(".", ",")
