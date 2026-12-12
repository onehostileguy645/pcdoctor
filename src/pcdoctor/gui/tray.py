"""Значок pcdoctor в области уведомлений (возле часов) — через Shell_NotifyIcon, без библиотек.

Свой поток с невидимым окном Windows и своим циклом сообщений: Tk в нём не участвует.
Всё, что нужно окну приложения (открыть, выйти), передаётся через колбэки, а те сами
перекладывают работу в поток Tk.
"""

from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger(__name__)

WINDOW_CLASS = "pcdoctorTrayWindow"
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CONTEXTMENU = 0x007B
WM_APP = 0x8000
WM_TRAY = WM_APP + 1  # события значка
WM_SHOW = WM_APP + 2  # «покажи окно» — от второго запуска pcdoctor
WM_UPDATE = WM_APP + 3  # сменить значок или подсказку
WM_BALLOON = WM_APP + 4
NIN_BALLOONTIMEOUT, NIN_BALLOONUSERCLICK = 0x0404, 0x0405  # WM_USER + 4 / + 5

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
NIIF_INFO, NIIF_WARNING = 0x1, 0x2
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x10
SM_CXSMICON, SM_CYSMICON = 49, 50
MF_STRING, MF_SEPARATOR, MF_DEFAULT = 0x0, 0x800, 0x1000
TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_NONOTIFY = 0x2, 0x100, 0x80
CMD_OPEN, CMD_QUIT = 1, 2

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                             wintypes.LPARAM)  # fmt: skip


class _WndClass(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class _Guid(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD),
                ("d", ctypes.c_ubyte * 8)]  # fmt: skip


class _NotifyIconData(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", ctypes.c_wchar * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", ctypes.c_wchar * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", ctypes.c_wchar * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", _Guid),
        ("hBalloonIcon", wintypes.HICON),
    ]


class _Msg(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("message", wintypes.UINT), ("wParam", wintypes.WPARAM),
                ("lParam", wintypes.LPARAM), ("time", wintypes.DWORD), ("pt", wintypes.POINT),
                ("lPrivate", wintypes.DWORD)]  # fmt: skip


def _api():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.DefWindowProcW.restype = LRESULT
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                      wintypes.LPARAM]  # fmt: skip
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                       wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                       wintypes.HINSTANCE, wintypes.LPVOID]  # fmt: skip
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                  ctypes.c_int, ctypes.c_int, wintypes.UINT]  # fmt: skip
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WndClass)]
    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                    wintypes.LPARAM]  # fmt: skip
    user32.FindWindowW.restype = wintypes.HWND
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t,
                                   wintypes.LPCWSTR]  # fmt: skip
    user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, wintypes.HWND, wintypes.LPVOID]  # fmt: skip
    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.DestroyIcon.argtypes = [wintypes.HICON]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.GetMessageW.argtypes = [ctypes.POINTER(_Msg), wintypes.HWND, wintypes.UINT,
                                   wintypes.UINT]  # fmt: skip
    user32.TranslateMessage.argtypes = [ctypes.POINTER(_Msg)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(_Msg)]
    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(_NotifyIconData)]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    return user32, shell32, kernel32


def ask_running_instance_to_show() -> bool:
    """Второй запуск pcdoctor: попросить уже работающий показать окно."""
    try:
        user32, _, _ = _api()
        hwnd = user32.FindWindowW(WINDOW_CLASS, None)
        if hwnd:
            user32.PostMessageW(hwnd, WM_SHOW, 0, 0)
            return True
    except (OSError, AttributeError):
        pass
    return False


