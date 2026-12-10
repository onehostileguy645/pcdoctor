"""Счётчики производительности Windows (pdh.dll) и список видеокарт (DXGI).

Работает без прав администратора и для любой видеокарты (Intel, AMD, NVIDIA).
Имена счётчиков — английские (PdhAddEnglishCounterW), поэтому язык Windows не важен.
"""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes

from pcdoctor.sources.base import GpuCounters, Unavailable

PDH_FMT_DOUBLE = 0x00000200
PDH_FMT_NOCAP100 = 0x00008000
PDH_MORE_DATA = 0x800007D2
PDH_CSTATUS_VALID_DATA = 0
PDH_CSTATUS_NEW_DATA = 1

MB = 1024**2


class _CounterValue(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]


class _CounterValueItem(ctypes.Structure):
    _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", _CounterValue)]


class PdhQuery:
    """Постоянный запрос к счётчикам. Для счётчиков-скоростей (загрузка) значение —
    среднее между двумя последними вызовами collect(): при опросе раз в минуту это
    средняя загрузка за минуту."""

    def __init__(self, paths: list[str]) -> None:
        try:
            self._pdh = ctypes.WinDLL("pdh")
        except OSError as e:
            raise Unavailable("счётчики Windows недоступны") from e
        self._query = wintypes.HANDLE()
        if self._pdh.PdhOpenQueryW(None, None, ctypes.byref(self._query)) != 0:
            raise Unavailable("счётчики Windows недоступны")
        self._counters = {}
        for path in paths:
            handle = wintypes.HANDLE()
            status = self._pdh.PdhAddEnglishCounterW(self._query, path, None, ctypes.byref(handle))
            if status == 0:
                self._counters[path] = handle
        if not self._counters:
            self.close()
            raise Unavailable("в этой Windows нет таких счётчиков")
        self._pdh.PdhCollectQueryData(self._query)

    def collect(self) -> dict[str, dict[str, float]]:
        self._pdh.PdhCollectQueryData(self._query)
        return {path: _read_array(self._pdh, h) for path, h in self._counters.items()}

    def close(self) -> None:
        if self._query:
            self._pdh.PdhCloseQuery(self._query)
            self._query = wintypes.HANDLE()


def sample_counters(paths: list[str], interval: float) -> dict[str, dict[str, float]]:
    """Разовый замер счётчиков с подстановкой (*). Возвращает {путь: {экземпляр: значение}}.

    interval > 0 нужен для счётчиков-скоростей (загрузка): два замера с паузой.
    """
    query = PdhQuery(paths)
    try:
        if interval > 0:
            time.sleep(interval)
        return query.collect()
    finally:
        query.close()


def _read_array(pdh, handle) -> dict[str, float]:
    size = wintypes.DWORD(0)
    count = wintypes.DWORD(0)
    fmt = PDH_FMT_DOUBLE | PDH_FMT_NOCAP100
    status = pdh.PdhGetFormattedCounterArrayW(
        handle, fmt, ctypes.byref(size), ctypes.byref(count), None
    )
    if (status & 0xFFFFFFFF) != PDH_MORE_DATA or size.value == 0:
        return {}
    buf = ctypes.create_string_buffer(size.value)
    status = pdh.PdhGetFormattedCounterArrayW(
        handle, fmt, ctypes.byref(size), ctypes.byref(count), buf
    )
    if status != 0:
        return {}
    items = ctypes.cast(buf, ctypes.POINTER(_CounterValueItem))
    values = {}
    for i in range(count.value):
        item = items[i]
        if item.FmtValue.CStatus in (PDH_CSTATUS_VALID_DATA, PDH_CSTATUS_NEW_DATA):
            values[item.szName] = item.FmtValue.doubleValue
    return values


# ---------- ACPI-датчики температуры ----------

THERMAL_PATH = r"\Thermal Zone Information(*)\High Precision Temperature"


def tenths_kelvin_to_celsius(value: float) -> float:
    return round(value / 10 - 273.15, 1)


class PdhThermalZones:
    def read(self) -> list[float]:
        data = sample_counters([THERMAL_PATH], interval=0).get(THERMAL_PATH, {})
        temps = [tenths_kelvin_to_celsius(v) for v in data.values() if v > 0]
        # Отсекаем заведомо неверные значения (у некоторых ноутбуков датчик-заглушка).
        temps = [t for t in temps if 0 < t < 120]
        if not temps:
            raise Unavailable("датчиков температуры в корпусе нет")
        return temps


# ---------- Видеокарты ----------

ENGINE_PATH = r"\GPU Engine(*)\Utilization Percentage"
DEDICATED_PATH = r"\GPU Adapter Memory(*)\Dedicated Usage"
SHARED_PATH = r"\GPU Adapter Memory(*)\Shared Usage"

_LUID_RE = re.compile(r"luid_0x([0-9a-f]+)_0x([0-9a-f]+)", re.IGNORECASE)
_ENGTYPE_RE = re.compile(r"engtype_(.*)$", re.IGNORECASE)


def luid_key(high: int, low: int) -> str:
    return f"{high & 0xFFFFFFFF:08x}_{low & 0xFFFFFFFF:08x}"


