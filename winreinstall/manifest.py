"""Модель данных бэкапа и (де)сериализация в JSON."""
from __future__ import annotations

import json
import socket
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

MANIFEST_FILENAME = "manifest.json"
WINGET_EXPORT_FILENAME = "winget-packages.json"

INSTALLERS_DIRNAME = "Installers"
SYSTEM_DIRNAME = "System"
WALLPAPER_DIRNAME = f"{SYSTEM_DIRNAME}/Wallpaper"
TASKBAR_DIRNAME = f"{SYSTEM_DIRNAME}/TaskbarPins"
WIFI_DIRNAME = f"{SYSTEM_DIRNAME}/WiFiProfiles"
DRIVERS_DIRNAME = f"{SYSTEM_DIRNAME}/Drivers"


@dataclass
class InstallerEntry:
    original_path: str
    backup_path: str
    size_bytes: int
    sha256: str


@dataclass
class RegistryProgram:
    name: str
    version: str
    publisher: str


@dataclass
class SystemSettingsInfo:
    wallpaper_backup_path: str | None = None
    taskbar_pins_backup_path: str | None = None
    taskbar_pins_count: int = 0
    wifi_profiles_backup_path: str | None = None
    wifi_profiles_count: int = 0
    drivers_backup_path: str | None = None
    drivers_count: int = 0


@dataclass
class BackupManifest:
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    hostname: str = field(default_factory=socket.gethostname)
    winget_available: bool = False
    winget_export_path: str | None = None
    winget_package_count: int = 0
    registry_programs: list[RegistryProgram] = field(default_factory=list)
    installers: list[InstallerEntry] = field(default_factory=list)
    system_settings: SystemSettingsInfo = field(default_factory=SystemSettingsInfo)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, backup_dir: Path) -> Path:
        backup_dir.mkdir(parents=True, exist_ok=True)
        path = backup_dir / MANIFEST_FILENAME
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return path

    @staticmethod
    def load(backup_dir: Path) -> "BackupManifest":
        path = backup_dir / MANIFEST_FILENAME
        data = json.loads(path.read_text(encoding="utf-8"))
        manifest = BackupManifest(
            created_at=data.get("created_at", ""),
            hostname=data.get("hostname", ""),
            winget_available=data.get("winget_available", False),
            winget_export_path=data.get("winget_export_path"),
            winget_package_count=data.get("winget_package_count", 0),
        )
        manifest.registry_programs = [
            RegistryProgram(**p) for p in data.get("registry_programs", [])
        ]
        manifest.installers = [
            InstallerEntry(**i) for i in data.get("installers", [])
        ]
        sys_data = data.get("system_settings", {})
        manifest.system_settings = SystemSettingsInfo(**sys_data)
        paths = [manifest.winget_export_path]
        paths.extend(i.backup_path for i in manifest.installers)
        paths.extend(getattr(manifest.system_settings, field) for field in (
            "wallpaper_backup_path", "taskbar_pins_backup_path",
            "wifi_profiles_backup_path", "drivers_backup_path",
        ))
        base = backup_dir.resolve()
        for value in paths:
            if value is None:
                continue
            candidate = Path(value)
            if candidate.is_absolute() or not (base / candidate).resolve().is_relative_to(base):
                raise ValueError(f"Путь в манифесте выходит за папку бэкапа: {value}")
        return manifest
