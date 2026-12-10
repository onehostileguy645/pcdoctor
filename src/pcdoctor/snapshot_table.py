"""Печать снимка простой текстовой таблицей на русском."""

from __future__ import annotations

from pcdoctor.snapshot import Snapshot

NO_DATA = "нет данных"
HEALTH_RU = {
    "Healthy": "в порядке",
    "Warning": "есть предупреждения",
    "Unhealthy": "неисправен — сохраните важные файлы",
    "Unknown": "неизвестно",
}
LOW_FREE_PERCENT = 10
LONG_UPTIME_DAYS = 3


def _n(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _gb(mb: float) -> str:
    return f"{_n(mb / 1024)} ГБ"


def _uptime(seconds: float) -> str:
    minutes = int(seconds // 60)
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = []
    if days:
        parts.append(f"{days} дн.")
    if days or hours:
        parts.append(f"{hours} ч")
    parts.append(f"{minutes} мин")
    return " ".join(parts)


def rows(snap: Snapshot) -> list[tuple[str, str, str]]:
    """Строки таблицы: (раздел или показатель, значение, пояснение)."""
    notes = snap.notes
    out: list[tuple[str, str, str]] = []

    def section(title: str) -> None:
        out.append((title, "", ""))

    def row(label: str, value: str | None, note: str = "", key: str | None = None) -> None:
        if value is None:
            value, note = NO_DATA, notes.get(key or "", note) or note
        out.append(("  " + label, value, note))

    section("ПРОЦЕССОР")
    total = snap.cpu_total
    row("Загрузка", f"{_n(total, 0)} %" if total is not None else None, key="cpu_per_core")
    if snap.cpu_per_core:
        row("По ядрам, %", " ".join(_n(v, 0) for v in snap.cpu_per_core))
    row(
        "Температура процессора",
        f"{_n(snap.cpu_temp_c)} °C" if snap.cpu_temp_c is not None else None,
        key="cpu_temp_c",
    )
    row(
        "Температура в корпусе",
        f"{_n(snap.board_temp_c)} °C" if snap.board_temp_c is not None else None,
        "примерно: датчик на плате, а не в процессоре",
        key="board_temp_c",
    )

    section("ПАМЯТЬ")
    m = snap.memory
    if m:
        row(
            "Оперативная память",
            f"занято {_n(m.ram_used_gb)} из {_n(m.ram_total_gb)} ГБ ({_n(m.ram_percent, 0)} %)",
            "память для запущенных программ",
        )
        row(
            "Подкачка",
            f"занято {_n(m.swap_used_gb)} из {_n(m.swap_total_gb)} ГБ ({_n(m.swap_percent, 0)} %)",
            "запас памяти на диске, когда не хватает оперативной",
        )
    else:
        row("Оперативная память", None, key="memory")

    section("МЕСТО НА ДИСКАХ")
    if snap.disks:
        for d in snap.disks:
            free_percent = 100 - d.used_percent
            row(
                f"Диск {d.mount}",
                f"свободно {_n(d.free_gb)} из {_n(d.total_gb)} ГБ",
                "мало места — удалите ненужные файлы" if free_percent < LOW_FREE_PERCENT else "",
            )
    else:
        row("Диски", None, key="disks")

    section("СОСТОЯНИЕ ДИСКОВ (SMART — самопроверка диска)")
    if snap.disk_health:
        for h in snap.disk_health:
            details = []
            if h.temperature_c is not None:
                details.append(f"{_n(h.temperature_c, 0)} °C")
            if h.wear_percent is not None:
                details.append(f"износ {_n(h.wear_percent, 0)} %")
            if h.power_on_hours is not None:
                details.append(f"проработал {h.power_on_hours} ч")
            if h.read_errors:
                details.append(f"ошибок чтения {h.read_errors}")
            status = HEALTH_RU.get(h.health or "", h.health or NO_DATA)
            note = ", ".join(details)
            if h.note:
                note = f"{note}; {h.note}" if note else h.note
            row(h.name, status, note)
    else:
        row("Диски", None, key="disk_health")

    section("ВИДЕОКАРТА")
    if snap.gpus:
        for g in snap.gpus:
            if g.asleep:
                row(g.name, "спит", g.note or "")
                continue
            parts = []
            if g.load_percent is not None:
                parts.append(f"загрузка {_n(g.load_percent, 0)} %")
            if g.vram_used_mb is not None and g.vram_total_mb and g.vram_total_mb >= 512:
                parts.append(f"видеопамять {_gb(g.vram_used_mb)} из {_gb(g.vram_total_mb)}")
            elif g.shared_used_mb is not None:
                parts.append(f"берёт {_gb(g.shared_used_mb)} из оперативной памяти")
            if g.temperature_c is not None:
                parts.append(f"{_n(g.temperature_c, 0)} °C")
            note = g.note or ""
            if g.temperature_c is None and not note:
                note = "температура: " + notes.get("gpu_temp", NO_DATA)
            row(g.name, ", ".join(parts) or NO_DATA, note)
    else:
        row("Видеокарта", None, key="gpus")

    section("ВРЕМЯ РАБОТЫ")
    up = snap.uptime_seconds
    note = ""
    if up is not None and up >= LONG_UPTIME_DAYS * 86400:
        note = "давно без перезагрузки: нажмите Пуск → Перезагрузка (просто выключение не поможет)"
    row("Без перезагрузки", _uptime(up) if up is not None else None, note, key="uptime_seconds")
    return out


def render(snap: Snapshot) -> str:
    table = rows(snap)
    data = [r for r in table if r[1] or r[2]]
    w1 = max(len(r[0]) for r in data)
    w2 = max(len(r[1]) for r in data)
    lines = [f"Снимок компьютера — {snap.taken_at:%d.%m.%Y %H:%M}"]
    for label, value, note in table:
        if not value and not note:
            lines.append("")
            lines.append(label)
            continue
        line = f"{label:<{w1}}  {value:<{w2}}"
        if note:
            line += f"  {note}"
        lines.append(line.rstrip())
    return "\n".join(lines)
