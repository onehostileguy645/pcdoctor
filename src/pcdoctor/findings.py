"""Движок находок: смотрит историю и последние проверки, выдаёт находки с советами.

Только чтение: программа ничего не исправляет сама, а подсказывает, что проверить.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean
from typing import Protocol

from pcdoctor import metrics as m
from pcdoctor.events import APP_CRASH, BSOD, DISK, GPU_TDR, UNEXPECTED, WHEA, EventsReport
from pcdoctor.rules_config import RulesConfig
from pcdoctor.sources.base import DiskHealth

YELLOW = "yellow"
RED = "red"
SEVERITY_RU = {YELLOW: "ЖЁЛТЫЙ", RED: "КРАСНЫЙ"}


@dataclass
class Finding:
    rule_id: str  # уникален для объекта: «disk_free:C:»
    severity: str
    title: str
    explanation: str
    check_first: list[str]
    evidence: str = ""


@dataclass
class Context:
    """То, что известно помимо истории замеров."""

    tjmax: float | None = None
    tjmax_source: str | None = None
    gpu_limits: dict[str, float] = field(default_factory=dict)  # slug -> макс. рабочая, °C
    gpu_names: dict[str, str] = field(default_factory=dict)  # slug -> название
    system_drive: str = "C:"
    form: str | None = None  # "laptop", "desktop" или None — от этого зависят советы
    uptime_days: float | None = None
    disk_health: list[DiskHealth] | None = None
    events: EventsReport | None = None


class HistoryView(Protocol):
    def window(self, metric: str, since_ts: float) -> list[float]: ...
    def latest(self, metric: str) -> float | None: ...
    def metrics(self, prefix: str, since_ts: float) -> list[str]: ...


def _n(value: float) -> str:
    return f"{value:.0f}"


def evaluate(h: HistoryView, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    found: list[Finding] = []
    for rule in (
        _cpu_temp,
        _throttling,
        _gpu_temp,
        _ram,
        _disk_free,
        _disk_health,
        _uptime,
        _events,
    ):
        found.extend(rule(h, ctx, cfg, now))
    return sorted(found, key=lambda f: (f.severity != RED, f.rule_id))


# ---------- Температура процессора ----------

LAPTOP_COOLING = [
    "Поставьте ноутбук на твёрдую ровную поверхность: не на кровать, одеяло или колени",
    "Проверьте, что отверстия для воздуха (снизу и по бокам) ничем не закрыты",
    "Если это повторяется, отнесите ноутбук в сервис на чистку от пыли",
]
DESKTOP_COOLING = [
    "Проверьте, что системный блок не стоит вплотную к стене, батарее отопления "
    "или в закрытой тумбе: ему нужен воздух",
    "Послушайте, крутятся ли вентиляторы (тихий шум из корпуса — это нормально)",
    "Если это повторяется, отнесите системный блок в сервис на чистку от пыли",
]
ANY_COOLING = [
    "Проверьте, что отверстия для воздуха на корпусе компьютера ничем не закрыты",
    "Не ставьте компьютер на мягкое и рядом с батареей отопления",
    "Если это повторяется, отнесите компьютер в сервис на чистку от пыли",
]


def cooling_checks(ctx: Context) -> list[str]:
    """Советы по охлаждению: для ноутбука и системного блока они разные."""
    if ctx.form == "laptop":
        return LAPTOP_COOLING
    if ctx.form == "desktop":
        return DESKTOP_COOLING
    return ANY_COOLING


def _device(ctx: Context) -> str:
    return "ноутбуку" if ctx.form == "laptop" else "компьютеру"


def power_checks(ctx: Context) -> list[str]:
    if ctx.form == "laptop":
        return [
            "Проверьте зарядное устройство и розетку",
            "Вспомните, не садилась ли батарея до нуля",
        ]
    if ctx.form == "desktop":
        return [
            "Проверьте, что вилка плотно сидит в розетке, а удлинитель или сетевой фильтр "
            "не выключается",
            "Вспомните, не моргал ли свет в доме",
        ]
    return [
        "Проверьте питание: розетку, удлинитель, зарядное устройство",
        "Вспомните, не моргал ли свет и не садилась ли батарея",
    ]


def _cpu_temp(h, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    if ctx.tjmax is None:
        return []  # предел неизвестен — не гадаем, остаётся правило о троттлинге
    since = now - cfg.get("cpu_temp", "window_minutes") * 60
    temps = h.window(m.CPU_TEMP, since)
    loads = h.window(m.CPU_LOAD, now - cfg.get("idle", "window_minutes") * 60)
    if len(temps) < cfg.get("cpu_temp", "min_samples") or not loads:
        return []
    tj = ctx.tjmax
    idle = mean(loads) < cfg.get("idle", "cpu_load_below")
    evidence = (
        f"температура за {_n(cfg.get('cpu_temp', 'window_minutes'))} мин: "
        f"{_n(min(temps))}–{_n(max(temps))} °C, загрузка в среднем {_n(mean(loads))} %, "
        f"предел {_n(tj)} °C ({ctx.tjmax_source or 'спецификация'})"
    )
    if idle:
        avg = mean(temps)
        severity = None
        if avg >= tj - cfg.get("cpu_temp", "idle_red_margin"):
            severity = RED
        elif avg >= tj - cfg.get("cpu_temp", "idle_yellow_margin"):
            severity = YELLOW
        if severity:
            return [
                Finding(
                    "cpu_temp_idle",
                    severity,
                    "Процессор горячий, хотя компьютер почти ничего не делает",
                    f"Процессор нагрет до {_n(avg)} °C при загрузке около {_n(mean(loads))} %. "
                    f"Его предел — {_n(tj)} °C. Без нагрузки он должен быть заметно холоднее: "
                    "похоже, охлаждение не справляется или что-то работает в фоне.",
                    [
                        "Откройте Диспетчер задач (Ctrl+Shift+Esc) и посмотрите, "
                        "какая программа занимает процессор",
                        *cooling_checks(ctx),
                    ],
                    evidence,
                )
            ]
        return []
    if min(temps) >= tj - cfg.get("cpu_temp", "load_yellow_margin"):
        return [
            Finding(
                "cpu_temp_load",
                YELLOW,
                "Под нагрузкой процессор работает у предела температуры",
                f"Пока компьютер занят работой, процессор держится у {_n(min(temps))}–"
                f"{_n(max(temps))} °C при пределе {_n(tj)} °C. Это не поломка: у предела "
                "процессор сам снижает скорость. Но запаса по охлаждению почти нет.",
                cooling_checks(ctx),
                evidence,
            )
        ]
    return []


def _throttling(h, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    window = cfg.get("throttling", "window_minutes")
    values = h.window(m.PASSIVE_LIMIT, now - window * 60)
    limited = [v for v in values if v < 100]
    if not limited:
        return []
    severity = RED if len(limited) >= cfg.get("throttling", "red_minutes") else None
    if severity is None and len(limited) >= cfg.get("throttling", "yellow_minutes"):
        severity = YELLOW
    if severity is None:
        return []
    return [
        Finding(
            "throttling",
            severity,
            "Компьютер замедляется из-за перегрева",
            f"За последние {_n(window)} мин Windows {len(limited)} раз ограничивала скорость "
            f"работы, чтобы снизить нагрев (до {_n(min(limited))} % от обычной). "
            "Поэтому программы и игры могут тормозить.",
            cooling_checks(ctx),
            f"счётчик «% Passive Limit» опускался до {_n(min(limited))} % "
            f"в {len(limited)} замерах из {len(values)}",
        )
    ]


# ---------- Видеокарта ----------


def _gpu_temp(h, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    found = []
    since = now - cfg.get("gpu_temp", "window_minutes") * 60
    for gpu_slug, limit in ctx.gpu_limits.items():
        temps = h.window(m.gpu(gpu_slug, "temp"), since)
        if len(temps) < cfg.get("gpu_temp", "min_samples"):
            continue
        low = min(temps)
        severity = None
        if low >= limit - cfg.get("gpu_temp", "red_margin"):
            severity = RED
        elif low >= limit - cfg.get("gpu_temp", "yellow_margin"):
            severity = YELLOW
        if severity is None:
            continue
        name = ctx.gpu_names.get(gpu_slug, "Видеокарта")
        found.append(
            Finding(
                f"gpu_temp:{gpu_slug}",
                severity,
                "Видеокарта работает у предела температуры",
                f"{name} держится у {_n(low)}–{_n(max(temps))} °C, а её предел по данным самой "
                f"видеокарты — {_n(limit)} °C. Выше этого она снижает скорость, "
                "игры начинают тормозить.",
                [
                    "Закройте игру или программу, которая нагружает видеокарту, и дайте "
                    f"{_device(ctx)} остыть",
                    *cooling_checks(ctx),
                ],
                f"температура за окно {_n(low)}–{_n(max(temps))} °C, предел {_n(limit)} °C (NVML)",
            )
        )
    return found


# ---------- Память и диски ----------


def _ram(h, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    window = cfg.get("ram", "window_minutes")
    values = h.window(m.RAM, now - window * 60)
    if len(values) < cfg.get("ram", "min_samples"):
        return []
    avg = mean(values)
    severity = RED if avg >= cfg.get("ram", "red_percent") else None
    if severity is None and avg >= cfg.get("ram", "yellow_percent"):
        severity = YELLOW
    if severity is None:
        return []
    return [
        Finding(
            "ram",
            severity,
            "Не хватает оперативной памяти",
            f"Последние {_n(window)} мин память занята в среднем на {_n(avg)} %. "
            "Когда её не хватает, Windows переносит данные на диск, и всё начинает тормозить.",
            [
                "Закройте ненужные программы и вкладки браузера",
                "В Диспетчере задач (Ctrl+Shift+Esc) на вкладке «Процессы» отсортируйте "
                "по столбцу «Память» и посмотрите, кто занимает больше всего",
                "Перезагрузите компьютер",
            ],
            f"средняя занятость за {_n(window)} мин: {_n(avg)} %",
        )
    ]


def _disk_free(h, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    found = []
    for metric in h.metrics(m.DISK_PREFIX, now - 3600):
        parts = m.split(metric)
        if not parts or parts[2] != "free_percent":
            continue
        mount = parts[1]
        percent = h.latest(metric)
        free_gb = h.latest(m.disk(mount, "free_gb"))
        if percent is None:
            continue
        is_system = mount.upper() == ctx.system_drive.upper()
        gb = free_gb if is_system else None

        def below(p_key: str, gb_key: str, percent=percent, gb=gb) -> bool:
            return percent < cfg.get("disk_free", p_key) or (
                gb is not None and gb < cfg.get("disk_free", gb_key)
            )

        severity = RED if below("red_percent", "red_gb") else None
        if severity is None and below("yellow_percent", "yellow_gb"):
            severity = YELLOW
        if severity is None:
            continue
        free_text = f"{free_gb:.1f}".replace(".", ",") + " ГБ" if free_gb is not None else ""
        found.append(
            Finding(
                f"disk_free:{mount}",
                severity,
                f"Мало места на диске {mount}",
                f"На диске {mount} свободно {free_text} ({_n(percent)} %). "
                + (
                    "Это системный диск: без свободного места Windows не может обновиться, "
                    "а компьютер начинает тормозить."
                    if is_system
                    else "Скоро некуда будет сохранять файлы."
                ),
                [
                    "Очистите корзину",
                    "Удалите ненужное из папки «Загрузки»",
                    "Пуск → Параметры → Система → Память: там Windows покажет, что занимает "
                    "место, и предложит удалить временные файлы",
                ],
                f"свободно {_n(percent)} %" + (f", {free_text}" if free_text else ""),
            )
        )
    return found


HEALTH_SEVERITY = {"Warning": YELLOW, "Unhealthy": RED}
BACKUP = "Сделайте копию важных файлов (фото, документы) на флешку или в облако"


def _disk_health(h, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    found = []
    for d in ctx.disk_health or []:
        severity = HEALTH_SEVERITY.get(d.health or "")
        if severity:
            found.append(
                Finding(
                    f"disk_health:{d.name}",
                    severity,
                    f"Windows считает, что с диском {d.name} что-то не так",
                    "Диск сам сообщил о проблеме. Данные на нём могут оказаться под угрозой.",
                    [BACKUP, "Покажите компьютер мастеру: диск может понадобиться заменить"],
                    f"состояние диска по данным Windows: {d.health}",
                )
            )
        if d.wear_percent is not None:
            severity = RED if d.wear_percent >= cfg.get("disk_health", "wear_red") else None
            if severity is None and d.wear_percent >= cfg.get("disk_health", "wear_yellow"):
                severity = YELLOW
            if severity:
                found.append(
                    Finding(
                        f"disk_wear:{d.name}",
                        severity,
                        f"Диск {d.name} сильно изношен",
                        f"Диск израсходовал {_n(d.wear_percent)} % своего расчётного ресурса. "
                        "При 100 % он может начать терять данные.",
                        [BACKUP, "Планируйте замену диска"],
                        f"износ {_n(d.wear_percent)} % по данным диска",
                    )
                )
        if d.temperature_c and d.temperature_max_c:
            margin = cfg.get("disk_health", "temp_yellow_margin")
            if d.temperature_c >= d.temperature_max_c - margin:
                found.append(
                    Finding(
                        f"disk_temp:{d.name}",
                        RED if d.temperature_c >= d.temperature_max_c else YELLOW,
                        f"Диск {d.name} перегревается",
                        f"Температура диска {_n(d.temperature_c)} °C, предел по его данным — "
                        f"{_n(d.temperature_max_c)} °C.",
                        cooling_checks(ctx),
                        f"{_n(d.temperature_c)} °C из {_n(d.temperature_max_c)} °C",
                    )
                )
        if d.read_errors:
            found.append(
                Finding(
                    f"disk_errors:{d.name}",
                    YELLOW,
                    f"Диск {d.name} не смог прочитать часть данных",
                    f"Диск сообщил о {d.read_errors} неисправимых ошибках чтения. "
                    "Это бывает перед поломкой диска.",
                    [BACKUP, "Покажите компьютер мастеру"],
                    f"неисправимых ошибок чтения: {d.read_errors}",
                )
            )
    return found


def _uptime(h, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    days = ctx.uptime_days
    if days is None or days < cfg.get("uptime", "yellow_days"):
        return []
    return [
        Finding(
            "uptime",
            YELLOW,
            "Компьютер давно не перезагружался",
            f"Компьютер работает без перезагрузки {_n(days)} дн. Обычное выключение при "
            "включённом «Быстром запуске» Windows не считается перезагрузкой. Из-за этого "
            "копятся мелкие сбои и не ставятся обновления.",
            ["Нажмите Пуск → Выключение → Перезагрузка"],
            f"без перезагрузки {_n(days)} дн.",
        )
    ]


# ---------- События ----------


def _events(h, ctx: Context, cfg: RulesConfig, now: float) -> list[Finding]:
    report = ctx.events
    if report is None or report.error:
        return []
    by_cat: dict[str, list] = {}
    for g in report.groups:
        by_cat.setdefault(g.category, []).append(g)

    def total(cat: str) -> int:
        return sum(g.count for g in by_cat.get(cat, []))

    found = []
    period = f"за {report.days} дн."
    if n := total(BSOD):
        codes = ", ".join(g.subject for g in by_cat[BSOD])
        found.append(
            Finding(
                "events:bsod",
                RED,
                "Были синие экраны",
                f"{period.capitalize()} Windows {n} раз аварийно останавливалась. "
                "Обычно причина в драйвере или неисправном оборудовании.",
                [
                    "Вспомните, что устанавливали перед первым сбоем (программу, драйвер, "
                    "обновление)",
                    "Обновите Windows и драйверы через Центр обновления",
                    "Если сбои повторяются — покажите компьютер мастеру, назовите код ошибки",
                ],
                codes,
            )
        )
    if n := total(UNEXPECTED):
        found.append(
            Finding(
                "events:unexpected",
                RED if n >= cfg.get("events", "unexpected_red") else YELLOW,
                "Компьютер выключался сам",
                f"{period.capitalize()} компьютер {n} раз выключился или перезагрузился "
                "без команды: пропадало питание, он зависал или был синий экран.",
                [
                    *power_checks(ctx),
                    *cooling_checks(ctx)[:1],
                ],
                f"неожиданных выключений: {n}",
            )
        )
    whea = by_cat.get(WHEA, [])
    fatal = sum(g.count for g in whea if g.subject.startswith("неустранимая"))
    corrected = sum(g.count for g in whea if g.subject.startswith("исправленная"))
    per_day = corrected / max(report.days, 1)
    if fatal or per_day >= cfg.get("events", "whea_corrected_yellow_per_day"):
        found.append(
            Finding(
                "events:whea",
                RED if fatal else YELLOW,
                "Оборудование сообщает об ошибках",
                "Процессор, память или их соединения сообщили об аппаратных ошибках "
                + ("— в том числе о неустранимых." if fatal else "— пока исправленных."),
                ["Покажите компьютер мастеру: нужна проверка памяти и процессора"],
                f"неустранимых: {fatal}, исправленных: {corrected}",
            )
        )
    if n := total(GPU_TDR):
        found.append(
            Finding(
                "events:gpu",
                RED if n >= cfg.get("events", "tdr_red") else YELLOW,
                "Видеокарта переставала отвечать",
                f"{period.capitalize()} Windows {n} раз перезапускала драйвер видеокарты: "
                "экран мигал или гас на пару секунд.",
                [
                    "Обновите драйвер видеокарты с сайта производителя "
                    + ("ноутбука" if ctx.form == "laptop" else "видеокарты"),
                    *cooling_checks(ctx)[:1],
                ],
                f"сбоев видеокарты: {n}",
            )
        )
    disk_groups = by_cat.get(DISK, [])
    if disk_groups:
        serious = any("файловая система" in g.subject or "chkdsk" in g.subject for g in disk_groups)
        found.append(
            Finding(
                "events:disk",
                RED if serious else YELLOW,
                "Были ошибки диска",
                "Диск не смог прочитать или записать данные"
                + (", а Windows нашла повреждения в файлах." if serious else "."),
                [BACKUP, "Если ошибки повторяются — покажите компьютер мастеру"],
                "; ".join(f"{g.subject}: {g.count}" for g in disk_groups),
            )
        )
    for g in by_cat.get(APP_CRASH, []):
        if g.count >= cfg.get("events", "app_crash_yellow"):
            app = g.subject.split(" — ")[0]
            found.append(
                Finding(
                    f"events:app:{app}",
                    YELLOW,
                    f"Программа {app} часто падает",
                    f"{period.capitalize()} она закрывалась с ошибкой или зависала {g.count} раз.",
                    ["Обновите эту программу", "Если не поможет — переустановите её"],
                    f"{g.subject}: {g.count}",
                )
            )
    return found
