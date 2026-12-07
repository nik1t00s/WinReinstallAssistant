"""Backup planning, verified copies and explicitly selected restore steps."""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
from datetime import datetime
from uuid import uuid4

from winreinstall import admin, registry_scan, system_settings as system, winget_ops
from winreinstall.manifest import BackupManifest, InstallerEntry
from winreinstall.safety import inside, no_links, digest, fingerprint, walk_files
from winreinstall.proc import run_streaming

CATEGORIES=('registry','winget','installers','wallpaper','taskbar','wifi','drivers')

class Cancelled(Exception):pass

def options(value):
    if not isinstance(value,dict) or set(value)-set(CATEGORIES)-{'wifi_passwords'}:raise ValueError('Неизвестный параметр.')
    if any(type(v) is not bool for v in value.values()):raise ValueError('Параметры должны быть логическими.')
    result={k:value.get(k,False) for k in (*CATEGORIES,'wifi_passwords')}
    if not any(result[k] for k in CATEGORIES):raise ValueError('Выберите хотя бы один компонент.')
    if (result['drivers'] or result['wifi'] and result['wifi_passwords']) and not admin.is_admin():raise ValueError('Для драйверов и экспорта Wi-Fi с паролями нужны права администратора. Отключите эти пункты или перезапустите приложение вручную от администратора.')
    return result

def prepare_backup(destination,sources,selected,checkpoint=lambda:None,log=lambda text:None):
    selected=options(selected)
    dest=no_links(Path(destination))
    if not dest.is_dir():raise ValueError('Выберите существующую папку для копий.')
    if selected['winget'] and not winget_ops.is_available():raise ValueError('winget не найден. Отключите экспорт программ или установите App Installer.')
    candidates=[]
    seen=set()
    if selected['installers']:
        if not sources:raise ValueError('Добавьте папку с установщиками.')
        for folder in sources:
            root=no_links(Path(folder))
            if not root.is_dir():raise ValueError('Папка источника недоступна: '+str(root))
            if dest.is_relative_to(root) or root.is_relative_to(dest):raise ValueError('Источник установщиков и папка копий не должны находиться друг внутри друга.')
            for path in walk_files(root,checkpoint):
                if path.suffix.lower() not in {'.exe','.msi'} or path in seen:continue
                seen.add(path)
                candidates.append({'source':str(path),'stat':fingerprint(path),'sha256':digest(path,checkpoint)})
                if len(candidates)>100000:raise ValueError('Слишком много установщиков. Выберите более узкую папку.')
    programs=[]
    if selected['registry']:
        checkpoint();log('Читаем список программ из реестра…')
        programs=[p.__dict__ for p in registry_scan.list_installed_programs()]
    unique={entry['sha256']:entry['stat']['size'] for entry in candidates}
    required=sum(unique.values())
    free=shutil.disk_usage(dest).free
    if required+16*1024*1024>free:raise ValueError('Недостаточно свободного места для установщиков и манифеста.')
    warnings=[]
    if selected['installers'] and not candidates:warnings.append('Установщики в выбранных папках не найдены.')
    if selected['drivers']:warnings.append('Размер экспорта драйверов станет известен после сохранения. Проверьте запас свободного места.')
    if selected['wifi'] and selected['wifi_passwords']:warnings.append('Wi-Fi профили будут содержать пароли открытым текстом. Храните копию в защищённом месте.')
    return {'id':uuid4().hex,'kind':'backup','destination':str(dest),'target':str(dest/('Backup-'+datetime.now().strftime('%Y-%m-%d_%H-%M-%S')+'-'+uuid4().hex[:6])),'sources':sources,'selected':selected,'candidates':candidates,'programs':programs,'bytes':required,'free':free,'duplicates':len(candidates)-len(unique),'warnings':warnings,'steps':[k for k in CATEGORIES if selected[k]]}

