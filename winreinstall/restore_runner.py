"""Оркестрация восстановления из бэкапа."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import system_settings, winget_ops
from .manifest import BackupManifest

LogFn = Callable[[str], None]


@dataclass
class RestoreOptions:
    backup_dir: Path
    restore_winget: bool = True
    restore_wallpaper: bool = True
    restore_taskbar_pins: bool = True
    restore_wifi: bool = True
    restore_drivers: bool = True


def load_manifest(backup_dir: Path) -> BackupManifest:
    return BackupManifest.load(backup_dir)


def run_restore(options: RestoreOptions, manifest: BackupManifest, log: LogFn) -> None:
    backup_dir = options.backup_dir

    if options.restore_winget and manifest.winget_export_path:
        if winget_ops.is_available():
            log("Установка программ через winget import...")
            winget_ops.import_packages(backup_dir / manifest.winget_export_path, log)
        else:
            log("winget не найден в системе — установите App Installer из Microsoft Store")

    settings = manifest.system_settings

    if options.restore_wallpaper and settings.wallpaper_backup_path:
        system_settings.restore_wallpaper(backup_dir / settings.wallpaper_backup_path, log)

    if options.restore_taskbar_pins and settings.taskbar_pins_backup_path:
        system_settings.restore_taskbar_pins(backup_dir / settings.taskbar_pins_backup_path, log)

    if options.restore_wifi and settings.wifi_profiles_backup_path:
        system_settings.restore_wifi_profiles(backup_dir / settings.wifi_profiles_backup_path, log)

    if options.restore_drivers and settings.drivers_backup_path:
        system_settings.restore_drivers(backup_dir / settings.drivers_backup_path, log)

    log("Восстановление завершено.")


def open_installer(path: Path, log: LogFn) -> bool:
    if not path.exists():
        log(f"Файл не найден: {path}")
        return False
    try:
        os.startfile(path)  # noqa: S606
        log(f"Запущен установщик: {path}")
        return True
    except OSError as exc:
        log(f"Не удалось запустить установщик: {exc}")
        return False


def open_in_explorer(path: Path) -> None:
    if path.exists():
        subprocess.Popen(["explorer", "/select,", str(path)])
