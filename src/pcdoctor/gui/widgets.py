"""Элементы окна, нарисованные на Canvas: карточки, мини-графики, графики, кнопки.

Всё рисуется заново при изменении размера или данных — это дешевле, чем кажется:
в карточке десяток примитивов.
"""

from __future__ import annotations

import math
import time
import tkinter as tk
from collections.abc import Callable, Sequence
from datetime import datetime

from pcdoctor.gui.texts import num
from pcdoctor.gui.theme import Fonts, Palette

RADIUS = 12


_SEQ = [0]


def _new_tag(prefix: str) -> str:
    _SEQ[0] += 1
    return f"{prefix}{_SEQ[0]}"


def _under(c: tk.Canvas, under: str | None) -> str:
    """Цвет под фигурой: для карточки (Box) — её заливка, иначе фон холста."""
    if under:
        return under
    fill = getattr(c, "fill", None)
    return fill if isinstance(fill, str) and fill.startswith("#") else str(c["bg"])


def round_rect(c: tk.Canvas, x0, y0, x1, y1, r, fill="", outline="", width=1, tags=None,
               under: str | None = None, **_kw) -> str:  # fmt: skip
    """Прямоугольник со сглаженными скруглениями.

    Прямые части — обычные прямоугольники (быстро), а четыре уголка — крошечные
    сглаженные картинки из кеша (gui/aa.py): края ровные, как в векторе, а перерисовка
    раз в секунду почти ничего не стоит. Возвращает тег всех частей фигуры.
    under — цвет под фигурой (если фигура лежит на другой фигуре)."""
    from pcdoctor.gui import aa

    tag = _new_tag("rr")
    tag_all = (tag,) + (tuple(tags) if isinstance(tags, (list, tuple)) else (tags,) if tags else ())
    x0, y0, x1, y1 = round(x0), round(y0), round(x1), round(y1)
    if x1 - x0 < 1 or y1 - y0 < 1 or not (fill or outline):
        return tag
    rad = int(round(max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))))
    if rad < 2:
        c.create_rectangle(x0, y0, x1, y1, fill=fill, outline="", tags=tag_all)
        return tag
    bg = _under(c, under)
    body = fill or bg
    lw = max(1, round(width)) if outline else 0
    c.create_rectangle(x0 + rad, y0, x1 - rad, y1, fill=body, outline="", tags=tag_all)
    c.create_rectangle(x0, y0 + rad, x1, y1 - rad, fill=body, outline="", tags=tag_all)
    if lw:
        for bx0, by0, bx1, by1 in ((x0 + rad, y0, x1 - rad, y0 + lw),
                                   (x0 + rad, y1 - lw, x1 - rad, y1),
                                   (x0, y0 + rad, x0 + lw, y1 - rad),
                                   (x1 - lw, y0 + rad, x1, y1 - rad)):  # fmt: skip
            c.create_rectangle(bx0, by0, bx1, by1, fill=outline, outline="", tags=tag_all)
    for qx, qy, cx, cy in ((x0, y0, rad, rad), (x1 - rad, y0, 0, rad),
                           (x0, y1 - rad, rad, 0), (x1 - rad, y1 - rad, 0, 0)):  # fmt: skip
        circ = aa.circle(cx, cy, rad)
        layers = [(circ, body)]
        if lw:
            layers.append((aa.ring(circ, lw), outline))
        img = aa.image(c, rad, rad, None, layers, ("corner", rad, cx, cy, body, outline, lw))
        c.create_image(qx, qy, image=img, anchor="nw", tags=tag_all)
    return tag


def dot(c: tk.Canvas, cx, cy, r, fill, outline="", width=1, tags=None,
        under: str | None = None) -> str:  # fmt: skip
    """Сглаженный круг (точка-статус, значок «i», маркер на графике)."""
    from pcdoctor.gui import aa

    tag = _new_tag("dot")
    tag_all = (tag,) + (tuple(tags) if isinstance(tags, (list, tuple)) else (tags,) if tags else ())
    lw = max(1.0, float(width)) if outline else 0.0
    outer = r + (lw / 2 if outline else 0)
    ox, oy = math.floor(cx - outer - 1), math.floor(cy - outer - 1)
    fx, fy = round((cx - ox) * 4) / 4, round((cy - oy) * 4) / 4  # дробная часть — до ¼ точки
    size = math.ceil(2 * outer + 3)
    layers = []
    if outline:
        layers.append((aa.circle(fx, fy, outer), outline))
        layers.append((aa.circle(fx, fy, r - lw / 2), fill))
    else:
        layers.append((aa.circle(fx, fy, r), fill))
    img = aa.image(c, size, size, None, layers, ("dot", round(r * 4), fx, fy, fill, outline, lw))
    c.create_image(ox, oy, image=img, anchor="nw", tags=tag_all)
    return tag


def card_height(scale: float, fonts: Fonts) -> int:
    """Высота карточки: с крупным текстом строки выше, а их столько же — растём сильнее."""
    return round(232 * scale * (1 + (fonts.zoom - 1) * 1.6))


