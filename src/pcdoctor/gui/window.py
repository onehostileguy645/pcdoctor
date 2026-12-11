"""Главное окно pcdoctor.

Три вкладки: «Обзор» (живые показания раз в секунду и находки), «История» (графики за
24 часа и 7 дней), «Журнал» (сбои Windows). Пока окно свёрнуто, живой замер спит.
Фоновое наблюдение (Runner, раз в минуту, пишет историю) работает в этом же процессе,
если оно не запущено отдельно автозапуском.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import tkinter as tk
from importlib import resources
from pathlib import Path

from pcdoctor import dashboard, settings
from pcdoctor.gui import theme
from pcdoctor.gui.texts import Texts, num
from pcdoctor.gui.widgets import (
    Box,
    Button,
    Chart,
    ListCard,
    MetricCard,
    Segmented,
    Switch,
    Tabs,
)
from pcdoctor.history import History
from pcdoctor.live import LiveSampler, LiveThread
from pcdoctor.rules_config import load_rules

log = logging.getLogger(__name__)

TITLE = "pcdoctor"
LIVE_MS = 1000
DB_MS = 15_000
CHARTS_MS = 60_000


# ---------- плашки обзора ----------


class StatusBox(Box):
    def __init__(self, master, pal, fonts, scale, texts: Texts):
        super().__init__(master, pal, fonts, scale)
        self.t = texts
        self.status = "empty"
        self.checked: float | None = None
        self.live = True
        self.counts = {"red": 0, "yellow": 0}

    def set(self, status, checked, live, counts) -> None:
        state = (status, self.t.ago(checked), live, tuple(counts.items()))
        if getattr(self, "_last", None) == state:
            return
        self._last = state
        self.status, self.checked, self.live, self.counts = status, checked, live, counts
        self.fill = {
            "ok": self.pal.ok_soft,
            "yellow": self.pal.warn_soft,
            "red": self.pal.crit_soft,
        }.get(status, self.pal.surface)
        self.redraw()

    def draw(self, w: int) -> float:
        p, f, px = self.pal, self.fonts, self.px
        pad = px(22)
        level = {"ok": "ok", "yellow": "yellow", "red": "red"}.get(self.status, "none")
        color = p.level(level)
        r = px(26)
        cx, cy = pad + r, pad + r
        self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")
        glyph = {"ok": "✓", "yellow": "!", "red": "!", "stale": "…", "empty": "…"}.get(
            self.status, "…"
        )
        self.create_text(cx, cy, text=glyph, font=f.title(20), fill="#ffffff")
        if self.status in ("stale", "empty"):
            title, sub = self.t.pair(f"app.{self.status}")
        else:
            title, sub = self.t.pair(f"status.{self.status}")
        x = cx + r + px(18)
        right_w = px(190)
        y = self.text(x, pad - px(2), title, f.title(20), width=w - x - right_w)
        y = self.text(x, y + px(2), sub, f.body(10), fill=p.muted, width=w - x - right_w)
        # справа: «в реальном времени» и время последней проверки
        dot = p.ok if self.live else p.faint
        word = self.t("app.live") if self.live else self.t("app.paused")
        t = self.create_text(
            w - pad, pad + px(4), text=word, anchor="ne", font=f.small(9), fill=p.muted
        )
        bx = self.bbox(t)
        rr = px(4)
        dy = (bx[1] + bx[3]) / 2
        self.create_oval(
            bx[0] - px(10) - rr, dy - rr, bx[0] - px(10) + rr, dy + rr, fill=dot, outline=""
        )
        if self.checked:
            self.create_text(
                w - pad,
                bx[3] + px(4),
                text=self.t("checked", ago=self.t.ago(self.checked)),
                anchor="ne",
                font=f.small(9),
                fill=p.muted,
            )
        return max(y, cy + r)


class BackgroundBox(Box):
    """Строка «Наблюдение в фоне: включено/выключено» с кнопкой."""

    def __init__(self, master, pal, fonts, scale, texts, on_click):
        super().__init__(master, pal, fonts, scale)
        self.t = texts
        self.enabled: bool | None = None
        self.button = Button(self, pal, fonts, scale, texts("app.background.enable"), on_click,
                             bg=pal.surface)  # fmt: skip

    def set(self, enabled: bool | None) -> None:
        self.enabled = enabled
        key = "app.background.disable" if enabled else "app.background.enable"
        self.button.set_text(self.t(key), enabled=enabled is not None)
        self.redraw()

    def draw(self, w: int) -> float:
        p, f, px = self.pal, self.fonts, self.px
        pad = px(20)
        bw = int(self.button["width"])
        self.create_window(w - pad, pad - px(4), window=self.button, anchor="ne")
        y = self.text(pad, pad, self.t("app.background.title"), f.heading(11))
        if self.enabled is not None:
            key = "app.background.on" if self.enabled else "app.background.off"
            y = self.text(pad, y + px(4), self.t(key), f.body(10), fill=p.muted,
                          width=w - 2 * pad - bw - px(16))  # fmt: skip
        return max(y, pad + px(34))


class FindingBox(Box):
    """Находка: цвет, заголовок, объяснение; по щелчку — шаги «что сделать»."""

    def __init__(self, master, pal, fonts, scale, texts, finding: dict, expanded: bool, toggle):
        super().__init__(master, pal, fonts, scale)
        self.t, self.f_data, self.expanded = texts, finding, expanded
        self.configure(cursor="hand2")
        self.bind("<Button-1>", lambda e: toggle(finding["rule_id"]))

    def draw(self, w: int) -> float:
        p, f, px = self.pal, self.fonts, self.px
        d = self.f_data
        pad = px(20)
        level = d["severity"]
        r = px(6)
        self.create_oval(
            pad, pad + px(5), pad + 2 * r, pad + px(5) + 2 * r, fill=p.level(level), outline=""
        )
        x = pad + 2 * r + px(12)
        more = self.t("app.findings.less") if self.expanded else self.t("app.findings.more")
        self.create_text(
            w - pad, pad + px(2), text=more, anchor="ne", font=f.small(9), fill=p.accent
        )
        y = self.text(x, pad, d["title"], f.heading(11), width=w - x - pad - px(80))
        y = self.text(x, y + px(4), d["explanation"], f.body(10), fill=p.muted, width=w - x - pad)
        if self.expanded and d.get("check_first"):
            y = self.text(x, y + px(12), self.t("app.findings.steps"), f.heading(10))
            for i, step in enumerate(d["check_first"], 1):
                self.text(x, y + px(6), f"{i}.", f.body(10), fill=p.muted)
                y = self.text(x + px(22), y + px(6), step, f.body(10), width=w - x - pad - px(22))
            if d.get("evidence"):
                y = self.text(
                    x,
                    y + px(10),
                    self.t("findings.evidence", v=d["evidence"]),
                    f.small(9),
                    fill=p.faint,
                    width=w - x - pad,
                )
        return y


class EventBox(Box):
    def __init__(self, master, pal, fonts, scale, texts, cat: dict, expanded: bool, toggle):
        super().__init__(master, pal, fonts, scale)
        self.t, self.cat, self.expanded = texts, cat, expanded
        if cat["total"]:
            self.configure(cursor="hand2")
            self.bind("<Button-1>", lambda e: toggle(cat["id"]))

    def draw(self, w: int) -> float:
        p, f, px = self.pal, self.fonts, self.px
        c = self.cat
        pad = px(20)
        title, explain = self.t.pair(f"events.categories.{c['id']}")
        level = "yellow" if c["total"] else "ok"
        r = px(5)
        self.create_oval(
            pad, pad + px(6), pad + 2 * r, pad + px(6) + 2 * r, fill=p.level(level), outline=""
        )
        x = pad + 2 * r + px(12)
        count = self.t.plural("times", c["total"]) if c["total"] else self.t("events.none")
        self.create_text(
            w - pad,
            pad + px(1),
            text=count,
            anchor="ne",
            font=f.body(10),
            fill=p.text if c["total"] else p.faint,
        )
        y = self.text(x, pad, title, f.heading(11), width=w - x - pad - px(90))
        if c["total"]:
            y = self.text(x, y + px(4), explain, f.body(10), fill=p.muted, width=w - x - pad)
        if self.expanded:
            for g in c["groups"][:12]:
                when = g["last"][:16].replace("T", " ") if isinstance(g["last"], str) else ""
                line = self.t(
                    "events.item",
                    subject=g["subject"],
                    times=self.t.plural("times", g["count"]),
                    when=when,
                )
                y = self.text(x, y + px(8), "• " + line, f.body(10), width=w - x - pad)
                if g.get("example"):
                    y = self.text(
                        x + px(14),
                        y + px(2),
                        f"«{g['example']}»",
                        f.small(9),
                        fill=p.faint,
                        width=w - x - pad - px(14),
                    )
        return y


# ---------- прокручиваемая страница ----------


class Page(tk.Frame):
    """Страница с прокруткой колесом мыши. Содержимое кладётся в self.body."""

    def __init__(self, master, pal):
        super().__init__(master, bg=pal.bg)
        self.canvas = tk.Canvas(self, bg=pal.bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=pal.bg)
        self._win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.bind("<Configure>", self._fit)
        self.body.bind("<Configure>", lambda e: self._update_region())

    def _fit(self, e) -> None:
        self.canvas.itemconfigure(self._win, width=e.width)
        self._update_region()

    def _update_region(self) -> None:
        h = max(self.body.winfo_reqheight(), self.canvas.winfo_height())
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), h))

    def scroll(self, units: int) -> None:
        if self.body.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(units, "units")


# ---------- окно ----------


class App:
    def __init__(
        self,
        root: tk.Tk,
        db_path: Path | None = None,
        live_factory=LiveSampler,
        observe: bool = True,
        lang: str = "ru",
        start_hidden: bool = False,
        tray: bool = True,
    ) -> None:
        self.root = root
        self.t = Texts(lang)
        self.theme_mode = settings.theme()
        self.pal = theme.current_palette(self.theme_mode)
        self.fonts = theme.make_fonts(set(_families(root)))
        self.s = root.winfo_fpixels("1i") / 96
        self.history = History(db_path)
        self.rules = load_rules()
        self.expanded_findings: set[str] = set()
        self.expanded_events: set[str] = set()
        self.period = "24h"
        self.page = "overview"
        self.status: dict = {"status": "empty", "cards": []}
        self.board_fake = False
        self._closing = False
        self._report_busy = False
        self._calls: queue.Queue = queue.Queue()  # результаты фоновых потоков для окна
        self.background_on: bool | None = None
        self.tray = None
        self._tray_level = "ok"

        root.title(TITLE)
        root.configure(bg=self.pal.bg)
        root.geometry(f"{self.px(1080)}x{self.px(780)}")
        root.minsize(self.px(820), self.px(600))
        _set_icon(root)
        root.report_callback_exception = self._tk_error
        root.update_idletasks()
        self._style_title_bar()

        self._build()
        self.live = LiveThread(live_factory)
        self.live.start()
        self.observer = _Observer(db_path) if observe else None

        root.bind("<Unmap>", lambda e: self._visibility(False) if e.widget is root else None)
        root.bind("<Map>", lambda e: self._visibility(True) if e.widget is root else None)
        root.bind_all("<MouseWheel>", self._wheel)
        root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        if tray:
            self._start_tray()
        self.hidden = bool(start_hidden and self.tray)
        if self.hidden:
            root.withdraw()
        self._visibility(not self.hidden)
        self._refresh_db()
        self._tick_live()
        self._drain_calls()
        self._start_background_check()

    def _style_title_bar(self) -> None:
        try:
            theme.style_title_bar(_hwnd(self.root), self.pal.dark)
        except Exception:
            log.debug("Заголовок окна не перекрашен", exc_info=True)

    # ----- значок возле часов -----

    def _start_tray(self) -> None:
        from pcdoctor.gui.tray import Tray

        icons = {"ok": icon_path()}
        for level in ("yellow", "red"):
            path = _asset(f"tray-{level}.ico")
            if path:
                icons[level] = path
        if not icons["ok"]:
            return
        tray = Tray(
            icons,
            "pcdoctor",
            {"open": self.t("app.tray.open"), "quit": self.t("app.tray.quit")},
            on_open=lambda calls=self._calls: calls.put(("show_window", ())),
            on_quit=lambda calls=self._calls: calls.put(("close", ())),
        )
        tray.start()
        tray.ready.wait(5)
        if tray.ok:
            self.tray = tray
        else:
            log.warning("Значок возле часов не появился — крестик будет закрывать программу")
            tray.stop()

    def hide_to_tray(self) -> None:
        """Крестик: спрятать окно в значок возле часов (как Telegram). Без значка — выйти."""
        if self.tray is None:
            self.close()
            return
        self.root.withdraw()
        self.hidden = True
        self._visibility(False)
        if not settings.get("tray_hint_shown"):
            self.tray.notify(self.t("app.tray.hint_title"), self.t("app.tray.hint"))
            settings.put("tray_hint_shown", True)

    def show_window(self) -> None:
        if self._closing:
            return
        self.hidden = False
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()
        self.root.attributes("-topmost", True)  # Windows не даёт фону красть фокус иначе
        self.root.after(300, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()
        self._visibility(True)
        self._refresh_now()

    def _update_tray(self) -> None:
        if self.tray is None:
            return
        status = self.status.get("status", "empty")
        level = status if status in ("yellow", "red") else "ok"
        if status in ("stale", "empty"):
            title = self.t.pair(f"app.{status}")[0]
        else:
            title = self.t.pair(f"status.{status}")[0]
        self.tray.set_status(level, self.t("app.tray.tooltip", status=title))
        if level == "red" and self._tray_level != "red" and self.hidden:
            self.tray.notify(self.t("app.tray.problem_title"), self.t("app.tray.problem"), True)
        self._tray_level = level

    # ----- тема -----

    def _set_dark(self, dark: bool) -> None:
        mode = "dark" if dark else "light"
        settings.put("theme", mode)
        self.theme_mode = mode
        self.pal = theme.current_palette(mode)
        self._rebuild()

    def _rebuild(self) -> None:
        """Перерисовать окно в новых цветах: проще и надёжнее, чем перекрашивать по одному."""
        page = self.page
        for w in self.root.winfo_children():
            if not isinstance(w, tk.Toplevel):
                w.destroy()
        for attr in ("_findings_key", "_journal_key"):
            if hasattr(self, attr):
                delattr(self, attr)
        self.root.configure(bg=self.pal.bg)
        self._style_title_bar()
        self.page = "overview"
        self._build()
        self.background_box.set(self.background_on)
        if page != "overview":
            self.show_page(page)
        self._refresh_now()

    def px(self, v: float) -> int:
        return round(v * self.s)

    def post(self, method: str, *args) -> None:
        """Выполнить метод окна в потоке Tk. Фоновые потоки держат только очередь, а не само
        окно: если последняя ссылка на окно пропадёт в чужом потоке, Tcl аварийно падает."""
        self._calls.put((method, args))

    def _drain_calls(self) -> None:
        if self._closing:
            return
        while True:
            try:
                method, args = self._calls.get_nowait()
            except queue.Empty:
                break
            try:
                getattr(self, method)(*args)
            except Exception:
                log.exception("Окно: ошибка при обработке результата")
        self.root.after(150, self._drain_calls)

    # ----- построение -----

    def _build(self) -> None:
        p, f, px = self.pal, self.fonts, self.px
        outer = tk.Frame(self.root, bg=p.bg)
        outer.pack(fill="both", expand=True, padx=px(28), pady=(px(18), 0))

        header = tk.Frame(outer, bg=p.bg)
        header.pack(fill="x")
        brand = tk.Frame(header, bg=p.bg)
        brand.pack(side="left")
        tk.Label(brand, text=self.t("app.name"), font=f.title(17), bg=p.bg, fg=p.text).pack(
            side="left"
        )
        tk.Label(
            brand, text="  " + self.t("app.subtitle"), font=f.small(9), bg=p.bg, fg=p.muted
        ).pack(side="left", pady=(px(6), 0))
        self.report_btn = Button(
            header, p, f, self.s, self.t("app.report.button"), self._copy_report, primary=True
        )
        self.report_btn.pack(side="right")
        self.theme_switch = Switch(
            header, p, f, self.s, self.t("app.theme.label"), p.dark, self._set_dark
        )
        self.theme_switch.pack(side="right", padx=(0, px(20)))
        self.report_note = tk.Label(header, text="", font=f.small(9), bg=p.bg, fg=p.muted)
        self.report_note.pack(side="right", padx=px(12))

        self.tabs = Tabs(
            outer,
            p,
            f,
            self.s,
            [(k, self.t(f"app.tabs.{k}")) for k in ("overview", "history", "journal")],
            self.show_page,
        )
        self.tabs.pack(anchor="w", pady=(px(14), px(6)))
        tk.Frame(outer, bg=p.border, height=1).pack(fill="x")

        self.pages: dict[str, Page] = {}
        host = tk.Frame(outer, bg=p.bg)
        host.pack(fill="both", expand=True)
        for key in ("overview", "history", "journal"):
            self.pages[key] = Page(host, p)
        self._build_overview(self.pages["overview"].body)
        self._build_history(self.pages["history"].body)
        self._build_journal(self.pages["journal"].body)
        self.pages["overview"].pack(fill="both", expand=True)

        tk.Label(self.root, text=self.t("app.footer"), font=f.small(8), bg=p.bg, fg=p.faint).pack(
            side="bottom", pady=px(8)
        )

    def _build_overview(self, body: tk.Frame) -> None:
        p, f, px = self.pal, self.fonts, self.px
        gap = px(14)
        self.status_box = StatusBox(body, p, f, self.s, self.t)
        self.status_box.pack(fill="x", pady=(px(16), gap))
        grid = tk.Frame(body, bg=p.bg)
        grid.pack(fill="x")
        for col in range(3):
            grid.columnconfigure(col, weight=1, uniform="cards")
        self.card_cpu = MetricCard(grid, p, f, self.s, self.t("app.cpu.title"), series=0)
        self.card_ram = MetricCard(grid, p, f, self.s, self.t("app.ram.title"), series=2)
        self.card_gpu = MetricCard(grid, p, f, self.s, self.t("app.gpu.title"), series=1)
        self.card_disks = ListCard(grid, p, f, self.s, self.t("app.disks.title"))
        self.card_health = ListCard(grid, p, f, self.s, self.t("app.health.title"))
        self.card_uptime = ListCard(grid, p, f, self.s, self.t("app.uptime.title"))
        cards = (
            self.card_cpu,
            self.card_ram,
            self.card_gpu,
            self.card_disks,
            self.card_health,
            self.card_uptime,
        )
        for i, card in enumerate(cards):
            card.grid(
                row=i // 3,
                column=i % 3,
                sticky="nsew",
                padx=(0 if i % 3 == 0 else gap // 2, 0 if i % 3 == 2 else gap // 2),
                pady=(0, gap),
            )
        tk.Label(
            body, text=self.t("app.findings.title"), font=f.heading(13), bg=p.bg, fg=p.text
        ).pack(anchor="w", pady=(px(10), px(8)))
        self.findings_box = tk.Frame(body, bg=p.bg)
        self.findings_box.pack(fill="x", pady=(0, px(6)))
        self.background_box = BackgroundBox(body, p, f, self.s, self.t, self._toggle_background)
        self.background_box.pack(fill="x", pady=(px(10), px(16)))

    def _build_history(self, body: tk.Frame) -> None:
        p, f, px = self.pal, self.fonts, self.px
        top = tk.Frame(body, bg=p.bg)
        top.pack(fill="x", pady=(px(16), px(4)))
        tk.Label(
            top, text=self.t("app.history.title"), font=f.heading(13), bg=p.bg, fg=p.text
        ).pack(side="left")
        self.period_switch = Segmented(
            top,
            p,
            f,
            self.s,
            [(k, self.t(f"charts.periods.{k}")) for k in ("24h", "7d")],
            self._set_period,
        )
        self.period_switch.pack(side="right")
        tk.Label(body, text=self.t("app.history.hint"), font=f.small(9), bg=p.bg, fg=p.muted).pack(
            anchor="w", pady=(0, px(10))
        )
        self.charts_grid = tk.Frame(body, bg=p.bg)
        self.charts_grid.pack(fill="x", pady=(0, px(16)))
        for col in range(2):
            self.charts_grid.columnconfigure(col, weight=1, uniform="charts")
        self.charts: dict[str, Chart] = {}
        self.charts_loaded_at = 0.0

    def _build_journal(self, body: tk.Frame) -> None:
        p, f, px = self.pal, self.fonts, self.px
        tk.Label(
            body, text=self.t("app.journal.title"), font=f.heading(13), bg=p.bg, fg=p.text
        ).pack(anchor="w", pady=(px(16), px(2)))
        tk.Label(
            body, text=self.t("events.hint"), font=f.small(9), bg=p.bg, fg=p.muted, justify="left"
        ).pack(anchor="w", pady=(0, px(10)))
        self.events_box = tk.Frame(body, bg=p.bg)
        self.events_box.pack(fill="x")
        self.past_title = tk.Label(
            body, text=self.t("app.journal.past"), font=f.heading(13), bg=p.bg, fg=p.text
        )
        self.past_box = tk.Frame(body, bg=p.bg)

    # ----- переключение и видимость -----

    def show_page(self, key: str) -> None:
        if key == self.page:
            return
        self.pages[self.page].pack_forget()
        self.page = key
        self.pages[key].pack(fill="both", expand=True)
        self.tabs.select(key)
        if key == "history":
            self._load_charts()
        elif key == "journal":
            self._render_journal()
        self._visibility(True)

    def _visibility(self, shown: bool) -> None:
        """Живой замер — только когда «Обзор» открыт и окно не свёрнуто."""
        if shown and self.page == "overview" and self.root.state() == "normal":
            self.live.resume()
        else:
            self.live.pause()

    def _sync_live(self) -> None:
        """Раз в секунду сверяемся с настоящим состоянием окна: события сворачивания
        приходят не всегда (например, при «Свернуть все окна» Win+D)."""
        shown = self.root.state() == "normal" and bool(self.root.winfo_viewable())
        self._visibility(shown)

    def _wheel(self, e) -> None:
        self.pages[self.page].scroll(-1 if e.delta > 0 else 1)

    # ----- живые показания -----

    def _tick_live(self) -> None:
        if self._closing:
            return
        try:
            self._sync_live()
            if self.page == "overview" and not self.live.paused:
                self._render_live()
        finally:
            self.root.after(LIVE_MS, self._tick_live)

    def _card_level(self, cid: str, key: str | None = None) -> str:
        for c in self.status.get("cards", []):
            if c["id"] == cid and (key is None or c.get("mount") == key or c.get("name") == key):
                return c.get("level", "ok")
        return "none"

    def _level_word(self, level: str) -> str:
        return self.t(f"level.{level}") if level in ("ok", "yellow", "red") else ""

    def _render_live(self) -> None:
        tick, cpu_trace, ram_trace, gpu_trace = self.live.snapshot()
        p = self.pal
        if tick is None:
            return
        lvl = self._card_level("cpu")
        lines: list[tuple[str, str | None]] = []
        if tick.cpu_temp is not None:
            lines.append((self.t("app.cpu.temp", v=num(tick.cpu_temp)), None))
        elif tick.board_temp is not None and not self.board_fake:
            lines.append((self.t("app.cpu.board", v=num(tick.board_temp)), None))
        else:
            lines.append((self.t("app.cpu.no_temp"), p.faint))
        if tick.throttled:
            lines.append((self.t("app.cpu.throttled"), p.warn))
        self.card_cpu.set(
            f"{num(tick.cpu)} %",
            self.t("app.cpu.caption"),
            lines,
            cpu_trace,
            lvl,
            self._level_word(lvl),
        )

        lvl = self._card_level("ram")
        detail = self.t(
            "app.ram.detail", used=num(tick.ram_used_gb, 1), total=num(tick.ram_total_gb, 1)
        )
        self.card_ram.set(
            f"{num(tick.ram_percent)} %",
            self.t("app.ram.caption"),
            [(detail, None)],
            ram_trace,
            lvl,
            self._level_word(lvl),
        )

        if tick.gpus:
            awake = [g for g in tick.gpus if not g.asleep and g.load is not None]
            top = max(awake, key=lambda g: g.load) if awake else None
            glines = []
            for g in tick.gpus[:2]:
                name = _short_gpu(g.name)
                if g.asleep:
                    glines.append((f"{name}: {self.t('app.gpu.asleep')}", None))
                else:
                    temp = f", {self.t('app.gpu.temp', v=num(g.temp))}" if g.temp else ""
                    glines.append((f"{name}: {num(g.load)} %{temp}", None))
            value = f"{num(top.load)} %" if top else "—"
            levels = [c.get("level") for c in self.status.get("cards", []) if c["id"] == "gpu"]
            lvl = (
                "red"
                if "red" in levels
                else "yellow"
                if "yellow" in levels
                else ("ok" if levels else "none")
            )
            self.card_gpu.set(
                value, self.t("app.gpu.caption"), glines, gpu_trace, lvl, self._level_word(lvl)
            )
        else:
            self.card_gpu.set("—", self.t("app.gpu.none"), [], [], "none", "")

        rows = []
        worst = "none"
        system = self.status.get("system_drive", "C:")
        for d in tick.disks:
            lvl = self._card_level("disk", d.mount)
            if lvl == "red" or (lvl == "yellow" and worst != "red") or worst == "none":
                worst = lvl if lvl != "none" else worst
            label = d.mount + (
                f" · {self.t('app.disks.system')}" if d.mount.upper() == system.upper() else ""
            )
            rows.append(
                {
                    "label": label,
                    "right": self.t(
                        "app.disks.free", gb=num(d.free_gb, 1 if d.free_gb < 20 else 0)
                    ),
                    "bar": 1 - d.free_gb / d.total_gb if d.total_gb else 0,
                    "level": lvl if lvl in ("yellow", "red") else "ok",
                }
            )
        self.card_disks.set("", rows, "", worst, self._level_word(worst))

        days = (tick.uptime_s or 0) / 86400
        yellow = int(self.rules.get("uptime", "yellow_days"))
        lvl = "yellow" if days >= yellow else "ok"  # считаем сами: время работы видно сразу
        head = self.t("cards.uptime.less_day") if days < 1 else self.t.plural("days", int(days))
        self.card_uptime.set(
            head, [], self.t("cards.uptime.note", y=yellow), lvl, self._level_word(lvl)
        )

    # ----- данные из истории -----

    def _refresh_db(self) -> None:
        if self._closing:
            return
        try:
            self._refresh_now()
        finally:
            self.root.after(DB_MS, self._refresh_db)

    def _refresh_now(self) -> None:
        now = time.time()
        try:
            self.status = dashboard.build_status(self.history, self.rules, now, self.t.lang)
            self._update_tray()  # цвет значка возле часов — даже когда окно спрятано
        except Exception:
            log.exception("Окно: не удалось прочитать состояние")
            return
        if self.hidden or self.root.state() == "iconic":
            return  # никто не смотрит — окно не перерисовываем
        try:
            ctx = (self.history.get_state("context") or (0, {}))[1]
            self.status["system_drive"] = ctx.get("system_drive", "C:")
            self.board_fake = dashboard.board_temp_is_fake(self.history, now)
            self.status_box.set(
                self.status["status"],
                self.status.get("updated"),
                not self.live.paused,
                self.status.get("counts", {}),
            )
            self._render_health()
            self._render_findings(dashboard.build_findings(self.history, now))
            if self.page == "journal":
                self._render_journal()
            if self.page == "history" and now - self.charts_loaded_at > CHARTS_MS / 1000:
                self._load_charts()
            if self.page == "overview":
                self._render_live()
        except Exception:
            log.exception("Окно: не удалось обновить данные")

    def _render_health(self) -> None:
        state = self.history.get_state("disk_health")
        lvl = self._card_level("disk_health")
        if not state or not state[1]:
            self.card_health.set("—", [], self.t("app.health.unknown"), "none", "")
            return
        words = self.t.raw("cards.disk_health.health")
        rows = []
        for d in state[1][:3]:
            word = words.get(d.get("health") or "Unknown", d.get("health") or "?")
            wear = d.get("wear_percent")
            right = word + (f", {self.t('app.health.wear', v=num(wear))}" if wear else "")
            rows.append({"label": _short_disk(d["name"]), "right": right})
        healthy = all((d.get("health") or "") == "Healthy" for d in state[1])
        head = words.get("Healthy") if healthy else words.get("Warning")
        self.card_health.set(head.capitalize(), rows, "", lvl, self._level_word(lvl))

    def _toggle_finding(self, rule_id: str) -> None:
        self.expanded_findings ^= {rule_id}
        self._render_findings(dashboard.build_findings(self.history, time.time()))

    def _render_findings(self, data: dict) -> None:
        key = repr((data["current"], sorted(self.expanded_findings)))
        if getattr(self, "_findings_key", None) == key:
            return
        self._findings_key = key
        for w in self.findings_box.winfo_children():
            w.destroy()
        p, f = self.pal, self.fonts
        if not data["current"]:
            box = _OkLine(self.findings_box, p, f, self.s, "✓  " + self.t("findings.none"))
            box.pack(fill="x")
            return
        for item in data["current"]:
            FindingBox(
                self.findings_box,
                p,
                f,
                self.s,
                self.t,
                item,
                item["rule_id"] in self.expanded_findings,
                self._toggle_finding,
            ).pack(fill="x", pady=(0, self.px(10)))

    def _toggle_event(self, cid: str) -> None:
        self.expanded_events ^= {cid}
        self._render_journal(force=True)

    def _render_journal(self, force: bool = False) -> None:
        data = dashboard.build_events(self.history)
        past = dashboard.build_findings(self.history, time.time())["past"]
        key = repr((data, past, sorted(self.expanded_events)))
        if not force and getattr(self, "_journal_key", None) == key:
            return
        self._journal_key = key
        for w in self.events_box.winfo_children():
            w.destroy()
        p, f = self.pal, self.fonts
        if data.get("updated") is None:
            _OkLine(self.events_box, p, f, self.s, self.t("events.waiting")).pack(fill="x")
        elif data.get("error"):
            _OkLine(self.events_box, p, f, self.s, self.t("events.error")).pack(fill="x")
        else:
            for cat in data["categories"]:
                EventBox(
                    self.events_box,
                    p,
                    f,
                    self.s,
                    self.t,
                    cat,
                    cat["id"] in self.expanded_events,
                    self._toggle_event,
                ).pack(fill="x", pady=(0, self.px(8)))
        for w in self.past_box.winfo_children():
            w.destroy()
        if past:
            self.past_title.pack(anchor="w", pady=(self.px(16), self.px(8)))
            self.past_box.pack(fill="x", pady=(0, self.px(16)))
            for item in past:
                line = self.t(
                    "findings.past_item",
                    title=item["title"],
                    times=self.t.plural("times", item["times"]),
                    when=self.t.ago(item["last"]),
                )
                _OkLine(self.past_box, p, f, self.s, line, level=item["severity"]).pack(
                    fill="x", pady=(0, self.px(6))
                )
        else:
            self.past_title.pack_forget()
            self.past_box.pack_forget()

    # ----- графики -----

    def _set_period(self, period: str) -> None:
        self.period = period
        self.period_switch.select(period)
        self._load_charts()

    def _load_charts(self) -> None:
        now = time.time()
        self.charts_loaded_at = now
        data = dashboard.build_series(self.history, self.rules, self.period, now)
        wanted = [c["id"] for c in data["charts"]]
        if list(self.charts) != wanted:
            for w in self.charts_grid.winfo_children():
                w.destroy()
            self.charts = {}
            gap = self.px(14)
            for i, cid in enumerate(wanted):
                title, hint = self.t.pair(f"charts.{cid}")
                chart = Chart(self.charts_grid, self.pal, self.fonts, self.s, title, hint, self.t)
                chart.grid(
                    row=i // 2,
                    column=i % 2,
                    sticky="nsew",
                    padx=(0 if i % 2 == 0 else gap // 2, gap // 2 if i % 2 == 0 else 0),
                    pady=(0, gap),
                )
                self.charts[cid] = chart
        for c in data["charts"]:
            self.charts[c["id"]].set(c, (data["from"], data["to"]), data["bucket"])
        if not data["charts"]:
            _OkLine(self.charts_grid, self.pal, self.fonts, self.s, self.t("charts.empty")).grid(
                row=0, column=0, columnspan=2, sticky="ew"
            )

    # ----- отчёт для ИИ -----

    def _copy_report(self) -> None:
        if self._report_busy:
            return
        self._report_busy = True
        self.report_btn.set_text(self.t("app.report.busy"), enabled=False)
        self.report_note.configure(text="")
        threading.Thread(
            target=_report_worker, args=(self.t.lang, self._calls), name="report", daemon=True
        ).start()

    def _report_done(self, text, ok, err) -> None:
        self._report_busy = False
        if ok:
            self.report_btn.set_text(self.t("app.report.done"))
            self.report_note.configure(text=self.t("report.done"))
            self.root.after(8000, self._report_reset)
            return
        self.report_btn.set_text(self.t("app.report.button"))
        if text:
            self._show_report_text(text)
        else:
            self.report_note.configure(text=self.t("report.failed"), fg=self.pal.crit)

    def _report_reset(self) -> None:
        if not self._closing and not self._report_busy:
            self.report_btn.set_text(self.t("app.report.button"))
            self.report_note.configure(text="", fg=self.pal.muted)

    def _show_report_text(self, text: str) -> None:
        win = tk.Toplevel(self.root, bg=self.pal.bg)
        win.title(self.t("app.report.manual_title"))
        win.geometry(f"{self.px(720)}x{self.px(560)}")
        tk.Label(
            win,
            text=self.t("app.report.manual"),
            font=self.fonts.body(10),
            bg=self.pal.bg,
            fg=self.pal.text,
            wraplength=self.px(660),
            justify="left",
        ).pack(anchor="w", padx=self.px(16), pady=self.px(12))
        box = tk.Text(
            win,
            font=self.fonts.small(9),
            wrap="word",
            bg=self.pal.surface,
            fg=self.pal.text,
            relief="flat",
            padx=self.px(12),
            pady=self.px(12),
        )
        box.insert("1.0", text)
        box.pack(fill="both", expand=True, padx=self.px(16), pady=(0, self.px(16)))
        box.focus_set()
        box.tag_add("sel", "1.0", "end")

    # ----- наблюдение в фоне (задача Планировщика) -----

    def _start_background_check(self) -> None:
        threading.Thread(target=_background_worker, args=(self._calls,), daemon=True).start()

    def _background_known(self, enabled: bool | None) -> None:
        self.background_on = enabled
        self.background_box.set(enabled)

    def _toggle_background(self) -> None:
        from tkinter import messagebox

        from pcdoctor import autostart

        try:
            if self.background_on:
                autostart.disable()
            else:
                if not messagebox.askyesno(
                    self.t("app.background.confirm_title"),
                    self.t("app.background.confirm"),
                    parent=self.root,
                ):
                    return
                autostart.enable()
        except Exception as e:
            log.exception("Автозапуск не переключён")
            messagebox.showerror(TITLE, self.t("app.background.failed", e=e), parent=self.root)
        self._start_background_check()

    # ----- закрытие и ошибки -----

    def _tk_error(self, exc, value, tb) -> None:
        log.error("Ошибка в окне", exc_info=(exc, value, tb))

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.live.stop()
        if self.tray:
            self.tray.stop()
        if self.observer:
            self.observer.stop()
        try:
            self.history.close()
        finally:
            self.root.destroy()


class _OkLine(Box):
    def __init__(self, master, pal, fonts, scale, text: str, level: str | None = None):
        super().__init__(master, pal, fonts, scale)
        self.line, self.level = text, level

    def draw(self, w: int) -> float:
        pad = self.px(20)
        x = pad
        if self.level:
            r = self.px(5)
            self.create_oval(
                pad,
                pad + self.px(5),
                pad + 2 * r,
                pad + self.px(5) + 2 * r,
                fill=self.pal.level(self.level),
                outline="",
            )
            x = pad + 2 * r + self.px(12)
        return self.text(
            x, pad, self.line, self.fonts.body(10), fill=self.pal.text, width=w - x - pad
        )


class _Observer:
    """Фоновое наблюдение в этом же процессе, если оно не запущено автозапуском."""

    def __init__(self, db_path: Path | None) -> None:
        from pcdoctor.config import app_dir
        from pcdoctor.runner import SingleInstance

        self.stop_event = threading.Event()
        self.lock = None
        self.thread = None
        if db_path is not None:
            return
        try:
            self.lock = SingleInstance(app_dir() / "run.lock")
        except OSError:
            log.info("Наблюдение уже работает отдельно — окно показывает его данные")
            return
        self.thread = threading.Thread(target=self._run, name="observer", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        from pcdoctor.runner import Runner

        try:
            runner = Runner(out=lambda text: log.info(text.strip()))
        except Exception:
            log.exception("Фоновое наблюдение не запустилось")
            return
        try:
            runner.loop(self.stop_event)
        finally:
            runner.close()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)
        if self.lock is not None:
            self.lock.release()


# ---------- фоновые задачи (держат только очередь, не окно) ----------


def _report_worker(lang: str, calls: queue.Queue) -> None:
    from pcdoctor.clipboard import ClipboardError, copy_text
    from pcdoctor.report import collect_report_data, render

    text, ok, err = None, False, None
    try:
        text = render(collect_report_data(lang))
        try:
            copy_text(text)
            ok = True
        except ClipboardError as e:
            err = str(e)
    except Exception as e:
        log.exception("Отчёт для ИИ не собран")
        err = str(e)
    calls.put(("_report_done", (text, ok, err)))


def _background_worker(calls: queue.Queue) -> None:
    from pcdoctor import autostart

    try:
        enabled = autostart.is_enabled()
    except Exception:
        log.exception("Не удалось узнать состояние автозапуска")
        enabled = None
    calls.put(("_background_known", (enabled,)))


# ---------- вспомогательное ----------


def _families(root: tk.Tk) -> list[str]:
    import tkinter.font as tkfont

    return list(tkfont.families(root))


def _hwnd(root: tk.Tk) -> int:
    import ctypes

    return ctypes.windll.user32.GetParent(root.winfo_id())


def _asset(name: str) -> Path | None:
    path = resources.files("pcdoctor") / "assets" / name
    return Path(str(path)) if path.is_file() else None


def icon_path() -> Path | None:
    return _asset("pcdoctor.ico")


def _set_icon(root: tk.Tk) -> None:
    path = icon_path()
    if path:
        try:
            root.iconbitmap(default=str(path))
        except tk.TclError:
            log.debug("Значок не установлен", exc_info=True)


def _short_gpu(name: str) -> str:
    for junk in ("(R)", "(TM)", "(tm)", "NVIDIA ", "GeForce ", "Graphics", "GPU", "Laptop"):
        name = name.replace(junk, "")
    return " ".join(name.split())[:28] or "GPU"


def _short_disk(name: str) -> str:
    return name if len(name) <= 22 else name[:21] + "…"
