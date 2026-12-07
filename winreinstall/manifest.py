"""Versioned manifest; old backups can be inspected without rewriting them."""
from __future__ import annotations
import json
import os
import re
import socket
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from .safety import inside, no_links

MANIFEST_FILENAME='manifest.json'
WINGET_EXPORT_FILENAME='winget-packages.json'
INSTALLERS_DIRNAME='Installers'
SYSTEM_DIRNAME='System'
WALLPAPER_DIRNAME='System/Wallpaper'
TASKBAR_DIRNAME='System/TaskbarPins'
WIFI_DIRNAME='System/WiFiProfiles'
DRIVERS_DIRNAME='System/Drivers'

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
    wallpaper_backup_path: str|None=None
    taskbar_pins_backup_path: str|None=None
    taskbar_pins_count: int=0
    wifi_profiles_backup_path: str|None=None
    wifi_profiles_count: int=0
    drivers_backup_path: str|None=None
    drivers_count: int=0

@dataclass
class BackupManifest:
    created_at: str=field(default_factory=lambda:datetime.now().isoformat(timespec='seconds'))
    hostname: str=field(default_factory=socket.gethostname)
    winget_available: bool=False
    winget_export_path: str|None=None
    winget_package_count: int=0
    registry_programs: list[RegistryProgram]=field(default_factory=list)
    installers: list[InstallerEntry]=field(default_factory=list)
    system_settings: SystemSettingsInfo=field(default_factory=SystemSettingsInfo)
    directories: list[str]=field(default_factory=list)
    personal_folders: list[str]=field(default_factory=list)
    schema_version: int=2
    status: str='complete'
    files: dict=field(default_factory=dict)
    warnings: list[str]=field(default_factory=list)
    wifi_passwords: bool=False

    def to_dict(self):
        return asdict(self)

    def save(self,backup_dir:Path):
        no_links(backup_dir)
        backup_dir.mkdir(parents=True,exist_ok=True)
        path=inside(backup_dir,MANIFEST_FILENAME)
        temp=backup_dir/('manifest-'+uuid4().hex+'.tmp')
        try:
            temp.write_text(json.dumps(self.to_dict(),ensure_ascii=False,indent=2),encoding='utf-8')
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)
        return path

    @staticmethod
    def load(backup_dir:Path):
        path=inside(backup_dir,MANIFEST_FILENAME)
        if path.stat().st_size>8*1024*1024:
            raise ValueError('Манифест больше 8 МБ.')
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict):raise ValueError('Манифест должен быть объектом JSON.')
        data=dict(data)
        data.setdefault('schema_version',1)
        if type(data['schema_version']) is not int or data['schema_version'] not in {1,2,3}:raise ValueError('Неподдерживаемая версия копии.')
        def construct(cls,item):
            if not isinstance(item,dict):raise ValueError('Неверная структура манифеста.')
            return cls(**{f.name:item[f.name] for f in fields(cls) if f.name in item})
        manifest=construct(BackupManifest,data)
        manifest.registry_programs=[construct(RegistryProgram,p) for p in data.get('registry_programs',[])]
        manifest.installers=[construct(InstallerEntry,p) for p in data.get('installers',[])]
        manifest.system_settings=construct(SystemSettingsInfo,data.get('system_settings',{}))
        if not isinstance(manifest.files,dict) or len(manifest.files)>100000:raise ValueError('Неверный список файлов.')
        for value in (manifest.created_at,manifest.hostname):
            if not isinstance(value,str) or len(value)>4096:raise ValueError('Неверные сведения о копии.')
        if manifest.status not in {'complete','partial','incomplete'}:raise ValueError('Неверный статус копии.')
        if type(manifest.wifi_passwords) is not bool or type(manifest.winget_available) is not bool:raise ValueError('Неверные флаги копии.')
        if type(manifest.winget_package_count) is not int or manifest.winget_package_count<0:raise ValueError('Неверное количество программ.')
        if not isinstance(manifest.warnings,list) or any(not isinstance(v,str) for v in manifest.warnings):raise ValueError('Неверные замечания копии.')
        for program in manifest.registry_programs:
            if any(not isinstance(getattr(program,name),str) for name in ('name','version','publisher')):raise ValueError('Неверный список программ.')
        for name in ('taskbar_pins_count','wifi_profiles_count','drivers_count'):
            if type(getattr(manifest.system_settings,name)) is not int or getattr(manifest.system_settings,name)<0:raise ValueError('Неверное количество файлов.')
        if not isinstance(manifest.personal_folders,list) or any(not isinstance(v,str) for v in manifest.personal_folders):raise ValueError('Неверные личные папки.')
        if not isinstance(manifest.directories,list) or len(manifest.directories)>10000:raise ValueError('Неверные каталоги.')
        for directory in manifest.directories:
            if not isinstance(directory,str) or not directory.startswith('Personal/'):raise ValueError('Неверный каталог.')
            inside(backup_dir,directory)
        paths=[manifest.winget_export_path,*[e.backup_path for e in manifest.installers]]
        paths.extend(getattr(manifest.system_settings,f.name) for f in fields(SystemSettingsInfo) if f.name.endswith('_path'))
        for value in paths:
            if value is not None:inside(backup_dir,value)
        for relative,entry in manifest.files.items():
            inside(backup_dir,relative)
            if not isinstance(entry,dict) or type(entry.get('size')) is not int or entry['size']<0 or not re.fullmatch('[0-9a-f]{64}',entry.get('sha256','')):raise ValueError('Некорректная контрольная сумма файла.')
        for entry in manifest.installers:
            if type(entry.size_bytes) is not int or entry.size_bytes<0 or not re.fullmatch('[0-9a-fA-F]{64}',entry.sha256):raise ValueError('Некорректное описание установщика.')
            if Path(entry.backup_path).suffix.lower() not in {'.exe','.msi'}:raise ValueError('Неверный тип установщика.')
        return manifest
