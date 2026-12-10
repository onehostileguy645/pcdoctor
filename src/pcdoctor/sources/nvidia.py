"""Видеокарты NVIDIA через NVML (библиотека из драйвера NVIDIA).

Вызывать только когда видеокарта не спит: обращение к NVML может её разбудить.
Решение об этом принимает snapshot.collect.
"""

from __future__ import annotations

from pcdoctor.sources.base import NvidiaReading, Unavailable

MB = 1024**2


class NvmlNvidia:
    def read(self) -> list[NvidiaReading]:
        try:
            import pynvml
        except ImportError as e:
            raise Unavailable("модуль NVML не установлен") from e
        try:
            pynvml.nvmlInit()
        except pynvml.NVMLError as e:
            raise Unavailable("драйвер NVIDIA не отвечает") from e
        try:
            result = []
            for i in range(pynvml.nvmlDeviceGetCount()):
                h = pynvml.nvmlDeviceGetHandleByIndex(i)
                result.append(
                    NvidiaReading(
                        name=_safe(lambda h=h: pynvml.nvmlDeviceGetName(h)) or "NVIDIA",
                        temperature_c=_safe(
                            lambda h=h: float(
                                pynvml.nvmlDeviceGetTemperature(h, pynvml.NVML_TEMPERATURE_GPU)
                            )
                        ),
                        load_percent=_safe(
                            lambda h=h: float(pynvml.nvmlDeviceGetUtilizationRates(h).gpu)
                        ),
                        vram_used_mb=_safe(lambda h=h: pynvml.nvmlDeviceGetMemoryInfo(h).used / MB),
                        vram_total_mb=_safe(
                            lambda h=h: pynvml.nvmlDeviceGetMemoryInfo(h).total / MB
                        ),
                        max_operating_c=_threshold(pynvml, h, "NVML_TEMPERATURE_THRESHOLD_GPU_MAX"),
                        slowdown_c=_threshold(pynvml, h, "NVML_TEMPERATURE_THRESHOLD_SLOWDOWN"),
                    )
                )
            return result
        finally:
            pynvml.nvmlShutdown()


def _threshold(pynvml, handle, name: str) -> float | None:
    """Температурный порог, который видеокарта сообщает о себе сама (как в nvidia-smi -q)."""
    kind = getattr(pynvml, name, None)
    if kind is None:
        return None
    value = _safe(lambda: float(pynvml.nvmlDeviceGetTemperatureThreshold(handle, kind)))
    return value or None


def _safe(fn):
    """Отдельный датчик может не поддерживаться — тогда None, а не ошибка."""
    try:
        value = fn()
    except Exception:
        return None
    return value.decode() if isinstance(value, bytes) else value