def _instance_luid(instance: str) -> str | None:
    m = _LUID_RE.search(instance)
    return luid_key(int(m.group(1), 16), int(m.group(2), 16)) if m else None


def gpu_load_by_luid(engine_values: dict[str, float]) -> dict[str, float]:
    """Загрузка видеокарты как в Диспетчере задач.

    Сумма по процессам для каждого типа движка (3D, Copy, VideoDecode...),
    затем максимум по типам.
    """
    per_type: dict[str, dict[str, float]] = {}
    for instance, value in engine_values.items():
        luid = _instance_luid(instance)
        m = _ENGTYPE_RE.search(instance)
        if luid is None or m is None:
            continue
        bucket = per_type.setdefault(luid, {})
        bucket[m.group(1)] = bucket.get(m.group(1), 0.0) + value
    return {luid: min(100.0, max(types.values())) for luid, types in per_type.items()}


def memory_by_luid(values: dict[str, float]) -> dict[str, float]:
    result: dict[str, float] = {}
    for instance, value in values.items():
        luid = _instance_luid(instance)
        if luid is not None:
            result[luid] = result.get(luid, 0.0) + value
    return result


class _Luid(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _AdapterDesc1(ctypes.Structure):
    _fields_ = [
        ("Description", ctypes.c_wchar * 128),
        ("VendorId", ctypes.c_uint),
        ("DeviceId", ctypes.c_uint),
        ("SubSysId", ctypes.c_uint),
        ("Revision", ctypes.c_uint),
        ("DedicatedVideoMemory", ctypes.c_size_t),
        ("DedicatedSystemMemory", ctypes.c_size_t),
        ("SharedSystemMemory", ctypes.c_size_t),
        ("AdapterLuid", _Luid),
        ("Flags", ctypes.c_uint),
    ]


class _Guid(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


_IID_IDXGIFactory1 = _Guid(
    0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87)
)
_DXGI_ERROR_NOT_FOUND = 0x887A0002
_DXGI_ADAPTER_FLAG_SOFTWARE = 2
# Номера методов в таблице COM-интерфейсов DXGI.
_RELEASE = 2
_ENUM_ADAPTERS1 = 12
_GET_DESC1 = 10


def _com_call(obj, index, restype, *argtypes):
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtable[index])


def list_adapters() -> list[tuple[str, int, int, str]]:
    """Список видеокарт: (название, производитель, видеопамять в байтах, LUID).

    Читаются только описания адаптеров — устройство Direct3D не создаётся.
    """
    try:
        dxgi = ctypes.WinDLL("dxgi")
    except OSError as e:
        raise Unavailable("DirectX недоступен") from e
    factory = ctypes.c_void_p()
    hr = dxgi.CreateDXGIFactory1(ctypes.byref(_IID_IDXGIFactory1), ctypes.byref(factory))
    if hr != 0 or not factory:
        raise Unavailable("не удалось получить список видеокарт")
    adapters = []
    try:
        enum = _com_call(
            factory, _ENUM_ADAPTERS1, ctypes.c_long, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)
        )
        i = 0
        while True:
            adapter = ctypes.c_void_p()
            hr = enum(factory, i, ctypes.byref(adapter))
            if (hr & 0xFFFFFFFF) == _DXGI_ERROR_NOT_FOUND or hr != 0:
                break
            try:
                desc = _AdapterDesc1()
                get_desc = _com_call(
                    adapter, _GET_DESC1, ctypes.c_long, ctypes.POINTER(_AdapterDesc1)
                )
                if get_desc(adapter, ctypes.byref(desc)) == 0 and not (
                    desc.Flags & _DXGI_ADAPTER_FLAG_SOFTWARE
                ):
                    luid = luid_key(desc.AdapterLuid.HighPart, desc.AdapterLuid.LowPart)
                    adapters.append(
                        (desc.Description, desc.VendorId, desc.DedicatedVideoMemory, luid)
                    )
            finally:
                _com_call(adapter, _RELEASE, ctypes.c_ulong)(adapter)
            i += 1
    finally:
        _com_call(factory, _RELEASE, ctypes.c_ulong)(factory)
    return adapters


class PdhGpuCounters:
    def __init__(self, interval: float = 1.0) -> None:
        self.interval = interval

    def read(self) -> list[GpuCounters]:
        adapters = list_adapters()
        if not adapters:
            raise Unavailable("видеокарта не найдена")
        data = sample_counters([ENGINE_PATH, DEDICATED_PATH, SHARED_PATH], self.interval)
        load = gpu_load_by_luid(data.get(ENGINE_PATH, {}))
        dedicated = memory_by_luid(data.get(DEDICATED_PATH, {}))
        shared = memory_by_luid(data.get(SHARED_PATH, {}))
        has_counters = bool(data.get(ENGINE_PATH) or data.get(DEDICATED_PATH))
        result = []
        for name, vendor, vram, luid in adapters:
            result.append(
                GpuCounters(
                    name=name,
                    vendor_id=vendor,
                    load_percent=load.get(luid, 0.0) if has_counters else None,
                    dedicated_used_mb=dedicated[luid] / MB if luid in dedicated else None,
                    dedicated_total_mb=vram / MB if vram else None,
                    shared_used_mb=shared[luid] / MB if luid in shared else None,
                )
            )
        return result
