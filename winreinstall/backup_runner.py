"""Compatibility API; every run now uses its own new child directory."""
from dataclasses import dataclass,field
from pathlib import Path
from .manifest import BackupManifest

@dataclass
class BackupOptions:
    backup_dir:Path
    include_winget:bool=True
    include_installers:bool=True
    installer_source_folders:list[Path]=field(default_factory=list)
    include_system_settings:bool=True

def run_backup(options,log,progress=None):
    from backend import engine
    from .admin import is_admin
    selected={'registry':True,'winget':options.include_winget,'installers':options.include_installers,'wallpaper':options.include_system_settings,'taskbar':options.include_system_settings,'wifi':options.include_system_settings,'drivers':options.include_system_settings and is_admin(),'wifi_passwords':False}
    plan=engine.prepare_backup(options.backup_dir,options.installer_source_folders,selected,log=log)
    result=engine.run_backup(plan,log,lambda current,total,name,*args:progress(current,total,name) if progress else None,lambda:None)
    log('Папка новой копии: '+result['path'])
    return BackupManifest.load(Path(result['path']))
