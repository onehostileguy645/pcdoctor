"""Здоровье дисков через Storage WMI (Get-PhysicalDisk, Get-StorageReliabilityCounter)."""

from __future__ import annotations

from pcdoctor.powershell import PowerShellError, run_json
from pcdoctor.sources.base import DiskHealth, Unavailable

# HealthStatus и MediaType приводятся к строке — это английские имена, язык Windows не влияет.
DISK_HEALTH_SCRIPT = r"""
$out = foreach ($d in Get-PhysicalDisk) {
  $r = $null; $denied = $false
  try { $r = $d | Get-StorageReliabilityCounter -ErrorAction Stop } catch { $denied = $true }
  [pscustomobject]@{
    Name = $d.FriendlyName; MediaType = "$($d.MediaType)"; BusType = "$($d.BusType)"
    HealthStatus = "$($d.HealthStatus)"
    Temperature = $r.Temperature; TemperatureMax = $r.TemperatureMax
    Wear = $r.Wear; PowerOnHours = $r.PowerOnHours
    ReadErrorsUncorrected = $r.ReadErrorsUncorrected; ReliabilityDenied = $denied
  }
}
ConvertTo-Json -InputObject @($out) -Compress
"""

NEED_ADMIN = "нужны права администратора"


def _num(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def parse_disk_health(items: object) -> list[DiskHealth]:
    result = []
    for item in items if isinstance(items, list) else []:
        temp = _num(item.get("Temperature"))
        hours = _num(item.get("PowerOnHours"))
        errors = _num(item.get("ReadErrorsUncorrected"))
        note = None
        if item.get("ReliabilityDenied"):
            note = f"температура, износ и ошибки: {NEED_ADMIN}"
        result.append(
            DiskHealth(
                name=str(item.get("Name") or "?").strip(),
                media=str(item.get("MediaType") or "") or None,
                health=str(item.get("HealthStatus") or "") or None,
                # 0 °C у NVMe/SATA означает «не сообщает», а не реальную температуру.
                temperature_c=temp if temp else None,
                wear_percent=_num(item.get("Wear")),
                power_on_hours=int(hours) if hours is not None else None,
                read_errors=int(errors) if errors is not None else None,
                note=note,
                temperature_max_c=_num(item.get("TemperatureMax")) or None,
            )
        )
    return result


class PsDiskHealth:
    def read(self) -> list[DiskHealth]:
        try:
            disks = parse_disk_health(run_json(DISK_HEALTH_SCRIPT, timeout=60))
        except PowerShellError as e:
            raise Unavailable("не удалось узнать состояние дисков") from e
        if not disks:
            raise Unavailable("диски не найдены")
        return disks