class Box(tk.Canvas):
    """Скруглённая плашка. Содержимое рисует draw(w, h); высота подстраивается сама,
    если fixed_height не задана."""

    def __init__(self, master, pal: Palette, fonts: Fonts, scale: float, fixed_height=None):
        super().__init__(
            master,
            bg=pal.bg,
            highlightthickness=0,
            bd=0,
            height=fixed_height or 10,
        )
        self.pal, self.fonts, self.s = pal, fonts, scale
        self.fixed_height = fixed_height
        self.fill = pal.surface
        self._last_width = 0
        self.bind("<Configure>", self._on_resize)

    def px(self, v: float) -> int:
        return round(v * self.s)

    def _on_resize(self, e) -> None:
        if e.width != self._last_width:
            self._last_width = e.width
            self.redraw()

    def redraw(self) -> None:
        w = self.winfo_width()
        if w <= 1:
            return
        self.delete("all")
        bottom = self.draw(w)
        h = self.fixed_height or max(self.px(40), int(bottom + self.px(18)))
        if self.fixed_height is None and h != int(self["height"]):
            self.configure(height=h)
        bg = round_rect(self, 0, 0, w, h, self.px(RADIUS), fill=self.fill, under=str(self["bg"]))
        self.tag_lower(bg)

    def draw(self, w: int) -> float:
        return 0.0

    def text(self, x, y, s, font, fill=None, anchor="nw", width=None, **kw) -> float:
        """Нарисовать текст и вернуть его нижнюю границу."""
        item = self.create_text(
            x, y, text=s, font=font, fill=fill or self.pal.text, anchor=anchor, width=width, **kw
        )
        box = self.bbox(item)
        return box[3] if box else y


def level_badge(c: Box, x_right: float, y: float, level: str, word: str) -> None:
    """Точка цвета + слово: цвет никогда не единственный признак."""
    font = c.fonts.small(9)
    t = c.create_text(x_right, y, text=word, font=font, fill=c.pal.muted, anchor="ne")
    box = c.bbox(t)
    r = c.px(4)
    cy = (box[1] + box[3]) / 2 if box else y + r
    cx = (box[0] if box else x_right) - c.px(8)
    dot(c, cx, cy, r, c.pal.level(level))


def card_title(c: Box, pad: float, w: float, title: str, hint: str, info: str = "") -> float:
    """Название карточки, значок ⓘ с подробным объяснением и простое пояснение под ним."""
    p, f, px = c.pal, c.fonts, c.px
    item = c.create_text(pad, pad, text=title, font=f.heading(11), fill=p.text, anchor="nw")
    box = c.bbox(item)
    y = box[3]
    if info:
        info_icon(c, box[2] + px(8), (box[1] + box[3]) / 2, info)
    if hint:
        y = c.text(pad, y, hint, f.small(8), fill=p.muted, width=w - 2 * pad - px(90))
    return y


# ---------- подсказки «ⓘ» ----------


class Tooltip:
    """Всплывающее объяснение термина. Одно на всё приложение.

    Карточки перерисовываются каждую секунду, и значок «i» под мышью создаётся заново —
    Windows снова сообщает «мышь над значком». Поэтому та же подсказка у того же значка не
    пересоздаётся, а прячется она, только когда мышь ушла и со значка, и с самой подсказки
    (с небольшой задержкой, чтобы успеть до неё дотянуться). Щелчок по значку закрепляет
    подсказку на 20 секунд или до щелчка в другом месте.
    """

    current: Tooltip | None = None
    PAD = 10  # запас вокруг значка и подсказки, пикселей
    GRACE = 3  # сколько проверок подряд мышь должна быть «снаружи», прежде чем спрятать

    def __init__(self, widget: tk.Misc, text: str, pal: Palette, fonts: Fonts, scale: float,
                 anchor: tuple[int, int, int, int], pinned: bool = False) -> None:  # fmt: skip
        Tooltip.hide()
        Tooltip.current = self
        self.text, self.anchor, self.pinned = text, anchor, pinned
        self.misses = 0
        self.deadline = time.monotonic() + 20
        self.win = tk.Toplevel(widget)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        frame = tk.Frame(self.win, bg=pal.border, padx=1, pady=1)
        frame.pack()
        label = tk.Label(
            frame, text=text, justify="left", wraplength=round(340 * scale), font=fonts.body(10),
            bg=pal.surface, fg=pal.text, padx=round(14 * scale), pady=round(10 * scale),
        )  # fmt: skip
        label.pack()
        for w in (self.win, frame, label):
            w.bind("<Button-1>", lambda e: Tooltip.hide())
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        left, top, right, bottom = _screen_of(widget)
        gap = round(8 * scale)
        # Справа от значка (не закрывает цифры карточки); не влезает — слева; совсем — снизу.
        if anchor[2] + gap + w <= right - 4:
            x, y = anchor[2] + gap, anchor[1] - round(6 * scale)
        elif anchor[0] - gap - w >= left + 4:
            x, y = anchor[0] - gap - w, anchor[1] - round(6 * scale)
        else:
            x = max(left, min(anchor[0] - round(12 * scale), right - w - 8))
            y = anchor[3] + 6 if anchor[3] + 6 + h < bottom - 8 else anchor[1] - h - 6
        y = max(top, min(y, bottom - h - 4))
        self.win.geometry(f"+{x}+{y}")
        self.rect = (x, y, x + w, y + h)
        self._poll(widget)

    def same(self, text: str, anchor: tuple[int, int, int, int]) -> bool:
        near = all(abs(a - b) <= 2 for a, b in zip(self.anchor, anchor, strict=True))
        return self.text == text and near

    def _inside(self, x: int, y: int) -> bool:
        pad = self.PAD
        for x0, y0, x1, y1 in (self.anchor, self.rect):
            if x0 - pad <= x <= x1 + pad and y0 - pad <= y <= y1 + pad:
                return True
        # полоска между значком и подсказкой — чтобы мышь могла «переехать» на подсказку
        ax0, ay0, ax1, ay1 = self.anchor
        rx0, ry0, rx1, ry1 = self.rect
        return min(ax0, rx0) <= x <= max(ax1, rx1) and min(ay1, ry0) <= y <= max(ay0, ry1)

    def _poll(self, widget: tk.Misc) -> None:
        if Tooltip.current is not self:
            return
        try:
            x, y = widget.winfo_pointerxy()
            alive = widget.winfo_exists() and widget.winfo_viewable()
        except tk.TclError:
            Tooltip.hide()
            return
        if not alive or time.monotonic() > self.deadline:
            Tooltip.hide()
            return
        if self.pinned or self._inside(x, y):
            self.misses = 0
        else:
            self.misses += 1
            if self.misses >= self.GRACE:
                Tooltip.hide()
                return
        self.win.after(150, self._poll, widget)

    @staticmethod
    def hide() -> None:
        tip = Tooltip.current
        Tooltip.current = None
        if tip is not None:
            try:
                tip.win.destroy()
            except tk.TclError:
                pass


