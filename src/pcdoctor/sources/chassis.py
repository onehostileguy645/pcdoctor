"""Ноутбук это или настольный компьютер — по наличию батареи (GetSystemPowerStatus).

От этого зависят только советы: «поставьте ноутбук на ровную поверхность»
не подходит системному блоку. Ничего не меняется и не опрашивается, кроме Windows API.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

LAPTOP = "laptop"
DESKTOP = "desktop"

_NO_SYSTEM_BATTERY = 128
_UNKNOWN = 255


class _PowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", wintypes.BYTE),
        ("BatteryFlag", wintypes.BYTE),
        ("BatteryLifePercent", wintypes.BYTE),
        ("SystemStatusFlag", wintypes.BYTE),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


def form_from_battery_flag(flag: int) -> str | None:
    flag &= 0xFF
    if flag == _UNKNOWN:
        return None
    return DESKTOP if flag & _NO_SYSTEM_BATTERY else LAPTOP


def detect_form() -> str | None:
    """LAPTOP, DESKTOP или None, если Windows не знает."""
    try:
        status = _PowerStatus()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return None
        return form_from_battery_flag(status.BatteryFlag)
    except (OSError, AttributeError):
        return None
