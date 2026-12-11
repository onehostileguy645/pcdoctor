"""Фоновый режим: замер раз в минуту, история, находки. Только наблюдение, без исправлений."""

from __future__ import annotations

import logging
import msvcrt
import os
import threading
import time
import winreg
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import psutil

from pcdoctor import metrics as m
from pcdoctor.config import app_dir
from pcdoctor.findings import SEVERITY_RU, Context, Finding, evaluate
from pcdoctor.history import History
from pcdoctor.rules_config import RulesConfig, load_rules
from pcdoctor.sampler import Sampler
from pcdoctor.sources.chassis import detect_form

log = logging.getLogger(__name__)

DISK_HEALTH_EVERY = 6 * 3600
BATTERY_EVERY = 3600
EVENTS_EVERY = 3600
MAINTAIN_EVERY = 3600


def cpu_name() -> str | None:
    try:
        key = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
            return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
    except OSError:
        return None


class SingleInstance:
    """Не даёт запустить второй фоновый процесс: оба писали бы одну историю."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = open(path, "a+b")  # noqa: SIM115 — держим открытым, пока работаем
        try:
            msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.file.close()
            raise

    def release(self) -> None:
        try:
            self.file.seek(0)
            msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            self.file.close()


def _lower_priority() -> None:
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except (psutil.Error, AttributeError):
        pass


def _format(f: Finding) -> str:
    lines = [f"{SEVERITY_RU[f.severity]}: {f.title}", f"  {f.explanation}"]
    if f.check_first:
        lines.append("  Что проверить в первую очередь:")
        lines += [f"    {i}. {step}" for i, step in enumerate(f.check_first, 1)]
    if f.evidence:
        lines.append(f"  (данные: {f.evidence})")
    return "\n".join(lines)


class Runner:
    def __init__(
        self,
        interval: float = 60,
        history: History | None = None,
        rules: RulesConfig | None = None,
        sampler: Sampler | None = None,
        out=print,
    ) -> None:
        self.interval = interval
        self.history = history or History()
        self.rules = rules or load_rules()
        self.sampler = sampler or Sampler()
        self.out = out
        self.ctx = Context(system_drive=os.environ.get("SystemDrive", "C:"), form=detect_form())
        spec = self.rules.tjmax_for(cpu_name())
        self.spec_tjmax = (spec.tjmax, spec.source) if spec else None
        self.active: dict[str, str] = {}  # rule_id -> severity
        self.next_disk = self.next_events = self.next_maintain = self.next_battery = 0.0
        self._wake = threading.Event()  # «пересчитай находки сейчас» (сменили язык)
        self._stopping = False

    def step(self, now: float | None = None) -> list[Finding]:
        now = time.time() if now is None else now
        tick = self.sampler.tick()
        self.history.add(int(now), tick.metrics)

        if tick.tjmax:
            self.ctx.tjmax, self.ctx.tjmax_source = tick.tjmax, "LibreHardwareMonitor"
        elif self.spec_tjmax:
            self.ctx.tjmax, self.ctx.tjmax_source = self.spec_tjmax
        self.ctx.gpu_limits.update(tick.gpu_limits)
        self.ctx.gpu_names.update(tick.gpu_names)
        self.ctx.uptime_days = (now - psutil.boot_time()) / 86400
        self._slow_checks(now)
        findings = self.refresh_findings(now)
        self._report_changes(findings, now)
        return findings

    def refresh_findings(self, now: float | None = None) -> list[Finding]:
        """Пересчитать находки на текущем языке и записать их для окна (без нового замера)."""
        from pcdoctor.i18n import current_language

        now = time.time() if now is None else now
        try:
            self.ctx.lang = current_language()
        except Exception:
            log.exception("Язык не определён, оставляю прежний")
        findings = evaluate(self.history, self.ctx, self.rules, now)
        # Для окна: оно само ничего не замеряет и не вычисляет, только читает.
        self.history.set_state("findings", int(now), [asdict(f) for f in findings])
        self.history.set_state(
            "context",
            int(now),
            {
                "tjmax": self.ctx.tjmax,
                "tjmax_source": self.ctx.tjmax_source,
                "gpu_names": self.ctx.gpu_names,
                "gpu_limits": self.ctx.gpu_limits,
                "battery": self.ctx.battery,
                "system_drive": self.ctx.system_drive,
                "form": self.ctx.form,
                "interval": self.interval,
                "lang": self.ctx.lang,
            },
        )
        return findings

    def wake(self) -> None:
        """Из другого потока: пересчитать находки как можно скорее (или выйти из loop)."""
        self._wake.set()

    def _slow_checks(self, now: float) -> None:
        if now >= self.next_disk:
            self.next_disk = now + DISK_HEALTH_EVERY
            from pcdoctor.sources.base import Unavailable
            from pcdoctor.sources.storage import PsDiskHealth

            try:
                self.ctx.disk_health = PsDiskHealth().read()
                self.history.set_state(
                    "disk_health", int(now), [asdict(d) for d in self.ctx.disk_health]
                )
            except Unavailable as e:
                log.info("Здоровье дисков: %s", e)
        if now >= self.next_battery:
            self.next_battery = now + BATTERY_EVERY
            self.ctx.battery = _battery_state()
            b = self.ctx.battery
            if b:
                health = min(100.0, b["full_mwh"] / b["design_mwh"] * 100)
                self.history.add(int(now), {m.BATTERY_HEALTH: health})
        if now >= self.next_events:
            self.next_events = now + EVENTS_EVERY
            from pcdoctor.events import collect_events
            from pcdoctor.events_text import to_json_dict

            self.ctx.events = collect_events(7)
            self.history.set_state("events", int(now), to_json_dict(self.ctx.events))
        if now >= self.next_maintain:
            self.next_maintain = now + MAINTAIN_EVERY
            self.history.maintain(now)

    def _report_changes(self, findings: list[Finding], now: float) -> None:
        stamp = datetime.fromtimestamp(now).strftime("%d.%m %H:%M")
        current = {f.rule_id: f for f in findings}
        for f in findings:
            if self.active.get(f.rule_id) != f.severity:
                self.out(f"\n[{stamp}] {_format(f)}")
                self.history.log_finding(int(now), f.rule_id, f.severity, f.title, f.evidence)
                log.info("Находка %s: %s (%s)", f.severity, f.title, f.evidence)
        for rule_id in set(self.active) - set(current):
            self.out(f"\n[{stamp}] Прошло: {rule_id}")
            self.history.log_finding(int(now), rule_id, "ok", "прошло", "")
            log.info("Находка прошла: %s", rule_id)
        self.active = {f.rule_id: f.severity for f in findings}

    def loop(self, stop: threading.Event | None = None, max_ticks: int | None = None) -> None:
        stop = stop or threading.Event()
        ticks = 0
        next_at = time.monotonic()
        while not stop.is_set():
            if time.monotonic() >= next_at:
                try:
                    self.step()
                except Exception:
                    log.exception("Сбой в фоновом цикле, продолжаю")
                ticks += 1
                if max_ticks is not None and ticks >= max_ticks:
                    break
                next_at += self.interval
            # Ждём следующего замера; wake() будит раньше — пересчитать находки или выйти.
            if self._wake.wait(max(0.0, next_at - time.monotonic())):
                self._wake.clear()
                if stop.is_set():
                    break
                try:
                    self.refresh_findings()
                except Exception:
                    log.exception("Находки не пересчитаны")

    def close(self) -> None:
        self.sampler.close()
        self.history.close()


def run(interval: float = 60) -> int:
    try:
        lock = SingleInstance(app_dir() / "run.lock")
    except OSError:
        print("pcdoctor уже работает в фоне — второй раз запускать не нужно.")
        return 2
    _lower_priority()
    runner = Runner(interval=interval)
    if runner.rules.warning:
        print(runner.rules.warning)
    print(
        "pcdoctor наблюдает за компьютером: замер раз в "
        f"{interval:g} с. Остановить — Ctrl+C.\nИстория: {runner.history.path}"
    )
    try:
        runner.loop()
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        runner.close()
        lock.release()
    return 0


def _battery_state() -> dict | None:
    """Ёмкость батареи ноутбука (только чтение у самой батареи). Нет батареи — None."""
    from pcdoctor.sources.base import Unavailable
    from pcdoctor.sources.battery import read_battery

    try:
        b = read_battery()
    except (Unavailable, OSError) as e:
        log.debug("Батарея: %s", e)
        return None
    if not b.design_mwh or not b.full_mwh:
        return None
    return {"design_mwh": b.design_mwh, "full_mwh": b.full_mwh, "cycles": b.cycles}
