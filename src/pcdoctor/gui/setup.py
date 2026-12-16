"""Окна «Установить pcdoctor» и «Удалить pcdoctor»: две галочки и одна кнопка."""

from __future__ import annotations

import logging
import subprocess
import threading
import tkinter as tk

from pcdoctor import i18n, install, settings
from pcdoctor.gui import theme
from pcdoctor.gui.widgets import Button, same_width
from pcdoctor.gui.window import _hwnd, _set_icon

log = logging.getLogger(__name__)


def _texts(lang: str) -> dict:
    return i18n.load(lang)["setup"]


class _Dialog:
    def __init__(self, title: str) -> None:
        theme.make_dpi_aware()
        theme.set_app_id()
        self.root = tk.Tk()
        self.root.title(title)
        self.pal = theme.current_palette()
        self.fonts = theme.make_fonts(set(_families(self.root)))
        self.s = self.root.winfo_fpixels("1i") / 96
        self.root.configure(bg=self.pal.bg)
        self.root.resizable(False, False)
        _set_icon(self.root)
        self.root.update_idletasks()
        try:
            theme.style_title_bar(_hwnd(self.root), self.pal.dark)
        except Exception:
            pass
        self.frame = tk.Frame(self.root, bg=self.pal.bg)
        self.frame.pack(fill="both", expand=True, padx=self.px(32), pady=self.px(28))

    def px(self, v: float) -> int:
        return round(v * self.s)

    def label(self, text: str, font, fg=None, **pack) -> tk.Label:
        lab = tk.Label(
            self.frame,
            text=text,
            font=font,
            bg=self.pal.bg,
            fg=fg or self.pal.text,
            justify="left",
            anchor="w",
            wraplength=self.px(440),
        )
        lab.pack(anchor="w", **pack)
        return lab

    def check(self, text: str, value: bool, hint: str = "") -> tk.BooleanVar:
        var = tk.BooleanVar(value=value)
        box = tk.Checkbutton(
            self.frame,
            text=text,
            variable=var,
            font=self.fonts.body(10),
            bg=self.pal.bg,
            fg=self.pal.text,
            activebackground=self.pal.bg,
            activeforeground=self.pal.text,
            selectcolor=self.pal.surface,
            anchor="w",
            cursor="hand2",
        )
        box.pack(anchor="w", pady=(self.px(6), 0))
        if hint:
            self.label(hint, self.fonts.small(9), self.pal.muted, padx=(self.px(26), 0))
        return var

    def center(self) -> None:
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        x = (self.root.winfo_screenwidth() - w) // 2
        y = (self.root.winfo_screenheight() - h) // 3
        self.root.geometry(f"+{x}+{y}")


def run_setup() -> int:
    d = _Dialog("pcdoctor")
    if i18n.language_chosen():
        _setup_form(d, i18n.current_language())
    else:
        _language_step(d, lambda lang: _setup_form(d, lang))
    d.center()
    d.root.mainloop()
    install.cleanup_temp_source()
    return 0


def _language_step(d: _Dialog, then) -> None:
    """Сначала язык — крупно и на трёх языках сразу."""
    f, p = d.fonts, d.pal
    d.label("pcdoctor", f.title(20), pady=(0, d.px(6)))
    d.label(i18n.CHOOSE, f.body(11), p.muted)
    row = tk.Frame(d.frame, bg=p.bg)
    row.pack(fill="x", pady=(d.px(20), d.px(4)))

    def pick(lang: str) -> None:
        settings.put("lang", lang)
        for w in d.frame.winfo_children():
            w.destroy()
        then(lang)
        d.center()

    buttons = []
    for i, code in enumerate(i18n.PICK_ORDER):
        btn = Button(row, p, f, d.s, i18n.NAMES[code], lambda code=code: pick(code), primary=True)
        btn.grid(row=i // 3, column=i % 3, padx=(0, d.px(10)), pady=d.px(4))
        buttons.append(btn)
    same_width(buttons)


def _setup_form(d: _Dialog, lang: str) -> None:
    text = _texts(lang)
    d.root.title(text["title"])
    f, p = d.fonts, d.pal
    d.label(text["head"], f.title(18), pady=(0, d.px(10)))
    d.label(text["body"], f.body(10), p.muted)
    if install.is_installed() and not install.running_from_install():
        d.label(text["update"], f.small(9), p.warn, pady=(d.px(8), 0))
    tk.Frame(d.frame, bg=p.bg, height=d.px(12)).pack()
    desktop = d.check(text["desktop"], True)
    autostart = d.check(text["autostart"], False, text["autostart_hint"])
    status = d.label("", f.small(9), p.muted, pady=(d.px(14), 0))
    row = tk.Frame(d.frame, bg=p.bg)
    row.pack(fill="x", pady=(d.px(16), 0))
    result: dict = {}

    def finish() -> None:
        if "error" in result:
            status.configure(text=text["failed"].format(e=result["error"]), fg=p.crit)
            button.set_text(text["install"])
            return
        for w in d.frame.winfo_children():
            w.destroy()
        d.label(text["done_head"], f.title(18), pady=(0, d.px(10)))
        where = text["done_desktop"] if desktop.get() else ""
        d.label(text["done_body"].format(desktop=where), f.body(10), p.muted)
        done_row = tk.Frame(d.frame, bg=p.bg)
        done_row.pack(fill="x", pady=(d.px(20), 0))

        def open_app() -> None:
            subprocess.Popen(
                [str(result["python"]), "-m", "pcdoctor"],
                cwd=str(install.install_dir()),
                creationflags=install.DETACHED_PROCESS,
                close_fds=True,
            )
            d.root.destroy()

        Button(done_row, p, f, d.s, text["open"], open_app, primary=True).pack(side="right")
        d.center()

    def worker(opts: install.Options) -> None:
        def progress(step: str) -> None:
            key = "autostart_step" if step == "autostart" else step
            d.root.after(0, lambda: status.configure(text=text[key]))

        try:
            result["python"] = install.install(opts, progress)
        except Exception as e:
            log.exception("Установка не удалась")
            result["error"] = str(e)
        d.root.after(0, finish)

    def start() -> None:
        button.set_text(text["copy"], enabled=False)
        opts = install.Options(desktop=desktop.get(), autostart=autostart.get())
        threading.Thread(target=worker, args=(opts,), daemon=True).start()

    button = Button(row, p, f, d.s, text["install"], start, primary=True)
    button.pack(side="right")


def run_uninstall() -> int:
    TEXT = _texts(i18n.current_language())  # noqa: N806 — как раньше, словарь текстов
    d = _Dialog(TEXT["u_title"])
    f, p = d.fonts, d.pal
    d.label(TEXT["u_head"], f.title(18), pady=(0, d.px(10)))
    d.label(TEXT["u_body"], f.body(10), p.muted)
    data = d.check(TEXT["u_data"], False)
    row = tk.Frame(d.frame, bg=p.bg)
    row.pack(fill="x", pady=(d.px(20), 0))

    def go() -> None:
        try:
            install.uninstall(remove_data=data.get())
        except Exception as e:
            log.exception("Удаление не удалось")
            d.label(str(e), f.small(9), p.crit)
            return
        for w in d.frame.winfo_children():
            w.destroy()
        d.label(TEXT["u_done"], f.body(10))
        d.root.after(4000, d.root.destroy)

    Button(row, p, f, d.s, TEXT["u_button"], go, primary=True).pack(side="right")
    d.center()
    d.root.mainloop()
    return 0


def _families(root: tk.Tk) -> list[str]:
    import tkinter.font as tkfont

    return list(tkfont.families(root))
