"""Гладкие (сглаженные) фигуры для Tk.

Tk рисует многоугольники и линии без сглаживания: скругления и тонкие стрелки
выходят «лесенкой». Здесь фигура описывается расстоянием до края, и каждая точка
картинки получает долю покрытия 0…1 — края выходят ровными, как в векторе.
Картинки маленькие (кнопка — несколько тысяч точек) и кешируются по размеру
и цветам, поэтому ни память, ни процессор не страдают.
"""

from __future__ import annotations

import base64
import math
import struct
import tkinter as tk
import zlib
from collections.abc import Callable, Sequence

Shape = Callable[[float, float], float]  # (x, y) → расстояние до края; < 0 — внутри

_CACHE: dict[tuple, tk.PhotoImage] = {}
_CACHE_MAX = 4000  # картинки крошечные (уголки, точки): столько не наберётся и за год
_OWNER: list = [None]  # Tk, которому принадлежат картинки в кеше


def rounded_rect(x0: float, y0: float, x1: float, y1: float, r: float) -> Shape:
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
    r = max(0.0, min(r, hx, hy))

    def sd(x: float, y: float) -> float:
        qx, qy = abs(x - cx) - (hx - r), abs(y - cy) - (hy - r)
        return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r

    return sd


def ring(shape: Shape, width: float) -> Shape:
    """Контур толщиной width по внутренней стороне фигуры."""
    return lambda x, y: abs(shape(x, y) + width / 2) - width / 2


def circle(cx: float, cy: float, r: float) -> Shape:
    return lambda x, y: math.hypot(x - cx, y - cy) - r


def ellipse_ring(cx: float, cy: float, rx: float, ry: float, width: float) -> Shape:
    def sd(x: float, y: float) -> float:
        dx, dy = (x - cx) / rx, (y - cy) / ry
        f = math.hypot(dx, dy)
        if f == 0:
            return min(rx, ry)
        g = math.hypot(dx / rx, dy / ry) / f  # длина градиента — переводит в точки экрана
        return abs((f - 1) / g) - width / 2

    return sd


def polyline(points: Sequence[tuple[float, float]], width: float) -> Shape:
    """Линия с круглыми концами через точки."""
    segs = list(zip(points, points[1:], strict=False))

    def sd(x: float, y: float) -> float:
        best = math.inf
        for (ax, ay), (bx, by) in segs:
            vx, vy = bx - ax, by - ay
            t = ((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy or 1)
            t = min(1.0, max(0.0, t))
            best = min(best, math.hypot(x - ax - t * vx, y - ay - t * vy))
        return best - width / 2

    return sd


def clip(shape: Shape, mask: Shape) -> Shape:
    return lambda x, y: max(shape(x, y), mask(x, y))


def _rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def image(
    master: tk.Misc,
    w: int,
    h: int,
    bg: str | None,
    layers: Sequence[tuple[Shape, str]],
    key: tuple,
) -> tk.PhotoImage:
    """Картинка w×h: фон bg (None — прозрачный), поверх — слои (фигура, цвет) по порядку.
    Прозрачная картинка ложится на любой фон (Tk 8.6 смешивает полупрозрачные точки сам),
    поэтому сглаженные края верны и над графиком, и над карточкой.
    key — всё, от чего зависит вид (размер, цвета, состояние): по нему берётся из кеша."""
    owner = master.tk
    if _OWNER[0] is not owner:  # старое окно закрыто — его картинки уже недействительны
        _CACHE.clear()
        _OWNER[0] = owner
    full = (w, h, bg, *key)
    img = _CACHE.get(full)
    if img is not None:
        return img
    br, bgc, bb = _rgb(bg) if bg else (0, 0, 0)
    base_a = 1.0 if bg else 0.0
    cols = [(shape, _rgb(color)) for shape, color in layers]
    raw = bytearray()
    for py in range(h):
        y = py + 0.5
        raw.append(0)  # PNG: строка без фильтра
        for px in range(w):
            x = px + 0.5
            r, g, b, al = br, bgc, bb, base_a
            for shape, (cr, cg, cb) in cols:
                a = 0.5 - shape(x, y)
                if a <= 0:
                    continue
                if a >= 1:
                    r, g, b, al = cr, cg, cb, 1.0
                    continue
                out = a + al * (1 - a)  # «поверх»: слой с долей a над тем, что уже есть
                k = al * (1 - a) / out
                r, g, b, al = cr + (r - cr) * k, cg + (g - cg) * k, cb + (b - cb) * k, out
            raw += bytes((round(r), round(g), round(b), round(al * 255)))
    img = tk.PhotoImage(master=master, data=_png(w, h, bytes(raw)), format="png")
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[full] = img
    return img


def _png(w: int, h: int, raw: bytes) -> str:
    """Готовые строки RGBA → PNG в base64 (так Tk принимает картинку с прозрачностью)."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        )

    head = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw, 1))
    return base64.b64encode(data + chunk(b"IEND", b"")).decode("ascii")


def globe(cx: float, cy: float, r: float, width: float) -> list[Shape]:
    """Значок «язык»: круг, экватор и меридиан."""
    return [
        ring(circle(cx, cy, r), width),
        polyline([(cx - r + width, cy), (cx + r - width, cy)], width),
        ellipse_ring(cx, cy, r * 0.45, r - width / 2, width),
    ]


def chevron(cx: float, cy: float, a: float, width: float, up: bool = False) -> Shape:
    k = -1 if up else 1
    return polyline(
        [(cx - a, cy - k * a / 2), (cx, cy + k * a / 2), (cx + a, cy - k * a / 2)], width
    )


def check(cx: float, cy: float, a: float, width: float) -> Shape:
    return polyline([(cx - a, cy), (cx - a * 0.3, cy + a * 0.7), (cx + a, cy - a * 0.7)], width)