def _screen_of(widget: tk.Misc) -> tuple[int, int, int, int]:
    """Границы экрана (рабочей области), где стоит окно: подсказка не уедет за край."""
    try:
        import ctypes
        from ctypes import wintypes

        class _Mi(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]  # fmt: skip

        user32 = ctypes.windll.user32
        user32.MonitorFromPoint.restype = wintypes.HANDLE
        pt = wintypes.POINT(widget.winfo_rootx(), widget.winfo_rooty())
        mon = user32.MonitorFromPoint(pt, 2)  # MONITOR_DEFAULTTONEAREST
        info = _Mi(cbSize=ctypes.sizeof(_Mi))
        if mon and user32.GetMonitorInfoW(mon, ctypes.byref(info)):
            r = info.rcWork
            return r.left, r.top, r.right, r.bottom
    except (OSError, AttributeError, ValueError):
        pass
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()


def show_tooltip(widget: tk.Misc, text: str, pal: Palette, fonts: Fonts, scale: float,
                 local_box: tuple[float, float, float, float],
                 pinned: bool = False) -> None:  # fmt: skip
    """local_box — прямоугольник значка внутри widget. Та же подсказка не пересоздаётся."""
    ox, oy = widget.winfo_rootx(), widget.winfo_rooty()
    x0, y0, x1, y1 = local_box
    anchor = (int(ox + x0), int(oy + y0), int(ox + x1), int(oy + y1))
    tip = Tooltip.current
    if tip is not None and tip.same(text, anchor):
        if pinned:
            tip.pinned = True
            tip.deadline = time.monotonic() + 20
        return
    Tooltip(widget, text, pal, fonts, scale, anchor, pinned)


def info_icon(c: Box, x: float, cy: float, text: str, tag: str = "info") -> None:
    """Кружок «i» на холсте c: наведите мышь или нажмите — появится объяснение.
    Тег постоянный: при перерисовке привязки заменяются, а не копятся."""
    p, px = c.pal, c.px
    r = px(8)
    dot(c, x + r, cy, r, p.surface_hover, outline=p.faint, tags=tag)
    c.create_text(x + r, cy, text="i", font=(c.fonts.semibold, 8), fill=p.muted, tags=tag)
    box = (x, cy - r, x + 2 * r, cy + r)

    def show(_e=None, pinned: bool = False) -> None:
        show_tooltip(c, text, p, c.fonts, c.s, box, pinned)

    c.tag_bind(tag, "<Enter>", lambda e: (show(), c.configure(cursor="question_arrow")))
    c.tag_bind(tag, "<Leave>", lambda e: c.configure(cursor=""))
    c.tag_bind(tag, "<Button-1>", lambda e: (show(pinned=True), "break")[1])


class InfoButton(tk.Canvas):
    """Отдельный значок «i» для заголовков разделов (рядом с обычной надписью)."""

    def __init__(self, master, pal: Palette, fonts: Fonts, scale: float, text: str, bg=None):
        size = round(18 * scale)
        super().__init__(master, width=size, height=size, highlightthickness=0, bd=0,
                         bg=bg or pal.bg, cursor="question_arrow")  # fmt: skip
        self.pal, self.fonts, self.s, self.text = pal, fonts, scale, text
        dot(self, size / 2, size / 2, size / 2 - 1, pal.surface_hover, outline=pal.faint)
        self.create_text(size / 2, size / 2, text="i", font=(fonts.semibold, 8), fill=pal.muted)
        box = (0, 0, size, size)
        self.bind("<Enter>", lambda e: show_tooltip(self, text, pal, fonts, scale, box))
        self.bind(
            "<Button-1>",
            lambda e: (show_tooltip(self, text, pal, fonts, scale, box, True), "break")[1],
        )


def attach_tooltip(widget: tk.Misc, text: str, pal: Palette, fonts: Fonts, scale: float) -> None:
    """Подсказка при наведении на целый виджет (например, кнопку)."""

    def show(_e) -> None:
        widget.after(
            450,
            lambda: (
                Tooltip.current is None
                and _pointer_inside(widget)
                and show_tooltip(
                    widget,
                    text,
                    pal,
                    fonts,
                    scale,
                    (0, 0, widget.winfo_width(), widget.winfo_height()),
                )
            ),  # fmt: skip
        )

    widget.bind("<Enter>", show, add="+")


def _pointer_inside(widget: tk.Misc) -> bool:
    try:
        x, y = widget.winfo_pointerxy()
        x0, y0 = widget.winfo_rootx(), widget.winfo_rooty()
        return x0 <= x <= x0 + widget.winfo_width() and y0 <= y <= y0 + widget.winfo_height()
    except tk.TclError:
        return False