def copy_checked(source,target,expected,checkpoint):
    if fingerprint(source)!=expected['stat'] or digest(source,checkpoint)!=expected['sha256']:raise ValueError('Файл изменился после просмотра плана: '+source.name)
    no_links(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    created=False
    try:
        with source.open('rb') as src,target.open('xb') as dst:
            created=True
            while chunk:=src.read(1024*1024):
                checkpoint();dst.write(chunk)
        if fingerprint(source)!=expected['stat'] or digest(target,checkpoint)!=expected['sha256']:raise ValueError('Содержимое изменилось во время копирования: '+source.name)
    except Exception:
        if created:target.unlink(missing_ok=True)
        raise

def run_backup(plan,log,progress,checkpoint):
    selected=plan['selected']
    options(selected)
    dest=no_links(Path(plan['destination']))
    root=no_links(Path(plan['target']))
    if root.parent!=dest:raise ValueError('План назначения повреждён.')
    # Check every planned installer again before starting any system export.
    for entry in plan['candidates']:
        checkpoint()
        if fingerprint(Path(entry['source']))!=entry['stat']:raise ValueError('Источник изменился. Подготовьте новый план.')
    if shutil.disk_usage(dest).free<plan['bytes']+16*1024*1024:raise ValueError('Свободного места стало меньше. Подготовьте новый план.')
    root.mkdir(exist_ok=False)
    manifest=BackupManifest(status='incomplete',wifi_passwords=selected['wifi'] and selected['wifi_passwords'])
    from winreinstall.manifest import RegistryProgram
    manifest.registry_programs=[RegistryProgram(**p) for p in plan['programs']]
    manifest.save(root)
    total=len(plan['steps'])
    try:
        for index,key in enumerate(plan['steps']):
            checkpoint();progress(index,total,key)
            log('Сохраняем: '+key)
            try:
                if key=='winget':
                    manifest.winget_available=True
                    if not winget_ops.export_packages(root/'winget-packages.json',log):raise RuntimeError('winget export вернул ошибку.')
                    manifest.winget_export_path='winget-packages.json'
                    manifest.winget_package_count=winget_ops.count_packages(root/'winget-packages.json')
                elif key=='installers':
                    hashes=set()
                    for number,entry in enumerate(plan['candidates']):
                        checkpoint()
                        if entry['sha256'] in hashes:continue
                        source=Path(entry['source'])
                        relative='Installers/'+entry['sha256'][:16]+'_'+source.stem[:100]+source.suffix.lower()
                        target=inside(root,relative)
                        copy_checked(source,target,entry,checkpoint)
                        hashes.add(entry['sha256'])
                        manifest.installers.append(InstallerEntry(str(source),relative,entry['stat']['size'],entry['sha256']))
                        progress(index,total,'installers',number+1,len(plan['candidates']))
                elif key=='wallpaper':
                    result=system.backup_wallpaper(root/'System/Wallpaper',log)
                    if result:manifest.system_settings.wallpaper_backup_path=str(Path(result).relative_to(root)).replace('\\','/')
                    else:manifest.warnings.append('Обои не сохранены: исходный файл недоступен.')
                elif key=='taskbar':
                    source=system._taskbar_pins_source()
                    count=0
                    if source.is_dir():
                        for path in walk_files(source,checkpoint):
                            if path.suffix.lower()!='.lnk':continue
                            target=inside(root,'System/TaskbarPins/'+path.name)
                            copy_checked(path,target,{'stat':fingerprint(path),'sha256':digest(path,checkpoint)},checkpoint);count+=1
                    if count:
                        manifest.system_settings.taskbar_pins_backup_path='System/TaskbarPins'
                        manifest.system_settings.taskbar_pins_count=count
                    else:manifest.warnings.append('Закреплённые ярлыки не найдены.')
                elif key in {'wifi','drivers'}:
                    directory=inside(root,'System/WiFiProfiles' if key=='wifi' else 'System/Drivers')
                    directory.mkdir(parents=True)
                    args=['netsh','wlan','export','profile',f'folder={directory}'] if key=='wifi' else ['dism','/online','/export-driver',f'/destination:{directory}']
                    if key=='wifi' and selected['wifi_passwords']:args.append('key=clear')
                    code=run_streaming(args,log)
                    if code!=0:raise RuntimeError(f'{key}: команда завершилась с кодом {code}.')
                    count=sum(1 for p in walk_files(directory,checkpoint) if p.suffix.lower()==('.xml' if key=='wifi' else '.inf'))
                    if count:
                        field='wifi_profiles' if key=='wifi' else 'drivers'
                        setattr(manifest.system_settings,field+'_backup_path',str(directory.relative_to(root)).replace('\\','/'))
                        setattr(manifest.system_settings,field+'_count',count)
                    else:manifest.warnings.append(key+': подходящие файлы не найдены.')
            except (OSError,ValueError,RuntimeError) as exc:
                manifest.warnings.append(str(exc));log('Не полностью: '+str(exc))
            manifest.save(root)
        checkpoint()
        progress(max(total-1,0),total,'Проверяем сохранённые файлы')
        manifest.files={str(p.relative_to(root)).replace('\\','/'):{'size':p.stat().st_size,'sha256':digest(p,checkpoint)} for p in walk_files(root,checkpoint) if p!=root/'manifest.json'}
        manifest.status='partial' if manifest.warnings else 'complete'
        manifest.save(root);progress(total,total,'complete')
        return {'path':str(root),'manifest':manifest.to_dict(),'warnings':manifest.warnings}
    except BaseException:
        manifest.status='incomplete'
        manifest.save(root)
        raise

def verify(root,checkpoint=lambda:None,progress=lambda *args:None):
    root=no_links(Path(root));manifest=BackupManifest.load(root)
    expected=manifest.files if manifest.schema_version>=2 else {e.backup_path:{'sha256':e.sha256.lower(),'size':e.size_bytes} for e in manifest.installers}
    actual={str(p.relative_to(root)).replace('\\','/') for p in walk_files(root,checkpoint) if p!=root/'manifest.json'}
    errors=[]
    for index,(relative,entry) in enumerate(expected.items()):
        checkpoint();progress(index,len(expected),relative)
        path=inside(root,relative)
        if not path.is_file():errors.append(relative+': файл отсутствует')
        elif path.stat().st_size!=entry['size'] or digest(path,checkpoint)!=entry['sha256']:errors.append(relative+': контрольная сумма не совпадает')
    if manifest.schema_version>=2:
        errors.extend(name+': файл отсутствует в манифесте' for name in actual-set(expected))
    if errors:raise ValueError('Проверка копии не пройдена. '+'; '.join(errors[:10]))
    return manifest,actual

def prepare_restore(root,selected,trust_legacy=False,checkpoint=lambda:None,progress=lambda *args:None):
    if not isinstance(selected,dict) or set(selected)-{'winget','wallpaper','taskbar','wifi','drivers'} or any(type(v) is not bool for v in selected.values()):raise ValueError('Неверный состав восстановления.')
    if not any(selected.values()):raise ValueError('Выберите компоненты для восстановления.')
    root=no_links(Path(root));manifest,actual=verify(root,checkpoint,progress)
    if manifest.status=='incomplete':raise ValueError('Копия не завершена. Восстановление запрещено.')
    if selected.get('drivers') and not admin.is_admin():raise ValueError('Для установки драйверов нужны права администратора.')
    if selected.get('winget') and not winget_ops.is_available():raise ValueError('winget недоступен.')
    warnings=list(manifest.warnings)
    if manifest.schema_version==1:
        if not trust_legacy:raise ValueError('Это копия старого формата. Подтвердите её происхождение: исходных контрольных сумм системных файлов нет.')
        warnings.append('Старая копия: контрольные суммы системных файлов известны только с текущего просмотра.')
    paths={'winget':manifest.winget_export_path,'wallpaper':manifest.system_settings.wallpaper_backup_path,'taskbar':manifest.system_settings.taskbar_pins_backup_path,'wifi':manifest.system_settings.wifi_profiles_backup_path,'drivers':manifest.system_settings.drivers_backup_path}
    for key,enabled in selected.items():
        if enabled and not paths[key]:raise ValueError('В копии нет компонента: '+key)
        if enabled:
            item=inside(root,paths[key])
            if not item.exists():raise ValueError('Компонент отсутствует: '+key)
            relevant=[name for name in actual if name==paths[key].replace('\\','/') or name.startswith(paths[key].replace('\\','/')+'/')]
            if not relevant:raise ValueError('В компоненте нет проверенных файлов: '+key)
            if key=='wallpaper' and item.suffix.lower() not in {'.jpg','.jpeg','.png','.bmp','.webp'}:raise ValueError('Неверный формат обоев.')
    if selected.get('taskbar'):warnings.append('Существующие ярлыки не перезаписываются. В Windows 11 может потребоваться ручное закрепление.')
    snapshot={name:digest(inside(root,name),checkpoint) for name in sorted(actual)}
    return {'id':uuid4().hex,'kind':'restore','root':str(root),'selected':selected,'steps':[k for k,v in selected.items() if v],'paths':paths,'manifest_hash':digest(root/'manifest.json',checkpoint),'hashes':snapshot,'warnings':warnings,'legacy':manifest.schema_version==1}

def run_restore(plan,log,progress,checkpoint):
    root=Path(plan['root'])
    if digest(root/'manifest.json',checkpoint)!=plan['manifest_hash']:raise ValueError('Манифест изменился. Проверьте копию заново.')
    manifest,actual=verify(root,checkpoint)
    if actual!=set(plan['hashes']):raise ValueError('Состав копии изменился после проверки.')
    for name,sha in plan['hashes'].items():
        if digest(inside(root,name),checkpoint)!=sha:raise ValueError('Копия изменена после просмотра: '+name)
    warnings=[];completed=[]
    for index,key in enumerate(plan['steps']):
        checkpoint();progress(index,len(plan['steps']),key)
        source=inside(root,plan['paths'][key])
        log('Восстанавливаем: '+key)
        try:
            if key=='winget':
                if not winget_ops.import_packages(source,log):raise RuntimeError('winget import: не все программы установлены.')
            elif key=='wallpaper':
                if not system.restore_wallpaper(source,log):raise RuntimeError('Не удалось установить обои.')
            elif key=='taskbar':
                destination=no_links(system._taskbar_pins_source());destination.mkdir(parents=True,exist_ok=True)
                for item in walk_files(source,checkpoint):
                    if item.suffix.lower()!='.lnk':continue
                    target=no_links(destination/item.name)
                    if target.exists():warnings.append('Ярлык уже существует, пропущен: '+item.name);continue
                    copy_checked(item,target,{'stat':fingerprint(item),'sha256':digest(item,checkpoint)},checkpoint)
                warnings.append('Если ярлыки не появились на панели задач, закрепите их вручную.')
            elif key=='wifi':
                for item in walk_files(source,checkpoint):
                    if item.suffix.lower()=='.xml':
                        if run_streaming(['netsh','wlan','add','profile',f'filename={item}'],log)!=0:raise RuntimeError('Не удалось импортировать Wi-Fi профиль: '+item.name)
            elif key=='drivers':
                if not admin.is_admin():raise ValueError('Недостаточно прав для драйверов.')
                if run_streaming(['pnputil','/add-driver',str(source/'*.inf'),'/subdirs','/install'],log)!=0:raise RuntimeError('Установка драйверов завершилась с ошибкой.')
            completed.append(key)
        except (OSError,ValueError,RuntimeError) as exc:
            warnings.append(str(exc));log('Ошибка: '+str(exc))
    progress(len(plan['steps']),len(plan['steps']),'complete')
    return {'completed':completed,'warnings':warnings,'path':str(root)}
