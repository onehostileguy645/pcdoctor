"""Температуры из LibreHardwareMonitor через его встроенный веб-сервер (data.json).

Работает, только если пользователь сам запустил LibreHardwareMonitor
(от имени администратора) и включил веб-сервер. Мы его не ставим и не запускаем.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from pcdoctor.sources.base import LhmReading, Unavailable

DEFAULT_URL = "http://127.0.0.1:8085/data.json"

# Предпочтительные датчики CPU по порядку.
_CPU_SENSORS = ("CPU Package", "Core (Tctl/Tdie)", "Core Max", "Core Average")
_NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")


def _value(text: object) -> float | None:
    m = _NUM_RE.search(str(text or ""))
    return float(m.group(0).replace(",", ".")) if m else None


def _walk(node: dict, path: tuple[str, ...]):
    yield node, path
    for child in node.get("Children") or []:
        yield from _walk(child, (*path, str(node.get("Text", ""))))


def parse_lhm(data: dict) -> LhmReading:
    cpu: dict[str, float] = {}
    gpus: dict[str, float] = {}
    for node, path in _walk(data, ()):
        sensor_id = str(node.get("SensorId") or "")
        if "/temperature/" not in sensor_id:
            continue
        value = _value(node.get("Value"))
        if value is None:
            continue
        text = str(node.get("Text", ""))
        hardware = path[-2] if len(path) >= 2 else "?"  # .../<устройство>/Temperatures/<датчик>
        if sensor_id.startswith(("/intelcpu/", "/amdcpu/")):
            cpu[text] = value
        elif sensor_id.startswith("/gpu-") and text in ("GPU Core", "GPU Hot Spot"):
            gpus.setdefault(hardware, value)
    cpu_temp = next((cpu[s] for s in _CPU_SENSORS if s in cpu), None)
    return LhmReading(cpu_temp_c=cpu_temp, gpu_temps_c=gpus)


class HttpLhm:
    def __init__(self, url: str = DEFAULT_URL, timeout: float = 1.0) -> None:
        self.url = url
        self.timeout = timeout

    def read(self) -> LhmReading:
        try:
            with urllib.request.urlopen(self.url, timeout=self.timeout) as resp:
                data = json.load(resp)
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise Unavailable("программа LibreHardwareMonitor не запущена") from e
        return parse_lhm(data)