def sparkline(c: Box, x0, y0, x1, y1, values: Sequence[float], color: str, soft: str, top=100.0):
    """Мини-график последних секунд: заливка и линия."""
    if len(values) < 2:
        c.create_line(x0, y1, x1, y1, fill=c.pal.grid, width=c.px(1))
        return
    n = 120
    vals = list(values)[-n:]
    step = (x1 - x0) / (n - 1)
    start = x1 - step * (len(vals) - 1)
    pts = []
    for i, v in enumerate(vals):
        v = max(0.0, min(top, v))
        pts += [start + i * step, y1 - (y1 - y0) * v / top]
    c.create_polygon(start, y1, *pts, x1, y1, fill=soft, outline="")
    c.create_line(*pts, fill=color, width=max(1, c.px(1.6)), capstyle="round", joinstyle="round")
    dot(c, pts[-2], pts[-1], c.px(3), color)


class MetricCard(Box):
    """Карточка: название, цвет состояния, большое число, подпись, мини-график, детали."""

    def __init__(
        self, master, pal, fonts, scale, title: str, series: int = 0, hint: str = "", info=""
    ):
        super().__init__(master, pal, fonts, scale, fixed_height=card_height(scale, fonts))
        self.title, self.hint, self.info = title, hint, info
        self.series = series
        self.level, self.level_word = "none", ""
        self.value, self.caption = "—", ""
        self.lines: list[tuple[str, str | None]] = []  # (текст, цвет или None)
        self.trace: list[float] = []

    def set(self, value, caption, lines, trace, level, level_word) -> None:
        state = (value, caption, tuple(lines), len(trace), trace[-1:], level, level_word)
        if getattr(self, "_last", None) == state:
            return
        self._last = state
        self.value, self.caption, self.lines = value, caption, lines
        self.trace, self.level, self.level_word = trace, level, level_word
        self.redraw()

    def draw(self, w: int) -> float:
        p, f, px = self.pal, self.fonts, self.px
        pad = px(18)
        top = card_title(self, pad, w, self.title, self.hint, self.info)
        if self.level_word:
            level_badge(self, w - pad, pad + px(2), self.level, self.level_word)
        y = self.text(pad, top + px(4), self.value, f.big(28))
        if self.caption:
            self.create_text(
                pad, y + px(1), text=self.caption, font=f.small(9), fill=p.muted, anchor="nw"
            )
        top = y + px(22 * f.zoom)
        bottom = top + px(46)
        color = p.series[self.series % len(p.series)]
        soft = p.series_soft[self.series % len(p.series_soft)]
        sparkline(self, pad, top, w - pad, bottom, self.trace, color, soft)
        ly = bottom + px(10)
        for line, color in self.lines[:2]:
            ly = self.text(pad, ly, line, f.small(9), fill=color or p.muted, width=w - 2 * pad)
            ly += px(2)
        return ly


class ListCard(Box):
    """Карточка со списком строк (диски, здоровье дисков, время работы)."""

    def __init__(self, master, pal, fonts, scale, title: str, hint: str = "", info: str = ""):
        super().__init__(master, pal, fonts, scale, fixed_height=card_height(scale, fonts))
        self.title, self.hint, self.info = title, hint, info
        self.level, self.level_word = "none", ""
        self.headline = ""
        self.rows: list[dict] = []
        self.note = ""

    def set(self, headline, rows, note, level, level_word) -> None:
        state = (headline, repr(rows), note, level, level_word)
        if getattr(self, "_last", None) == state:
            return
        self._last = state
        self.headline, self.rows, self.note = headline, rows, note
        self.level, self.level_word = level, level_word
        self.redraw()

    def draw(self, w: int) -> float:
        p, f, px = self.pal, self.fonts, self.px
        pad = px(18)
        y = card_title(self, pad, w, self.title, self.hint, self.info) + px(4)
        if self.level_word:
            level_badge(self, w - pad, pad + px(2), self.level, self.level_word)
        if self.headline:
            y = self.text(pad, y, self.headline, f.big(28)) + px(8)
        else:
            y += px(4)
        for row in self.rows[:4]:
            self.text(pad, y, row["label"], f.body(10), fill=p.text)
            self.text(w - pad, y, row.get("right", ""), f.small(9), fill=p.muted, anchor="ne")
            y += px(21 * f.zoom)
            if row.get("bar") is not None:
                frac = max(0.0, min(1.0, row["bar"]))
                bh = px(5)
                round_rect(self, pad, y, w - pad, y + bh, bh / 2, fill=p.grid, outline="")
                if frac > 0:
                    x1 = pad + (w - 2 * pad) * frac
                    round_rect(
                        self,
                        pad,
                        y,
                        max(pad + bh, x1),
                        y + bh,
                        bh / 2,
                        fill=p.level(row.get("level", "ok"))
                        if row.get("level") != "ok"
                        else p.series[0],
                        outline="",
                    )
                y += bh + px(10)
        if self.note:
            y = self.text(pad, y + px(2), self.note, f.small(9), fill=p.muted, width=w - 2 * pad)
        return y


def same_width(buttons, extra: int = 0) -> None:
    """Одинаковая ширина у группы кнопок (сетка выбора языка)."""
    widest = max(int(b["width"]) for b in buttons) + extra
    for b in buttons:
        b.configure(width=widest)
        b.draw()