class Tray(threading.Thread):
    """Значок возле часов. on_open / on_quit вызываются из потока значка."""

    def __init__(self, icons: dict[str, Path], tooltip: str, menu: dict[str, str],
                 on_open, on_quit) -> None:  # fmt: skip
        super().__init__(name="tray", daemon=True)
        self.icons, self.menu = icons, menu
        self.on_open, self.on_quit = on_open, on_quit
        self._level, self._tip = "ok", tooltip
        self._balloon: tuple[str, str, bool] | None = None
        self._lock = threading.Lock()
        self.ready = threading.Event()
        self.ok = False
        self.hwnd = None
        self._handles: dict[str, int] = {}
        self._added = False

    # ----- из других потоков -----

    def set_status(self, level: str, tooltip: str) -> None:
        with self._lock:
            changed = (level, tooltip[:127]) != (self._level, self._tip)
            self._level, self._tip = level, tooltip[:127]
        if changed and self.hwnd:
            self._user32.PostMessageW(self.hwnd, WM_UPDATE, 0, 0)

    def notify(self, title: str, text: str, warning: bool = False, on_click=None) -> None:
        """Уведомление Windows (справа внизу). on_click — что сделать, если по нему нажмут
        (вызывается из потока значка)."""
        with self._lock:
            self._balloon = (title[:63], text[:255], warning)
            self._balloon_click = on_click
        if self.hwnd:
            self._user32.PostMessageW(self.hwnd, WM_BALLOON, 0, 0)

    def stop(self) -> None:
        if self.hwnd:
            self._user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        self.join(timeout=3)

    # ----- поток значка -----

    def run(self) -> None:
        try:
            self._run()
        except Exception:
            log.exception("Значок возле часов не работает")
        finally:
            self.ready.set()

    def _run(self) -> None:
        user32, shell32, kernel32 = _api()
        self._user32, self._shell32 = user32, shell32
        self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
        self._proc = WNDPROC(self._wndproc)  # держим ссылку, иначе сборщик мусора её удалит
        hinst = kernel32.GetModuleHandleW(None)
        wc = _WndClass(cbSize=ctypes.sizeof(_WndClass), lpfnWndProc=self._proc,
                       hInstance=hinst, lpszClassName=WINDOW_CLASS)  # fmt: skip
        # Класс со старым обработчиком (от прошлого значка в этом процессе) снимаем:
        # иначе Windows вызовет уже удалённую функцию.
        user32.UnregisterClassW(WINDOW_CLASS, hinst)
        if not user32.RegisterClassExW(ctypes.byref(wc)):
            raise OSError(ctypes.get_last_error(), "RegisterClassExW")
        self._hinst = hinst
        # Обычное скрытое окно, а не message-only: только такие получают «TaskbarCreated»
        # после перезапуска Проводника — тогда значок нужно добавить заново.
        self.hwnd = user32.CreateWindowExW(0, WINDOW_CLASS, "pcdoctor tray", 0, 0, 0, 0, 0,
                                           None, None, hinst, None)  # fmt: skip
        if not self.hwnd:
            raise OSError(ctypes.get_last_error(), "CreateWindowExW")
        cx, cy = user32.GetSystemMetrics(SM_CXSMICON), user32.GetSystemMetrics(SM_CYSMICON)
        for level, path in self.icons.items():
            handle = user32.LoadImageW(None, str(path), IMAGE_ICON, cx, cy, LR_LOADFROMFILE)
            if handle:
                self._handles[level] = handle
        self.ok = self._apply(NIM_ADD)
        self._added = self.ok
        self.ready.set()
        msg = _Msg()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnregisterClassW(WINDOW_CLASS, hinst)

    def _data(self, flags: int) -> _NotifyIconData:
        with self._lock:
            level, tip, balloon = self._level, self._tip, self._balloon
        d = _NotifyIconData()
        d.cbSize = ctypes.sizeof(_NotifyIconData)
        d.hWnd = self.hwnd
        d.uID = 1
        d.uFlags = flags
        d.uCallbackMessage = WM_TRAY
        d.hIcon = self._handles.get(level) or self._handles.get("ok") or 0
        d.szTip = tip
        if flags & NIF_INFO and balloon:
            d.szInfoTitle, d.szInfo = balloon[0], balloon[1]
            d.dwInfoFlags = NIIF_WARNING if balloon[2] else NIIF_INFO
        return d

    def _apply(self, action: int, flags: int = NIF_MESSAGE | NIF_ICON | NIF_TIP) -> bool:
        d = self._data(flags)
        return bool(self._shell32.Shell_NotifyIconW(action, ctypes.byref(d)))

    def _show_menu(self) -> None:
        user32 = self._user32
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING | MF_DEFAULT, CMD_OPEN, self.menu["open"])
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, CMD_QUIT, self.menu["quit"])
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self.hwnd)  # иначе меню не закроется щелчком мимо
        cmd = user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
                                    pt.x, pt.y, 0, self.hwnd, None)  # fmt: skip
        user32.DestroyMenu(menu)
        if cmd == CMD_OPEN:
            self.on_open()
        elif cmd == CMD_QUIT:
            self.on_quit()

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                event = lparam & 0xFFFF
                if event == NIN_BALLOONUSERCLICK:
                    with self._lock:
                        action, self._balloon_click = getattr(self, "_balloon_click", None), None
                    (action or self.on_open)()
                elif event == NIN_BALLOONTIMEOUT:
                    with self._lock:
                        self._balloon_click = None
                elif event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self.on_open()
                elif event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    self._show_menu()
                return 0
            if msg == WM_SHOW:
                self.on_open()
                return 0
            if msg == WM_UPDATE:
                self._apply(NIM_MODIFY)
                return 0
            if msg == WM_BALLOON:
                self._apply(NIM_MODIFY, NIF_INFO)
                return 0
            if msg == self._taskbar_created:
                self._added = self._apply(NIM_ADD)
                return 0
            if msg == WM_CLOSE:
                self._user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                if self._added:
                    self._apply(NIM_DELETE)
                for handle in self._handles.values():
                    self._user32.DestroyIcon(handle)
                self._user32.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("Значок возле часов: ошибка в обработчике")
        return self._user32.DefWindowProcW(hwnd, msg, wparam, lparam)
