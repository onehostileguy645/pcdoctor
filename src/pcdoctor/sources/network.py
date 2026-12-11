"""Есть ли интернет — со слов самой Windows (Network List Manager).

Windows и так постоянно проверяет связь (значок сети возле часов). pcdoctor только спрашивает
у неё результат через COM INetworkListManager::GetConnectivity: сам ничего не отправляет и
никуда не подключается. Без прав администратора.
"""

from __future__ import annotations

import ctypes
import threading

from pcdoctor.shortcut import _check, _guid, _method, _release
from pcdoctor.sources.base import Unavailable

CLSID_NETWORK_LIST_MANAGER = _guid("DCB00C01-570F-4A9B-8D69-199FDBA5723B")
IID_INETWORK_LIST_MANAGER = _guid("DCB00000-570F-4A9B-8D69-199FDBA5723B")
CLSCTX_ALL = 0x17
GET_CONNECTIVITY = 13  # IUnknown (3) + IDispatch (4) + 6 методов до GetConnectivity

# NLM_CONNECTIVITY
IPV4_NOTRAFFIC, IPV6_NOTRAFFIC = 0x1, 0x2
IPV4_SUBNET, IPV4_LOCAL, IPV4_INTERNET = 0x10, 0x20, 0x40
IPV6_SUBNET, IPV6_LOCAL, IPV6_INTERNET = 0x100, 0x200, 0x400

ONLINE = "online"  # интернет есть
LOCAL = "local"  # Wi-Fi или кабель подключены, а интернета нет (роутер, провайдер)
OFFLINE = "offline"  # не подключено ничего

_local = threading.local()


def classify(flags: int) -> str:
    if flags & (IPV4_INTERNET | IPV6_INTERNET):
        return ONLINE
    if flags & (IPV4_SUBNET | IPV4_LOCAL | IPV6_SUBNET | IPV6_LOCAL | IPV4_NOTRAFFIC |
                IPV6_NOTRAFFIC):  # fmt: skip
        return LOCAL
    return OFFLINE


def _manager() -> ctypes.c_void_p:
    """Один объект на поток: COM-объект нельзя передавать между потоками."""
    nlm = getattr(_local, "nlm", None)
    if nlm:
        return nlm
    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED; уже инициализировано — не страшно
    nlm = ctypes.c_void_p()
    _check(
        ole32.CoCreateInstance(
            ctypes.byref(CLSID_NETWORK_LIST_MANAGER),
            None,
            CLSCTX_ALL,
            ctypes.byref(IID_INETWORK_LIST_MANAGER),
            ctypes.byref(nlm),
        ),
        "CoCreateInstance(NetworkListManager)",
    )
    _local.nlm = nlm
    return nlm


def read_connectivity() -> str:
    """ONLINE, LOCAL или OFFLINE. Не удалось спросить Windows — Unavailable."""
    try:
        nlm = _manager()
        flags = ctypes.c_int()
        _check(
            _method(nlm, GET_CONNECTIVITY, ctypes.POINTER(ctypes.c_int))(nlm, ctypes.byref(flags)),
            "GetConnectivity",
        )
    except (OSError, AttributeError, ValueError) as e:
        close()
        raise Unavailable(f"Состояние сети: {e}") from e
    return classify(flags.value)


def close() -> None:
    nlm = getattr(_local, "nlm", None)
    _local.nlm = None
    _release(nlm)
