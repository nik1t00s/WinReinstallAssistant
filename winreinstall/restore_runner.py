"""Compatibility API; restoration always prepares a verified plan first."""
import os
from dataclasses import dataclass
from pathlib import Path
from .manifest import BackupManifest
from .safety import digest,inside

@dataclass
class RestoreOptions:
    backup_dir:Path
    restore_winget:bool=True
    restore_wallpaper:bool=True
    restore_taskbar_pins:bool=True
    restore_wifi:bool=True
    restore_drivers:bool=True

def load_manifest(backup_dir):return BackupManifest.load(backup_dir)

def run_restore(options,manifest,log):
    from backend import engine
    selected={'winget':options.restore_winget,'wallpaper':options.restore_wallpaper,'taskbar':options.restore_taskbar_pins,'wifi':options.restore_wifi,'drivers':options.restore_drivers}
    # The on-disk manifest is validated anew; a caller cannot bypass it with an object.
    plan=engine.prepare_restore(options.backup_dir,selected)
    result=engine.run_restore(plan,log,lambda *args:None,lambda:None)
    for warning in result['warnings']:log(warning)
    return result

def open_installer(path,log):
    path=Path(path)
    for root in path.parents:
        if (root/'manifest.json').is_file():
            manifest=BackupManifest.load(root)
            for item in manifest.installers:
                candidate=inside(root,item.backup_path)
                if candidate==path.absolute() and candidate.stat().st_size==item.size_bytes and digest(candidate)==item.sha256.lower():
                    os.startfile(candidate);return True
            break
    raise ValueError('Установщик отсутствует в манифесте или контрольная сумма не совпадает.')

def open_in_explorer(path):
    import subprocess
    if Path(path).exists():subprocess.Popen(['explorer','/select,',str(Path(path).absolute())])
