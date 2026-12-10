"""Сведения о железе для отчёта и список личных значений этого ПК для очистки.

Личные значения (серийные номера, MAC, IP, полное имя) нужны только для того, чтобы
вычистить их из отчёта. Они не сохраняются и не выводятся.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pcdoctor.powershell import PowerShellError, run_json
from pcdoctor.sanitize import PrivateValues

MACHINE_SCRIPT = r"""
function Try-Get($block) { try { & $block } catch { $null } }
$cs   = Try-Get { Get-CimInstance Win32_ComputerSystem }
$os   = Try-Get { Get-CimInstance Win32_OperatingSystem }
$cpu  = Try-Get { Get-CimInstance Win32_Processor | Select-Object -First 1 }
$bios = Try-Get { Get-CimInstance Win32_BIOS }
$board = Try-Get { Get-CimInstance Win32_BaseBoard }
$prod = Try-Get { Get-CimInstance Win32_ComputerSystemProduct }
$gpus = @(Try-Get { Get-CimInstance Win32_VideoController } | ForEach-Object { $_.Name })
$disks = @(Try-Get { Get-PhysicalDisk } | ForEach-Object {
  [pscustomobject]@{ Name = $_.FriendlyName; Media = "$($_.MediaType)"
                     Bus = "$($_.BusType)"; SizeGb = [math]::Round($_.Size / 1GB)
                     Serial = "$($_.SerialNumber)".Trim() } })
$nics = @(Try-Get { Get-CimInstance Win32_NetworkAdapterConfiguration -Filter "IPEnabled=True" })
$filter = "Name='$env:USERNAME' and LocalAccount=True"
$user = Try-Get { (Get-CimInstance Win32_UserAccount -Filter $filter).FullName }
[pscustomobject]@{
  Manufacturer = $cs.Manufacturer; Model = $cs.Model
  RamGb = if ($cs) { [math]::Round($cs.TotalPhysicalMemory / 1GB, 1) } else { $null }
  Os = $os.Caption; OsVersion = $os.Version; Cpu = $cpu.Name
  Gpus = $gpus; Disks = @($disks | Select-Object Name, Media, Bus, SizeGb)
  Private = [pscustomobject]@{
    Serials = @($bios.SerialNumber, $board.SerialNumber, $prod.IdentifyingNumber, $prod.UUID) +
              @($disks | ForEach-Object { $_.Serial })
    Macs = @($nics | ForEach-Object { $_.MACAddress })
    Ips  = @($nics | ForEach-Object { $_.IPAddress })
    Users = @($user)
    Computers = @($cs.Name, $cs.Domain)
  }
} | ConvertTo-Json -Depth 4 -Compress
"""


@dataclass
class DiskModel:
    name: str
    media: str | None
    bus: str | None
    size_gb: float | None


@dataclass
class MachineInfo:
    manufacturer: str | None = None
    model: str | None = None
    cpu: str | None = None
    ram_gb: float | None = None
    os: str | None = None
    os_version: str | None = None
    gpus: list[str] = field(default_factory=list)
    disks: list[DiskModel] = field(default_factory=list)


def _strs(values: object) -> list[str]:
    if not isinstance(values, list):
        values = [values]
    return [str(v).strip() for v in values if v not in (None, "")]


def parse_machine(data: object) -> tuple[MachineInfo, PrivateValues]:
    if not isinstance(data, dict):
        return MachineInfo(), PrivateValues()
    disks = [
        DiskModel(
            name=str(d.get("Name") or "?").strip(),
            media=d.get("Media") or None,
            bus=d.get("Bus") or None,
            size_gb=d.get("SizeGb"),
        )
        for d in data.get("Disks") or []
        if isinstance(d, dict)
    ]
    info = MachineInfo(
        manufacturer=data.get("Manufacturer"),
        model=data.get("Model"),
        cpu=(data.get("Cpu") or "").strip() or None,
        ram_gb=data.get("RamGb"),
        os=data.get("Os"),
        os_version=data.get("OsVersion"),
        gpus=_strs(data.get("Gpus")),
        disks=disks,
    )
    p = data.get("Private") or {}
    private = PrivateValues(
        users=_strs(p.get("Users")),
        computers=_strs(p.get("Computers")),
        serials=_strs(p.get("Serials")),
        macs=_strs(p.get("Macs")),
        ips=[ip.split("/")[0] for ip in _strs(p.get("Ips"))],
    )
    return info, private


def read_machine() -> tuple[MachineInfo, PrivateValues]:
    try:
        return parse_machine(run_json(MACHINE_SCRIPT, timeout=60))
    except PowerShellError:
        return MachineInfo(), PrivateValues()
