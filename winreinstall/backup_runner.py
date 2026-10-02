"""Оркестрация полного цикла бэкапа."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import installers, registry_scan, system_settings, winget_ops
from .manifest import (
    DRIVERS_DIRNAME,
    INSTALLERS_DIRNAME,
    TASKBAR_DIRNAME,
    WALLPAPER_DIRNAME,
    WIFI_DIRNAME,
    WINGET_EXPORT_FILENAME,
    BackupManifest,
    SystemSettingsInfo,
)

LogFn = Callable[[str], None]
ProgressFn = Callable[[int, int, str], None]


@dataclass
class BackupOptions:
    backup_dir: Path
    include_winget: bool = True
    include_installers: bool = True
    installer_source_folders: list[Path] = field(default_factory=list)
    include_system_settings: bool = True


def run_backup(options: BackupOptions, log: LogFn, progress: ProgressFn | None = None) -> BackupManifest:
    backup_dir = options.backup_dir
    backup_dir.mkdir(parents=True, exist_ok=True)

    manifest = BackupManifest()

    log("Сканирование установленных программ (реестр)...")
    manifest.registry_programs = registry_scan.list_installed_programs()
    log(f"Найдено программ в реестре: {len(manifest.registry_programs)}")

    if options.include_winget:
        manifest.winget_available = winget_ops.is_available()
        if manifest.winget_available:
            log("Экспорт списка программ через winget...")
            export_path = backup_dir / WINGET_EXPORT_FILENAME
            ok = winget_ops.export_packages(export_path, log)
            if ok:
                manifest.winget_export_path = WINGET_EXPORT_FILENAME
                manifest.winget_package_count = winget_ops.count_packages(export_path)
                log(f"winget: экспортировано пакетов — {manifest.winget_package_count}")
            else:
                log("winget export не удался")
        else:
            log("winget не найден в системе, пропущено")

    if options.include_installers and options.installer_source_folders:
        log("Копирование установочных файлов...")
        installers_dir = backup_dir / INSTALLERS_DIRNAME
        manifest.installers = installers.copy_installers(
            options.installer_source_folders, installers_dir, log, progress
        )
        log(f"Скопировано установщиков: {len(manifest.installers)}")

    if options.include_system_settings:
        log("Сохранение системных настроек...")
        settings = SystemSettingsInfo()

        wallpaper_path = system_settings.backup_wallpaper(backup_dir / WALLPAPER_DIRNAME, log)
        if wallpaper_path:
            settings.wallpaper_backup_path = str(Path(wallpaper_path).relative_to(backup_dir))

        taskbar_dir = backup_dir / TASKBAR_DIRNAME
        count = system_settings.backup_taskbar_pins(taskbar_dir, log)
        if count:
            settings.taskbar_pins_backup_path = TASKBAR_DIRNAME
            settings.taskbar_pins_count = count

        wifi_dir = backup_dir / WIFI_DIRNAME
        count = system_settings.backup_wifi_profiles(wifi_dir, log)
        if count:
            settings.wifi_profiles_backup_path = WIFI_DIRNAME
            settings.wifi_profiles_count = count

        drivers_dir = backup_dir / DRIVERS_DIRNAME
        count = system_settings.backup_drivers(drivers_dir, log)
        if count:
            settings.drivers_backup_path = DRIVERS_DIRNAME
            settings.drivers_count = count

        manifest.system_settings = settings

    manifest.save(backup_dir)
    log(f"Манифест сохранён: {backup_dir / 'manifest.json'}")
    return manifest
