"""Состояние питания видеокарт (D0 — работает, D3 — спит) через cfgmgr32.

Читается из свойств устройства в Диспетчере устройств Windows (DEVPKEY_Device_PowerData),
к самой видеокарте запрос не идёт.
"""

from __future__ import annotations

import ctypes
import re
import struct
from ctypes import wintypes

from pcdoctor.sources.base import GpuPower, Unavailable

DISPLAY_CLASS = "{4d36e968-e325-11ce-bfc1-08002be10318}"
CM_GETIDLIST_FILTER_PRESENT = 0x00000100
CM_GETIDLIST_FILTER_CLASS = 0x00000200
CR_SUCCESS = 0
CR_BUFFER_SMALL = 0x1A

_VEN_RE = re.compile(r"VEN_([0-9A-F]{4})", re.IGNORECASE)


class _Guid(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _DevPropKey(ctypes.Structure):
    _fields_ = [("fmtid", _Guid), ("pid", wintypes.ULONG)]


def _devpkey(pid: int) -> _DevPropKey:
    # {a45c254e-df1c-4efd-8020-67d146a850e0} — общий GUID свойств устройства.
    guid = _Guid(
        0xA45C254E,
        0xDF1C,
        0x4EFD,
        (ctypes.c_ubyte * 8)(0x80, 0x20, 0x67, 0xD1, 0x46, 0xA8, 0x50, 0xE0),
    )
    return _DevPropKey(guid, pid)


DEVPKEY_DEVICE_DESC = _devpkey(2)
DEVPKEY_FRIENDLY_NAME = _devpkey(14)
DEVPKEY_POWER_DATA = _devpkey(32)


def d_state_from_power_data(data: bytes) -> int | None:
    """CM_POWER_DATA: PD_Size (4 байта), PD_MostRecentPowerState (1 = D0 ... 4 = D3)."""
    if len(data) < 8:
        return None
    state = struct.unpack_from("<I", data, 4)[0]
    return state - 1 if 1 <= state <= 4 else None


def vendor_from_instance_id(instance_id: str) -> int | None:
    m = _VEN_RE.search(instance_id)
    return int(m.group(1), 16) if m else None


def _get_property(cfg, devinst: int, key: _DevPropKey) -> bytes | None:
    prop_type = wintypes.ULONG()
    size = wintypes.ULONG(0)
    cr = cfg.CM_Get_DevNode_PropertyW(
        devinst, ctypes.byref(key), ctypes.byref(prop_type), None, ctypes.byref(size), 0
    )
    if cr != CR_BUFFER_SMALL or size.value == 0:
        return None
    buf = (ctypes.c_ubyte * size.value)()
    cr = cfg.CM_Get_DevNode_PropertyW(
        devinst, ctypes.byref(key), ctypes.byref(prop_type), buf, ctypes.byref(size), 0
    )
    return bytes(buf[: size.value]) if cr == CR_SUCCESS else None


def _text(data: bytes | None) -> str | None:
    return data.decode("utf-16-le").rstrip("\x00") if data else None


class CfgMgrGpuPower:
    def read(self) -> list[GpuPower]:
        try:
            cfg = ctypes.WinDLL("cfgmgr32")
        except OSError as e:
            raise Unavailable("не удалось узнать состояние видеокарты") from e
        flags = CM_GETIDLIST_FILTER_CLASS | CM_GETIDLIST_FILTER_PRESENT
        size = wintypes.ULONG(0)
        if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), DISPLAY_CLASS, flags) != CR_SUCCESS:
            raise Unavailable("не удалось узнать состояние видеокарты")
        buf = ctypes.create_unicode_buffer(size.value)
        if cfg.CM_Get_Device_ID_ListW(DISPLAY_CLASS, buf, size.value, flags) != CR_SUCCESS:
            raise Unavailable("не удалось узнать состояние видеокарты")
        ids = [i for i in buf[: size.value].split("\x00") if i]

        result = []
        for instance_id in ids:
            devinst = wintypes.DWORD()
            if cfg.CM_Locate_DevNodeW(ctypes.byref(devinst), instance_id, 0) != CR_SUCCESS:
                continue
            name = _text(_get_property(cfg, devinst.value, DEVPKEY_FRIENDLY_NAME)) or _text(
                _get_property(cfg, devinst.value, DEVPKEY_DEVICE_DESC)
            )
            power = _get_property(cfg, devinst.value, DEVPKEY_POWER_DATA)
            result.append(
                GpuPower(
                    name=name or instance_id,
                    vendor_id=vendor_from_instance_id(instance_id),
                    d_state=d_state_from_power_data(power) if power else None,
                )
            )
        return result


MICROSOFT_VENDOR_ID = 0x1414  # «Базовый видеоадаптер Майкрософт» — не настоящая видеокарта

NO_NVIDIA = "none"
NVIDIA_ASLEEP = "asleep"
NVIDIA_AWAKE = "read"
NVIDIA_UNKNOWN = "unknown"


def nvidia_decision(power: list[GpuPower] | None, nvidia_vendor: int = 0x10DE) -> str:
    """Можно ли опросить NVIDIA через NVML, не разбудив её.

    Ноутбук с двумя видеокартами: NVIDIA часто спит, будить её нельзя.
    Компьютер, где NVIDIA — единственная видеокарта: она выводит изображение на экран
    и не спит никогда, даже если Windows не сообщила её состояние.
    """
    devices = power or []
    nvidia = [p for p in devices if p.vendor_id == nvidia_vendor]
    if not nvidia:
        return NO_NVIDIA
    if any(p.d_state is not None and p.d_state >= 3 for p in nvidia):
        return NVIDIA_ASLEEP
    if all(p.d_state == 0 for p in nvidia):
        return NVIDIA_AWAKE
    others = [p for p in devices if p.vendor_id not in (nvidia_vendor, MICROSOFT_VENDOR_ID, None)]
    return NVIDIA_UNKNOWN if others else NVIDIA_AWAKE
