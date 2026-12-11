"""Батарея ноутбука: заряд (psutil) и «здоровье» — ёмкость сейчас против ёмкости новой
батареи. Ёмкости читаем у драйвера батареи (IOCTL_BATTERY_QUERY_INFORMATION): так делают
обычные утилиты, права администратора не нужны, ничего не меняется.
"""

from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes
from dataclasses import dataclass

import psutil

from pcdoctor.sources.base import Unavailable

log = logging.getLogger(__name__)


@dataclass
class BatteryInfo:
    percent: float | None
    plugged: bool | None
    seconds_left: int | None  # сколько осталось работы от батареи; None — неизвестно/заряжается
    design_mwh: int | None = None
    full_mwh: int | None = None
    cycles: int | None = None

    @property
    def health_percent(self) -> float | None:
        """Сколько ёмкости осталось от новой батареи, %. 100 % — как новая."""
        if self.design_mwh and self.full_mwh:
            return min(100.0, self.full_mwh / self.design_mwh * 100)
        return None


class _Guid(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]  # fmt: skip


GUID_DEVCLASS_BATTERY = _Guid(
    0x72631E54, 0x78A4, 0x11D0, (ctypes.c_ubyte * 8)(0xBC, 0xF7, 0x00, 0xAA, 0x00, 0xB7, 0xB3, 0x2A)
)
DIGCF_PRESENT, DIGCF_DEVICEINTERFACE = 0x2, 0x10
GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
FILE_SHARE_READ, FILE_SHARE_WRITE = 0x1, 0x2
OPEN_EXISTING = 3
IOCTL_BATTERY_QUERY_TAG = 0x294040
IOCTL_BATTERY_QUERY_INFORMATION = 0x294044
INVALID_HANDLE = ctypes.c_void_p(-1).value


class _InterfaceData(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", _Guid),
                ("Flags", wintypes.DWORD), ("Reserved", ctypes.c_size_t)]  # fmt: skip


class _QueryInfo(ctypes.Structure):
    _fields_ = [("BatteryTag", wintypes.ULONG), ("InformationLevel", ctypes.c_int),
                ("AtRate", wintypes.LONG)]  # fmt: skip


class _BatteryInformation(ctypes.Structure):
    _fields_ = [
        ("Capabilities", wintypes.ULONG),
        ("Technology", ctypes.c_ubyte),
        ("Reserved", ctypes.c_ubyte * 3),
        ("Chemistry", ctypes.c_ubyte * 4),
        ("DesignedCapacity", wintypes.ULONG),
        ("FullChargedCapacity", wintypes.ULONG),
        ("DefaultAlert1", wintypes.ULONG),
        ("DefaultAlert2", wintypes.ULONG),
        ("CriticalBias", wintypes.ULONG),
        ("CycleCount", wintypes.ULONG),
    ]


def _capacities() -> tuple[int, int, int] | None:
    """(ёмкость новой, ёмкость сейчас, циклы) первой батареи, мВт·ч; None — не прочиталось."""
    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_Guid), wintypes.LPCWSTR,
                                              wintypes.HWND, wintypes.DWORD]  # fmt: skip
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_Guid), wintypes.DWORD,
        ctypes.POINTER(_InterfaceData),
    ]  # fmt: skip
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(_InterfaceData), ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]  # fmt: skip
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                     ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                     ctypes.c_void_p]  # fmt: skip
    kernel32.DeviceIoControl.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]  # fmt: skip
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

    devs = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(GUID_DEVCLASS_BATTERY), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if not devs or devs == INVALID_HANDLE:
        return None
    try:
        data = _InterfaceData(cbSize=ctypes.sizeof(_InterfaceData))
        if not setupapi.SetupDiEnumDeviceInterfaces(
            devs, None, ctypes.byref(GUID_DEVCLASS_BATTERY), 0, ctypes.byref(data)
        ):
            return None
        need = wintypes.DWORD(0)
        setupapi.SetupDiGetDeviceInterfaceDetailW(devs, ctypes.byref(data), None, 0,
                                                  ctypes.byref(need), None)  # fmt: skip
        if not need.value:
            return None
        buf = ctypes.create_string_buffer(need.value)
        # cbSize структуры с путём: 8 на 64-битной Windows (DWORD + WCHAR с выравниванием)
        ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = (
            8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
        )
        if not setupapi.SetupDiGetDeviceInterfaceDetailW(devs, ctypes.byref(data), buf,
                                                         need, None, None):  # fmt: skip
            return None
        path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(devs)

    handle = kernel32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE,
                                  FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0,
                                  None)  # fmt: skip
    if not handle or handle == INVALID_HANDLE:
        return None
    try:
        wait = wintypes.ULONG(0)
        tag = wintypes.ULONG(0)
        got = wintypes.DWORD(0)
        if not kernel32.DeviceIoControl(handle, IOCTL_BATTERY_QUERY_TAG, ctypes.byref(wait),
                                        ctypes.sizeof(wait), ctypes.byref(tag),
                                        ctypes.sizeof(tag), ctypes.byref(got), None):  # fmt: skip
            return None
        query = _QueryInfo(BatteryTag=tag.value, InformationLevel=0, AtRate=0)
        info = _BatteryInformation()
        if not kernel32.DeviceIoControl(handle, IOCTL_BATTERY_QUERY_INFORMATION,
                                        ctypes.byref(query), ctypes.sizeof(query),
                                        ctypes.byref(info), ctypes.sizeof(info),
                                        ctypes.byref(got), None):  # fmt: skip
            return None
        return info.DesignedCapacity, info.FullChargedCapacity, info.CycleCount
    finally:
        kernel32.CloseHandle(handle)


def sane_capacities(design: int, full: int) -> bool:
    """Отсекаем мусор: нули, «неизвестно» (0xFFFFFFFF) и явную ерунду."""
    unknown = 0xFFFFFFFF
    return 1000 < design < 500_000 and 0 < full < 500_000 and unknown not in (design, full)


def read_battery(with_health: bool = True) -> BatteryInfo:
    try:
        b = psutil.sensors_battery()
    except (psutil.Error, OSError, RuntimeError) as e:
        raise Unavailable("батарея не найдена") from e
    if b is None:
        raise Unavailable("батареи нет — это настольный компьютер")
    left = b.secsleft if isinstance(b.secsleft, int) and b.secsleft >= 0 else None
    info = BatteryInfo(percent=b.percent, plugged=b.power_plugged, seconds_left=left)
    if with_health:
        try:
            caps = _capacities()
        except (OSError, AttributeError, ValueError):
            log.debug("Ёмкость батареи не прочиталась", exc_info=True)
            caps = None
        if caps and sane_capacities(caps[0], caps[1]):
            info.design_mwh, info.full_mwh = caps[0], caps[1]
            info.cycles = caps[2] or None
    return info