class Button(tk.Canvas):
    """Плоская кнопка со скруглением; primary — залитая акцентом."""

    def __init__(self, master, pal, fonts, scale, text, command: Callable, primary=False, bg=None):
        self.pal, self.fonts, self.s = pal, fonts, scale
        self.primary = primary
        self.command = command
        self.label = text
        self.enabled = True
        self.hover = False
        font = fonts.heading(10)
        self._font = font
        probe = tk.Label(master, text=text, font=font)
        width = probe.winfo_reqwidth() + round(32 * scale)
        probe.destroy()
        super().__init__(
            master,
            width=width,
            height=round(38 * scale),
            highlightthickness=0,
            bd=0,
            bg=bg or pal.bg,
            cursor="hand2",
        )
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        self.draw()

    def _set_hover(self, value: bool) -> None:
        self.hover = value
        self.draw()

    def _click(self, _e) -> None:
        if self.enabled:
            self.command()

    def set_text(self, text: str, enabled: bool = True) -> None:
        self.label, self.enabled = text, enabled
        probe = tk.Label(self, text=text, font=self._font)
        width = probe.winfo_reqwidth() + round(32 * self.s)
        probe.destroy()
        self.configure(width=max(width, int(self["width"])), cursor="hand2" if enabled else "")
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        w, h = int(self["width"]), int(self["height"])
        p = self.pal
        if self.primary:
            fill = p.accent if self.enabled else p.faint
            fg = p.accent_text
        else:
            fill = p.border if self.hover else p.surface_hover
            fg = p.text if self.enabled else p.faint
        if self.primary and self.hover and self.enabled:
            fill = _mix(fill, "#000000" if not p.dark else "#ffffff", 0.12)
        round_rect(self, 0, 0, w, h, h / 2, fill=fill, outline="")
        self.create_text(w / 2, h / 2, text=self.label, font=self._font, fill=fg)


class Tabs(tk.Canvas):
    """Вкладки текстом с подчёркиванием у активной."""

    def __init__(self, master, pal, fonts, scale, items: list[tuple[str, str]], on_select):
        super().__init__(master, height=round(38 * scale), highlightthickness=0, bd=0, bg=pal.bg)
        self.pal, self.fonts, self.s = pal, fonts, scale
        self.items, self.on_select = items, on_select
        self.active = items[0][0]
        self.draw()

    def select(self, key: str) -> None:
        self.active = key
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        x = 0
        h = int(self["height"])
        for key, label in self.items:
            active = key == self.active
            t = self.create_text(
                x,
                h / 2 - round(2 * self.s),
                text=label,
                anchor="w",
                font=self.fonts.heading(11),
                fill=self.pal.text if active else self.pal.muted,
            )
            box = self.bbox(t)
            if active:
                self.create_line(
                    box[0], h - 2, box[2], h - 2, fill=self.pal.accent, width=round(3 * self.s)
                )
            hit = self.create_rectangle(box[0] - 6, 0, box[2] + 6, h, outline="", fill="")
            for item in (t, hit):
                self.tag_bind(item, "<Button-1>", lambda e, k=key: self.on_select(k))
                self.tag_bind(item, "<Enter>", lambda e: self.configure(cursor="hand2"))
                self.tag_bind(item, "<Leave>", lambda e: self.configure(cursor=""))
            x = box[2] + round(28 * self.s)
        self.configure(width=x)


class Switch(tk.Canvas):
    """Переключатель «вкл/выкл» с подписью слева."""

    def __init__(self, master, pal, fonts, scale, label: str, value: bool, on_change, bg=None):
        self.pal, self.fonts, self.s = pal, fonts, scale
        self.label, self.value, self.on_change = label, value, on_change
        self._font = fonts.body(10)
        probe = tk.Label(master, text=label, font=self._font)
        self.text_w = probe.winfo_reqwidth() + round(10 * scale) if label else 0
        probe.destroy()
        self.track_w, self.track_h = round(40 * scale), round(22 * scale)
        super().__init__(
            master,
            width=self.text_w + self.track_w,
            height=round(38 * scale),
            highlightthickness=0,
            bd=0,
            bg=bg or pal.bg,
            cursor="hand2",
        )
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self.draw()

    def toggle(self) -> None:
        self.value = not self.value
        self.draw()
        self.on_change(self.value)

    def set(self, value: bool) -> None:
        """Показать значение, не вызывая on_change (например, после отказа в окне «Включить?»)."""
        if value != self.value:
            self.value = value
            self.draw()

    def draw(self) -> None:
        self.delete("all")
        p = self.pal
        h = int(self["height"])
        if self.label:
            self.create_text(0, h / 2, text=self.label, anchor="w", font=self._font, fill=p.muted)
        x0 = self.text_w
        y0 = (h - self.track_h) / 2
        fill = p.accent if self.value else p.border
        round_rect(self, x0, y0, x0 + self.track_w, y0 + self.track_h, self.track_h / 2,
                   fill=fill, outline="")  # fmt: skip
        r = self.track_h / 2 - round(3 * self.s)
        cx = x0 + (self.track_w - self.track_h / 2 if self.value else self.track_h / 2)
        cy = y0 + self.track_h / 2
        dot(self, cx, cy, r, "#ffffff", under=fill)


class Segmented(tk.Canvas):
    """Переключатель «24 часа / 7 дней»."""

    def __init__(self, master, pal, fonts, scale, items, on_select, bg=None, seg_width=92):
        super().__init__(
            master, height=round(32 * scale), highlightthickness=0, bd=0, bg=bg or pal.bg
        )
        self.pal, self.fonts, self.s = pal, fonts, scale
        self.items, self.on_select = items, on_select
        self.active = items[0][0]
        self.seg_w = round(seg_width * scale)
        self.configure(width=self.seg_w * len(items))
        self.draw()

    def select(self, key) -> None:
        self.active = key
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        h = int(self["height"])
        w = self.seg_w * len(self.items)
        round_rect(self, 0, 0, w, h, h / 2, fill=self.pal.border, outline="")
        for i, (key, label) in enumerate(self.items):
            x0 = i * self.seg_w
            if key == self.active:
                round_rect(
                    self,
                    x0 + 3,
                    3,
                    x0 + self.seg_w - 3,
                    h - 3,
                    (h - 6) / 2,
                    fill=self.pal.surface,
                    under=self.pal.border,
                )
            t = self.create_text(
                x0 + self.seg_w / 2,
                h / 2,
                text=label,
                font=self.fonts.body(9),
                fill=self.pal.text if key == self.active else self.pal.muted,
            )
            hit = self.create_rectangle(x0, 0, x0 + self.seg_w, h, outline="", fill="")
            for item in (t, hit):
                self.tag_bind(item, "<Button-1>", lambda e, k=key: self.on_select(k))


