"""Цвета, шрифты и всё, что связано с Windows: тема, чёткость на HiDPI, тёмный заголовок."""

from __future__ import annotations

import ctypes
import logging
import winreg
from dataclasses import dataclass

log = logging.getLogger(__name__)

APP_ID = "pcdoctor.app"


@dataclass(frozen=True)
class Palette:
    dark: bool
    bg: str
    surface: str
    surface_hover: str
    border: str
    text: str
    muted: str
    faint: str
    accent: str
    accent_text: str
    ok: str
    warn: str
    crit: str
    ok_soft: str
    warn_soft: str
    crit_soft: str
    series: tuple[str, ...]
    series_soft: tuple[str, ...]
    grid: str

    def level(self, level: str) -> str:
        return {"ok": self.ok, "yellow": self.warn, "red": self.crit}.get(level, self.faint)

    def level_soft(self, level: str) -> str:
        return {"ok": self.ok_soft, "yellow": self.warn_soft, "red": self.crit_soft}.get(
            level, self.surface
        )


LIGHT = Palette(
    dark=False,
    bg="#f5f5f3",
    surface="#ffffff",
    surface_hover="#f0f0ed",
    border="#e6e6e2",
    text="#1d1d1f",
    muted="#6b6b70",
    faint="#a8a8ad",
    accent="#257de0",
    accent_text="#ffffff",
    ok="#0aac23",
    warn="#e09b00",
    crit="#dc3c3d",
    ok_soft="#e8f6ea",
    warn_soft="#fdf3dc",
    crit_soft="#fbe9e9",
    series=("#257de0", "#f47230", "#00b894", "#f2a600"),
    series_soft=("#e3eefb", "#fdeae0", "#dcf5ef", "#fcf0d6"),
    grid="#eeeeeb",
)

DARK = Palette(
    dark=True,
    bg="#141416",
    surface="#1d1d20",
    surface_hover="#26262a",
    border="#2c2c31",
    text="#f2f2f3",
    muted="#a0a0a7",
    faint="#66666d",
    accent="#4c9bf0",
    accent_text="#0b1320",
    ok="#2fc94a",
    warn="#fbb315",
    crit="#f05a5b",
    ok_soft="#16301b",
    warn_soft="#3a2f12",
    crit_soft="#3d1b1c",
    series=("#4c9bf0", "#f68a52", "#2cd3ad", "#f7bb2c"),
    series_soft=("#1d2b3c", "#3a271e", "#17332d", "#3a3119"),
    grid="#26262a",
)


def windows_prefers_dark() -> bool:
    try:
        key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def current_palette(mode: str = "system") -> Palette:
    """mode: 'light', 'dark' или 'system' — как в Windows."""
    if mode == "dark":
        return DARK
    if mode == "light":
        return LIGHT
    return DARK if windows_prefers_dark() else LIGHT


def make_dpi_aware() -> None:
    """Без этого Windows растягивает окно на экранах с масштабом 125–200 % и всё мылится."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (OSError, AttributeError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (OSError, AttributeError):
            pass


def set_app_id() -> None:
    """Своя кнопка на панели задач со своим значком, а не значок Python."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (OSError, AttributeError):
        pass


def style_title_bar(hwnd: int, dark: bool) -> None:
    """Тёмный заголовок окна в тёмной теме Windows 10/11 (на старых — просто не сработает)."""
    value = ctypes.c_int(1 if dark else 0)
    for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (новый и старый номер)
        try:
            if (
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
                )
                == 0
            ):
                return
        except (OSError, AttributeError):
            return


def pick_font(families: set[str], *names: str) -> str:
    return next((n for n in names if n in families), "Segoe UI")


@dataclass(frozen=True)
class Fonts:
    display: str
    text: str
    semibold: str
    zoom: float = 1.0  # «Крупный текст»: все размеры шрифта умножаются

    def _z(self, size: int) -> int:
        return round(size * self.zoom)

    def big(self, size: int = 30) -> tuple:
        return (self.display, self._z(size), "bold")

    def title(self, size: int = 20) -> tuple:
        return (self.display, self._z(size), "bold")

    def heading(self, size: int = 12) -> tuple:
        return (self.semibold, self._z(size))

    def body(self, size: int = 10) -> tuple:
        return (self.text, self._z(size))

    def small(self, size: int = 9) -> tuple:
        return (self.text, self._z(size))


BIG_TEXT_ZOOM = 1.2


# Для иероглифов и деванагари у Segoe UI нет букв — берём шрифт Windows для этого языка.
SCRIPT_FONTS = {
    "zh": ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei"),
    "ja": ("Yu Gothic UI", "Meiryo UI", "Meiryo", "MS UI Gothic"),
    "ko": ("Malgun Gothic", "Gulim"),
    "hi": ("Nirmala UI", "Mangal"),
}


def make_fonts(families: set[str], zoom: float = 1.0, lang: str = "") -> Fonts:
    own = [n for n in SCRIPT_FONTS.get(lang, ()) if n in families]
    if own:
        return Fonts(own[0], own[0], own[0], zoom)
    display = pick_font(families, "Segoe UI Variable Display", "Segoe UI")
    text = pick_font(families, "Segoe UI Variable Text", "Segoe UI")
    semibold = pick_font(families, "Segoe UI Variable Display Semibold", "Segoe UI Semibold", text)
    return Fonts(display, text, semibold, zoom)
