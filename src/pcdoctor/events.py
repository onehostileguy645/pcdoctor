"""Важные события из журналов Windows за последние дни.

Читаем через Get-WinEvent (PowerShell) одним запросом: только нужные источники и коды.
Категорию определяем по источнику и коду события, а не по тексту — текст зависит от языка Windows.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pcdoctor.powershell import PowerShellError, run_json
from pcdoctor.sanitize import clean

log = logging.getLogger(__name__)

# ---------- Категории ----------

UNEXPECTED = "unexpected_shutdown"
BSOD = "bsod"
WHEA = "whea"
GPU_TDR = "gpu_tdr"
DISK = "disk"
APP_CRASH = "app_crash"

CATEGORIES: dict[str, tuple[str, str]] = {
    UNEXPECTED: (
        "Неожиданные выключения и перезагрузки",
        "компьютер выключился или перезагрузился сам: пропало питание, он завис "
        "или случился синий экран",
    ),
    BSOD: (
        "Синие экраны",
        "Windows аварийно остановилась из-за серьёзной ошибки (обычно драйвер или "
        "оборудование) и перезагрузилась",
    ),
    WHEA: (
        "Аппаратные ошибки",
        "процессор, память или их соединения сообщили об ошибке железа. «Исправленная» — "
        "железо справилось само, но если их много, это ранний признак поломки",
    ),
    GPU_TDR: (
        "Сбои видеокарты",
        "видеокарта перестала отвечать, и Windows перезапустила её драйвер: экран мигнул "
        "или погас на пару секунд",
    ),
    DISK: (
        "Ошибки диска и файловой системы",
        "диск не смог прочитать или записать данные, либо повреждена структура файлов. "
        "Стоит сделать копию важных файлов",
    ),
    APP_CRASH: (
        "Сбои программ",
        "программа неожиданно закрылась или зависла, и Windows её закрыла",
    ),
}

# В этих категориях одно происшествие оставляет несколько записей (например, 41 и 6008
# при одной аварийной перезагрузке). Записи ближе этого интервала считаем одним случаем.
MERGE_CATEGORIES = {UNEXPECTED, BSOD, GPU_TDR}
MERGE_WINDOW = timedelta(minutes=5)

KERNEL_POWER = "Microsoft-Windows-Kernel-Power"
WER_SYSTEM = "Microsoft-Windows-WER-SystemErrorReporting"
WHEA_LOGGER = "Microsoft-Windows-WHEA-Logger"
WER_APP = "Windows Error Reporting"

WHEA_FATAL = {1: "оборудование", 18: "процессор", 20: "процессор (AMD)", 46: "память"}
WHEA_CORRECTED = {17: "шина PCI Express", 19: "процессор", 47: "память"}
DISK_EVENTS = {
    7: "сбойный участок на диске",
    11: "ошибка контроллера диска",
    51: "ошибка чтения или записи данных на диск",
    153: "диск ответил не сразу, операцию пришлось повторить",
}
TDR_CODES = {"141", "117"}  # VIDEO_ENGINE_TIMEOUT_DETECTED, VIDEO_TDR_TIMEOUT_DETECTED
_STORAGE_DRIVER = re.compile(r"(?i)^(stor|iastor|nvme|secnvme|amd_?sata|amdsata)")
_HEX = re.compile(r"0x[0-9a-fA-F]+")
_HARDDISK = re.compile(r"(?i)\\Device\\Harddisk(\d+)")

UNEXPECTED_SUBJECT = "компьютер выключился неправильно"

# Почему компьютер выключился сам — по данным события 41 (Kernel-Power), которое Windows
# пишет при следующем включении. Строки — ключи для перевода (event_subjects в i18n).
SHUTDOWN_SUBJECTS = {
    "bluescreen": "выключился из-за синего экрана",
    "hardware": "выключился, после включения найдены ошибки железа",
    "power_button": "завис, и его выключили кнопкой питания",
    "sleep": "сбой при переходе в сон или выходе из него",
    "power_loss": "питание пропало внезапно",
}
TDR_SUBJECT = "видеокарта перестала отвечать, драйвер перезапущен"


# ---------- Чтение ----------


def build_query(days: int) -> str:
    ms = days * 86_400_000
    time = f"TimeCreated[timediff(@SystemTime) &lt;= {ms}]"

    def ids(*numbers: int) -> str:
        return "(" + " or ".join(f"EventID={n}" for n in numbers) + ")"

    def prov(name: str, cond: str) -> str:
        return f"(Provider[@Name='{name}'] and {cond})"

    system = " or ".join(
        [
            prov(KERNEL_POWER, "EventID=41"),
            prov("EventLog", "EventID=6008"),
            prov(WER_SYSTEM, "EventID=1001"),
            prov(WHEA_LOGGER, ids(*WHEA_FATAL, *WHEA_CORRECTED)),
            prov("Display", "EventID=4101"),
            prov("disk", ids(*DISK_EVENTS)),
            "EventID=129",  # источник зависит от драйвера контроллера, фильтруем в Python
            prov("Ntfs", "EventID=55"),
            # 98 пишется при каждом подключении тома; проблема — только ошибка/предупреждение
            prov("Microsoft-Windows-Ntfs", "EventID=98 and (Level=1 or Level=2 or Level=3)"),
        ]
    )
    app_sys = " or ".join(
        [
            prov("Application Error", "EventID=1000"),
            prov("Application Hang", "EventID=1002"),
            prov(WER_APP, "EventID=1001"),
        ]
    )
    not_live_kernel = "EventData[Data[@Name='EventName']!='LiveKernelEvent']"
    return (
        "<QueryList><Query Id='0'>"
        f"<Select Path='System'>*[System[{time} and ({system})]]</Select>"
        f"<Select Path='Application'>*[System[{time} and ({app_sys})]]</Select>"
        # Из отчётов WER нужны только LiveKernelEvent (сбои видеокарты), остальное — шум.
        f"<Suppress Path='Application'>*[System[Provider[@Name='{WER_APP}']] "
        f"and {not_live_kernel}]</Suppress>"
        "</Query></QueryList>"
    )


EVENTS_SCRIPT = r"""
$xml = @'
{query}
'@
try { $ev = @(Get-WinEvent -FilterXml $xml -MaxEvents 5000 -ErrorAction Stop) }
catch {
  if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') { $ev = @() } else { throw }
}
$out = foreach ($e in $ev) {
  $data = [ordered]@{}; $i = 0
  try {
    foreach ($d in ([xml]$e.ToXml()).Event.EventData.Data) {
      if ($d -is [string]) { $data["$i"] = $d }
      elseif ($d.Name) { $data[$d.Name] = "$($d.'#text')" }
      else { $data["$i"] = "$($d.'#text')" }
      $i++
    }
  } catch {}
  $msg = $null; try { $msg = $e.Message } catch {}
  [pscustomobject]@{
    Log = $e.LogName; Provider = $e.ProviderName; Id = $e.Id; Level = [int]$e.Level
    Time = $e.TimeCreated.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    Message = $msg; Data = $data
  }
}
ConvertTo-Json -InputObject @($out) -Depth 4 -Compress
"""


@dataclass
class RawEvent:
    log: str
    provider: str
    event_id: int
    level: int
    time: datetime
    message: str
    data: dict[str, str] = field(default_factory=dict)


def parse_raw(items: object) -> list[RawEvent]:
    events = []
    for item in items if isinstance(items, list) else []:
        try:
            data = item.get("Data") or {}
            events.append(
                RawEvent(
                    log=str(item.get("Log") or ""),
                    provider=str(item.get("Provider") or ""),
                    event_id=int(item["Id"]),
                    level=int(item.get("Level") or 0),
                    time=datetime.strptime(item["Time"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC),
                    message=str(item.get("Message") or ""),
                    data={str(k): str(v) for k, v in data.items()}
                    if isinstance(data, dict)
                    else {},
                )
            )
        except (KeyError, TypeError, ValueError):
            log.warning("Пропущено событие в непонятном формате: %r", str(item)[:200])
    return events


def read_events(days: int) -> list[RawEvent]:
    script = EVENTS_SCRIPT.replace("{query}", build_query(days))
    return parse_raw(run_json(script, timeout=120))


# ---------- Классификация ----------


@dataclass(frozen=True)
class Finding:
    category: str
    subject: str


def bugcheck_subject(code: int) -> str:
    return f"синий экран, код ошибки 0x{code:X}"


def _first_hex(ev: RawEvent) -> int | None:
    for text in [*ev.data.values(), ev.message]:
        m = _HEX.search(text or "")
        if m:
            return int(m.group(0), 16)
    return None


def _disk_suffix(ev: RawEvent) -> str:
    for text in [ev.message, *ev.data.values()]:
        m = _HARDDISK.search(text or "")
        if m:
            return f" (диск {m.group(1)})"
    return ""


def _num(data: dict[str, str], key: str) -> int:
    """Число из поля события: «0», «16», «0x0» → int; пусто или мусор → 0."""
    text = (data.get(key) or "").strip().lower()
    try:
        return int(text, 16) if text.startswith("0x") else int(text or 0)
    except ValueError:
        return 0


def _flag(data: dict[str, str], key: str) -> bool:
    """Логическое поле события: «true»/«false» (или 1/0)."""
    return (data.get(key) or "").strip().lower() in ("true", "1")


def shutdown_cause(data: dict[str, str]) -> str:
    """Почему компьютер выключился сам: ключ из SHUTDOWN_SUBJECTS.

    data — поля события 41 (Kernel-Power), все значения строками, например
    {"BugcheckCode": "0", "SleepInProgress": "6", "PowerButtonTimestamp": "0",
     "LongPowerButtonPressDetected": "false", "WHEABootErrorCount": "0"}.
    Поля бывают пустыми (старые Windows пишут не все) — _num и _flag это учитывают.
    """
    # Порядок важен: поля не исключают друг друга. Синий экран может случиться и во сне —
    # тогда код ошибки полезнее, чем «был сон». Ошибки железа при включении объясняют
    # выключение лучше, чем нажатие кнопки, которой человек «лечил» зависание.
    if _num(data, "BugcheckCode"):
        return "bluescreen"
    if _num(data, "WHEABootErrorCount"):
        return "hardware"
    if _flag(data, "LongPowerButtonPressDetected") or _num(data, "PowerButtonTimestamp"):
        return "power_button"
    if _num(data, "SleepInProgress") or _flag(data, "ConnectedStandbyInProgress"):
        return "sleep"
    return "power_loss"  # Windows не успела записать ничего — питание пропало мгновенно


def classify(ev: RawEvent) -> list[Finding]:
    p, i = ev.provider, ev.event_id
    if p == KERNEL_POWER and i == 41:
        cause = shutdown_cause(ev.data)
        found = [Finding(UNEXPECTED, SHUTDOWN_SUBJECTS.get(cause, UNEXPECTED_SUBJECT))]
        code = _num(ev.data, "BugcheckCode")  # в событии 41 код записан в десятичном виде
        if code:
            found.append(Finding(BSOD, bugcheck_subject(code)))
        return found
    if p == "EventLog" and i == 6008:
        return [Finding(UNEXPECTED, UNEXPECTED_SUBJECT)]
    if p == WER_SYSTEM and i == 1001:
        code = _first_hex(ev)
        return [Finding(BSOD, bugcheck_subject(code) if code else "синий экран")]
    if p == WHEA_LOGGER and i in WHEA_FATAL:
        return [Finding(WHEA, f"неустранимая ошибка: {WHEA_FATAL[i]}")]
    if p == WHEA_LOGGER and i in WHEA_CORRECTED:
        return [Finding(WHEA, f"исправленная ошибка: {WHEA_CORRECTED[i]}")]
    if p == "Display" and i == 4101:
        return [Finding(GPU_TDR, TDR_SUBJECT)]
    if p == WER_APP and i == 1001:
        if (
            ev.data.get("EventName") == "LiveKernelEvent"
            and ev.data.get("P1", "").lower() in TDR_CODES
        ):
            return [Finding(GPU_TDR, TDR_SUBJECT)]
        return []
    if p == "disk" and i in DISK_EVENTS:
        return [Finding(DISK, DISK_EVENTS[i] + _disk_suffix(ev))]
    if i == 129 and _STORAGE_DRIVER.match(p):
        return [Finding(DISK, "контроллер диска сброшен из-за зависания")]
    if p == "Ntfs" and i == 55:
        return [Finding(DISK, "повреждена файловая система")]
    if p == "Microsoft-Windows-Ntfs" and i == 98 and ev.level in (1, 2, 3):
        return [Finding(DISK, "том нужно проверить на ошибки (chkdsk)")]
    if p == "Application Error" and i == 1000:
        app = clean(ev.data.get("AppName") or ev.data.get("0") or "программа", max_len=60)
        return [Finding(APP_CRASH, f"{app} — закрылась с ошибкой")]
    if p == "Application Hang" and i == 1002:
        app = clean(ev.data.get("AppName") or ev.data.get("0") or "программа", max_len=60)
        return [Finding(APP_CRASH, f"{app} — зависла и была закрыта")]
    return []


# ---------- Группировка ----------


@dataclass
class EventGroup:
    category: str
    subject: str
    count: int
    first: datetime
    last: datetime
    sources: list[str]
    example: str


def _is_41(ev: RawEvent) -> bool:
    return ev.provider == KERNEL_POWER and ev.event_id == 41


def drop_duplicate_6008(events: list[RawEvent]) -> list[RawEvent]:
    """Одно выключение оставляет 41 (с причиной) и 6008 (без неё). Если рядом есть 41,
    6008 лишнее: иначе одно выключение посчиталось бы дважды под разными названиями."""
    times41 = [ev.time for ev in events if _is_41(ev)]
    return [
        ev
        for ev in events
        if not (
            ev.provider == "EventLog"
            and ev.event_id == 6008
            and any(abs(ev.time - t) <= MERGE_WINDOW for t in times41)
        )  # fmt: skip
    ]


def group_events(events: list[RawEvent]) -> list[EventGroup]:
    groups: dict[Finding, EventGroup] = {}
    for ev in sorted(drop_duplicate_6008(events), key=lambda e: e.time):
        for f in classify(ev):
            g = groups.get(f)
            source = f"{ev.provider} {ev.event_id}"
            if g is None:
                groups[f] = EventGroup(f.category, f.subject, 1, ev.time, ev.time, [source], "")
                g = groups[f]
            else:
                same_case = f.category in MERGE_CATEGORIES and ev.time - g.last <= MERGE_WINDOW
                if not same_case:
                    g.count += 1
                g.last = ev.time
                if source not in g.sources:
                    g.sources.append(source)
            if ev.message:
                g.example = clean(ev.message)
    order = list(CATEGORIES)
    return sorted(groups.values(), key=lambda g: (order.index(g.category), -g.count, g.subject))


# ---------- Файлы дампов ----------


@dataclass
class DumpInfo:
    count: int | None
    note: str | None = None


def count_dumps(paths: list[Path], since: datetime) -> DumpInfo:
    """Сколько файлов .dmp изменено после since. Папки без доступа — пометка, не ошибка."""
    count = 0
    denied = False
    ts = since.timestamp()
    for path in paths:
        try:
            if path.is_file():
                count += path.stat().st_mtime >= ts
                continue
            # os.walk не молчит про закрытые папки, в отличие от Path.rglob.
            for root, _dirs, files in os.walk(path, onerror=_raise):
                for name in files:
                    if name.lower().endswith(".dmp"):
                        count += (Path(root) / name).stat().st_mtime >= ts
        except PermissionError:
            denied = True
        except OSError:
            continue
    if denied and count == 0:
        return DumpInfo(None, "папка с файлами сбоев доступна только с правами администратора")
    return DumpInfo(count, "часть папок доступна только администратору" if denied else None)


def _raise(error: OSError) -> None:
    if not isinstance(error, FileNotFoundError):
        raise error


def dump_locations() -> dict[str, list[Path]]:
    windir = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    return {
        BSOD: [windir / "Minidump", windir / "MEMORY.DMP"],
        GPU_TDR: [windir / "LiveKernelReports"],
    }


# ---------- Итог ----------


@dataclass
class EventsReport:
    days: int
    since: datetime
    groups: list[EventGroup]
    dumps: dict[str, DumpInfo]
    error: str | None = None


def collect_events(days: int = 7) -> EventsReport:
    since = datetime.now(UTC) - timedelta(days=days)
    dumps = {cat: count_dumps(paths, since) for cat, paths in dump_locations().items()}
    try:
        events = read_events(days)
    except PowerShellError as e:
        log.error("Не удалось прочитать журнал: %s", e)
        return EventsReport(days, since, [], dumps, "не удалось прочитать журнал событий Windows")
    log.info("Прочитано событий: %d", len(events))
    return EventsReport(days, since, group_events(events), dumps)