class Dropdown(tk.Canvas):
    """Выпадающий список (например, языки): кнопка «🌐 Українська ⌄», по щелчку — список.
    Всё рисуется сглаженными картинками (gui/aa.py): ровные скругления и стрелка.
    Список закрывается выбором, Esc, щелчком мимо или когда окно теряет фокус."""

    def __init__(self, master, pal, fonts, scale, items, on_select, bg=None):
        self.pal, self.fonts, self.s = pal, fonts, scale
        self.items, self.on_select = list(items), on_select
        self.active = self.items[0][0]
        self.popup: tk.Toplevel | None = None
        self.rows: list[tk.Canvas] = []
        self.hover = False
        self._bg = bg or pal.bg
        self._font = fonts.body(9)
        probe = tk.Label(master, font=self._font)
        widest = 0
        for _key, label in self.items:
            probe.configure(text=label)
            widest = max(widest, probe.winfo_reqwidth())
        probe.destroy()
        self._text_w = widest
        px = lambda v: round(v * scale)  # noqa: E731
        super().__init__(master, width=widest + px(70), height=px(34), highlightthickness=0,
                         bd=0, bg=self._bg, cursor="hand2")  # fmt: skip
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self._gx, self._gr = 21 * scale, 6.5 * scale
        self.draw()
        self.after(1500, self._warm, [(True, False), (True, True), (False, True)])

    def _set_hover(self, value: bool) -> None:
        self.hover = value
        self.draw()

    def label(self) -> str:
        return dict(self.items).get(self.active, self.active)

    def select(self, key) -> None:
        self.active = key
        self.draw()

    def _pill(self, hover: bool, open_: bool):
        """Сглаженная картинка кнопки для состояния (из кеша, если уже рисовалась)."""
        from pcdoctor.gui import aa

        w, h, p, s = int(self["width"]), int(self["height"]), self.pal, self.s
        hot = hover or open_
        fill = p.surface_hover if hot else p.surface
        edge = p.accent if open_ else (p.faint if hover else p.border)
        icon = p.text if hot else p.muted
        pill = aa.rounded_rect(0.5, 0.5, w - 0.5, h - 0.5, (h - 1) / 2)
        stroke = max(1.3, 1.5 * s)
        layers = [(pill, fill), (aa.ring(pill, max(1.0, s)), edge)]
        layers += [(g, icon) for g in aa.globe(self._gx, h / 2, self._gr, stroke * 0.85)]
        layers.append((aa.chevron(w - 17 * s, h / 2, 4 * s, stroke, up=open_), icon))
        return aa.image(self, w, h, self._bg, layers, ("dropdown", fill, edge, icon, open_, s))

    def _warm(self, states) -> None:
        """Заранее, по одной, рисует остальные состояния — первое наведение без задержки."""
        if not states:
            return
        try:
            self._pill(*states[0])
        except tk.TclError:
            return
        self.after(120, self._warm, states[1:])

    def draw(self) -> None:
        self.delete("all")
        h = int(self["height"])
        self._img = self._pill(self.hover, self.popup is not None)
        self.create_image(0, 0, image=self._img, anchor="nw")
        self.create_text(self._gx + self._gr + 8 * self.s, h / 2, text=self.label(), anchor="w",
                         font=self._font, fill=self.pal.text)  # fmt: skip

    def toggle(self) -> None:
        if self.popup is not None:
            self.close()
        else:
            self.open()

    def _draw_row(self, row: tk.Canvas) -> None:
        from pcdoctor.gui import aa

        row.delete("all")
        p, s = self.pal, self.s
        w, h = int(row["width"]), int(row["height"])
        active = row.key == self.active
        fill = p.surface_hover if row.hover else p.surface
        layers = []
        if row.hover or active:
            if active and not row.hover:
                fill = _mix(p.surface, p.accent, 0.12)
            layers.append((aa.rounded_rect(0, 0, w, h, 8 * s), fill))
        if active:
            layers.append((aa.check(16 * s, h / 2, 4.5 * s, max(1.4, 1.7 * s)), p.accent))
        img = aa.image(row, w, h, p.surface, layers, ("row", fill, active, row.hover, s))
        row.create_image(0, 0, image=img, anchor="nw")
        row.img = img
        row.create_text(32 * s, h / 2, text=row.text, anchor="w", font=self._font,
                        fill=p.text)  # fmt: skip

    def open(self) -> None:
        p, px = self.pal, lambda v: round(v * self.s)
        top = tk.Toplevel(self)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=p.border)
        box = tk.Frame(top, bg=p.surface, padx=px(5), pady=px(5))
        box.pack(padx=1, pady=1)
        width = max(self._text_w + px(60), self.winfo_width() - px(12))
        self.rows = []
        for key, label in self.items:
            row = tk.Canvas(box, width=width, height=px(34), bg=p.surface, highlightthickness=0,
                            bd=0, cursor="hand2")  # fmt: skip
            row.key, row.text, row.hover = key, label, False
            row.pack(fill="x")
            row.bind("<Enter>", lambda e, r=row: self._row_hover(r, True))
            row.bind("<Leave>", lambda e, r=row: self._row_hover(r, False))
            row.bind("<ButtonRelease-1>", lambda e, k=key: self._pick(k))
            self._draw_row(row)
            self.rows.append(row)
        top.update_idletasks()
        tw = top.winfo_reqwidth()
        x = self.winfo_rootx() + self.winfo_width() - tw
        y = self.winfo_rooty() + self.winfo_height() + px(6)
        top.geometry(f"{tw}x{top.winfo_reqheight()}+{max(0, x)}+{y}")
        top.bind("<Escape>", lambda e: self.close())
        top.bind("<FocusOut>", lambda e: self.after(80, self._close_if_unfocused))
        self.popup = top
        self._outside = self.winfo_toplevel().bind("<Button-1>", self._click_outside, add="+")
        _round_corners(top)
        try:
            top.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        top.deiconify()
        top.focus_force()
        self._fade(top, 0)
        self.draw()

    def _fade(self, top: tk.Toplevel, step: int) -> None:
        """Мягкое появление за ~100 мс."""
        if self.popup is not top:
            return
        try:
            top.attributes("-alpha", min(1.0, (step + 1) / 6))
        except tk.TclError:
            return
        if step < 5:
            self.after(16, self._fade, top, step + 1)

    def _row_hover(self, row: tk.Canvas, value: bool) -> None:
        row.hover = value
        try:
            self._draw_row(row)
        except tk.TclError:
            pass

    def _close_if_unfocused(self) -> None:
        if self.popup is None:
            return
        try:
            focus = self.popup.focus_displayof()
        except (tk.TclError, KeyError):
            focus = None
        if focus is None or focus.winfo_toplevel() is not self.popup:
            self.close()

    def _click_outside(self, e) -> None:
        if self.popup is not None and e.widget is not self:
            self.close()

    def _pick(self, key) -> None:
        self.close()
        if key != self.active:
            self.select(key)
            self.on_select(key)

    def close(self) -> None:
        top, self.popup = self.popup, None
        self.rows = []
        if top is not None:
            try:
                self.winfo_toplevel().unbind("<Button-1>", self._outside)
            except (tk.TclError, AttributeError):
                pass
            try:
                top.destroy()
            except tk.TclError:
                pass
        try:
            self.draw()
        except tk.TclError:
            pass


def _round_corners(top: tk.Toplevel) -> None:
    """Windows 11: скруглённые углы и тень у всплывающего окна. На Windows 10 — ничего."""
    try:
        import ctypes

        top.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(top.winfo_id()) or top.winfo_id()
        pref = ctypes.c_int(3)  # DWMWCP_ROUNDSMALL
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), 4)
    except Exception:  # noqa: BLE001 — нет dwmapi или старая Windows: просто прямые углы
        pass


def _mix(a: str, b: str, t: float) -> str:
    ca = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb, strict=True))


# ---------- график истории ----------

NICE = (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10)


def nice_step(span: float, ticks: int = 4) -> float:
    raw = span / ticks if span > 0 else 1
    mag = 10 ** math.floor(math.log10(raw))
    return next(n * mag for n in NICE if n * mag >= raw)


class Chart(Box):
    """График истории: средняя линия, полоса пиков, зоны «внимание/проблема», подсказка."""

    def __init__(self, master, pal, fonts, scale, title, hint, texts):
        super().__init__(master, pal, fonts, scale, fixed_height=round(300 * scale))
        self.title, self.hint, self.t = title, hint, texts
        self.chart: dict | None = None
        self.bucket = 300
        self.span = (0, 1)
        self.plot = (0, 0, 1, 1)
        self.ymax = 100.0
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self.delete("hover"))

    def set(self, chart: dict, span: tuple[int, int], bucket: int) -> None:
        self.chart, self.span, self.bucket = chart, span, bucket
        self.redraw()

    def _y_range(self) -> tuple[float, float]:
        c = self.chart or {}
        zones = c.get("zones") or {}
        vals = [p[2] for ln in c.get("lines", []) for p in ln["points"]]
        hi = max(vals or [1])
        lo = min([p[1] for ln in c.get("lines", []) for p in ln["points"]] or [0])
        if zones.get("max"):
            return 0.0, float(zones["max"])
        for k in ("yellow", "red", "limit"):
            if zones.get(k):
                hi = max(hi, zones[k])
        lo = min(lo, hi - 10)
        step = nice_step(hi - lo)
        return max(0.0, math.floor(lo / step) * step), math.ceil(hi / step) * step

    def draw(self, w: int) -> float:
        p, f, px = self.pal, self.fonts, self.px
        pad = px(18)
        h = self.fixed_height
        item = self.create_text(pad, pad, text=self.title, font=f.heading(11), fill=p.text,
                                anchor="nw")  # fmt: skip
        box = self.bbox(item)
        if self.hint:
            info_icon(self, box[2] + px(8), (box[1] + box[3]) / 2, self.hint)
        y = self.text(pad, box[3] + px(2), self.hint, f.small(9), fill=p.muted,
                      width=w - 2 * pad)  # fmt: skip
        c = self.chart
        lines = (c or {}).get("lines", [])
        if len(lines) > 1:
            lx = pad
            for i, ln in enumerate(lines):
                color = p.series[i % len(p.series)]
                self.create_line(lx, y + px(12), lx + px(14), y + px(12), fill=color, width=px(3))
                t = self.create_text(
                    lx + px(20),
                    y + px(12),
                    text=ln["name"],
                    anchor="w",
                    font=f.small(9),
                    fill=p.muted,
                )
                lx = self.bbox(t)[2] + px(16)
            y += px(22)
        left, right = pad + px(34), w - pad - px(64)
        top, bottom = y + px(14), h - pad - px(18)
        self.plot = (left, top, right, bottom)
        if not lines:
            self.text(
                w / 2,
                (top + bottom) / 2,
                self.t("charts.empty"),
                f.small(9),
                fill=p.faint,
                anchor="center",
                width=w - 4 * pad,
                justify="center",
            )
            return h
        lo, hi = self._y_range()
        self.ymax = hi
        self.ylo = lo
        step = nice_step(hi - lo)
        v = lo
        while v <= hi + 1e-9:
            yy = self._y(v)
            self.create_line(left, yy, right, yy, fill=p.grid)
            self.create_text(
                left - px(8), yy, text=num(v), anchor="e", font=f.small(8), fill=p.faint
            )
            v += step
        t0, t1 = self.span
        hours = (t1 - t0) / 3600
        tick_every = 6 * 3600 if hours <= 30 else 86400
        first = (t0 // tick_every + 1) * tick_every
        for ts in range(int(first), int(t1) + 1, tick_every):
            xx = self._x(ts)
            fmt = "%H:%M" if hours <= 30 else "%d.%m"
            self.create_text(
                xx,
                bottom + px(6),
                text=datetime.fromtimestamp(ts).strftime(fmt),
                anchor="n",
                font=f.small(8),
                fill=p.faint,
            )
        zones = c.get("zones") or {}
        labels = []
        for key, color, word in (
            ("limit", p.crit, self.t("charts.zone_limit")),
            ("red", p.crit, self.t("charts.zone_red")),
            ("yellow", p.warn, self.t("charts.zone_yellow")),
        ):
            if zones.get(key) is not None and lo <= zones[key] <= hi:
                yy = self._y(zones[key])
                self.create_line(left, yy, right, yy, fill=color, dash=(4, 3))
                labels.append([yy, f"{word} {num(zones[key])}", color])
        labels.sort()
        for i in range(1, len(labels)):
            if labels[i][0] - labels[i - 1][0] < px(15):
                labels[i][0] = labels[i - 1][0] + px(15)
        for yy, text, color in labels:
            self.create_text(right + px(6), yy, text=text, anchor="w", font=f.small(8), fill=color)
        for i, ln in enumerate(lines):
            color = p.series[i % len(p.series)]
            soft = p.series_soft[i % len(p.series_soft)]
            for seg in self._segments(ln["points"]):
                if len(lines) == 1 and len(seg) > 1:
                    band = [self._x(q[0]) for q in seg]
                    poly = []
                    for q, xx in zip(seg, band, strict=True):
                        poly += [xx, self._y(q[2])]
                    for q, xx in zip(reversed(seg), reversed(band), strict=True):
                        poly += [xx, self._y(q[1])]
                    self.create_polygon(poly, fill=soft, outline="")
                pts = []
                for q in seg:
                    pts += [self._x(q[0]), self._y(q[1])]
                if len(pts) >= 4:
                    self.create_line(*pts, fill=color, width=max(1, px(1.8)), joinstyle="round")
                else:
                    dot(self, pts[0], pts[1], px(2.5), color)
        return h

    def _segments(self, points):
        out, cur = [], []
        for q in points:
            if cur and q[0] - cur[-1][0] > self.bucket * 2.5:
                out.append(cur)
                cur = []
            cur.append(q)
        if cur:
            out.append(cur)
        return out

    def _x(self, ts: float) -> float:
        left, _, right, _ = self.plot
        t0, t1 = self.span
        return left + (right - left) * (ts - t0) / max(1, t1 - t0)

    def _y(self, v: float) -> float:
        _, top, _, bottom = self.plot
        lo = getattr(self, "ylo", 0.0)
        return bottom - (bottom - top) * (v - lo) / max(1e-9, self.ymax - lo)

    def _hover(self, e) -> None:
        self.delete("hover")
        c = self.chart
        left, top, right, bottom = self.plot
        if not c or not c.get("lines") or not (left <= e.x <= right and top <= e.y <= bottom):
            return
        t0, t1 = self.span
        ts = t0 + (e.x - left) / max(1, right - left) * (t1 - t0)
        rows = []
        best_ts = None
        for i, ln in enumerate(c["lines"]):
            if not ln["points"]:
                continue
            q = min(ln["points"], key=lambda q: abs(q[0] - ts))
            if abs(q[0] - ts) > self.bucket * 1.5:
                continue
            best_ts = q[0]
            rows.append((i, ln["name"], q))
        if not rows:
            return
        p, f, px = self.pal, self.fonts, self.px
        x = self._x(best_ts)
        self.create_line(x, top, x, bottom, fill=p.faint, tags="hover")
        unit = c.get("unit", "")
        lines = [datetime.fromtimestamp(best_ts).strftime("%d.%m %H:%M")]
        for i, name, q in rows:
            color = p.series[i % len(p.series)]
            r = px(4)
            yy = self._y(q[1])
            dot(self, x, yy, r, color, outline=p.surface, width=px(2), tags="hover")
            label = f"{name}: " if name else ""
            peak = f"  ({self.t('charts.peak', v=num(q[2]))})" if q[2] - q[1] >= 1 else ""
            lines.append(f"{label}{num(q[1])} {unit}{peak}")
        text = "\n".join(lines)
        t = self.create_text(
            0, 0, text=text, anchor="nw", font=f.small(9), fill=p.text, tags="hover"
        )
        bx = self.bbox(t)
        tw, th = bx[2] - bx[0], bx[3] - bx[1]
        tx = x + px(12) if x + px(12) + tw + px(16) < right + px(60) else x - px(12) - tw - px(16)
        ty = max(top, min(e.y - th / 2, bottom - th - px(12)))
        self.coords(t, tx + px(8), ty + px(6))
        bgr = round_rect(
            self,
            tx,
            ty,
            tx + tw + px(16),
            ty + th + px(12),
            px(8),
            fill=p.bg,
            outline="",
            tags="hover",
        )
        self.tag_raise(t, bgr)


def ago_text(ts: float | None) -> str:
    if ts is None:
        return ""
    return time.strftime("%H:%M:%S", time.localtime(ts))
