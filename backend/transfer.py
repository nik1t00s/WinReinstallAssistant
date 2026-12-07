"""Portable transfer operations; no formatting or automatic destructive system actions."""
import json
import os
from pathlib import Path
import re
import shutil
from uuid import uuid4

from . import engine, personal
from winreinstall.safety import inside, no_links, digest, walk_files
from winreinstall import winget_ops

GUIDE = '''ПЕРЕУСТАНОВКА WINDOWS — ПАМЯТКА
1. До установки откройте и проверьте копии. Ключи BitLocker, доступ к почте и 2FA должны быть доступны отдельно.
2. Запишите редакцию Windows и проверьте лицензию. Подготовьте установочный носитель отдельно от единственной копии.
3. Скачайте сетевой драйвер с официального сайта производителя для своей модели и версии Windows.
4. При установке сверяйте модель и объём диска. Буквы и номера могут отличаться! Не удаляйте разделы диска с копией.
5. После установки запустите START.cmd. Сначала восстановите файлы, затем сеть, программы и настройки.
6. Импорт драйверов используйте только на совместимом оборудовании. На другом ПК скачайте драйверы производителя.
7. Проверьте активацию, Windows Update и Диспетчер устройств, откройте несколько восстановленных документов.
8. Оставьте исходную копию, пока не убедитесь в полноте восстановления. Приложение не создаёт полный образ Windows.

Официальные источники:
https://www.microsoft.com/software-download/windows11
https://support.microsoft.com/windows/reinstall-windows-d8369486-3e33-7d9c-dccc-859e2b022fc7
https://support.microsoft.com/windows/find-your-bitlocker-recovery-key-6b71ad27-0b89-ea08-f143-056f5ab347d6
'''


def known_folders():
    # Registry resolves Windows Known Folders including redirected/OneDrive paths.
    import winreg
    names = {'Desktop':'Рабочий стол','Personal':'Документы','My Pictures':'Изображения','My Video':'Видео','{374DE290-123F-4565-9164-39C4925E467B}':'Загрузки'}
    result=[]
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as key:
        for name,label in names.items():
            try:
                value,_=winreg.QueryValueEx(key,name)
                result.append({'label':label,'path':os.path.expandvars(value)})
            except OSError:pass
    return result


def settings_backup(destination,checkpoint,log,progress):
    from winreinstall.safety import fingerprint
    base=Path(os.environ['LOCALAPPDATA']);roaming=Path(os.environ['APPDATA'])
    candidates=[('Chrome',base/'Google/Chrome/User Data/Default/Bookmarks'),('Edge',base/'Microsoft/Edge/User Data/Default/Bookmarks'),('VSCode',roaming/'Code/User/settings.json'),('VSCode',roaming/'Code/User/keybindings.json')]
    entries=[]
    for app,path in candidates:
        checkpoint()
        if path.is_file():
            path=no_links(path)
            entries.append({'source':str(path),'relative':'Personal/Settings/'+app+'/'+path.name,'stat':fingerprint(path),'sha256':digest(path,checkpoint)})
    if not entries:raise ValueError('Поддерживаемые файлы настроек не найдены. Используйте штатный экспорт приложения.')
    destination=no_links(Path(destination))
    if any(destination.is_relative_to(Path(e['source']).parent) for e in entries):raise ValueError('Выберите отдельное хранилище.')
    plan={'kind':'personal_backup','target':str(destination/('Settings-'+uuid4().hex[:12])),'entries':entries,'folders':['Chrome/Edge Default bookmarks; VSCode settings/keybindings'],'directories':[],'bytes':sum(e['stat']['size'] for e in entries)}
    result=personal.execute(plan,log,progress,checkpoint)
    result['warnings'].append('Пароли/cookies не переносились. Настройки могут содержать пользовательские секреты. Возврат через раздел личных файлов в новую папку; импорт в приложение вручную после проверки.')
    return result


def package_ids(root, checkpoint):
    manifest,_=engine.verify(root,checkpoint)
    if manifest.status=='incomplete' or not manifest.winget_export_path:
        raise ValueError('В завершённой копии нет экспорта winget.')
    result=[]
    for source in json.loads(inside(root,manifest.winget_export_path).read_text(encoding='utf-8-sig')).get('Sources',[]):
        name=source.get('SourceDetails',{}).get('Name','')
        if name not in {'winget','msstore'}:continue
        for item in source.get('Packages',[]):
            identifier=item.get('PackageIdentifier','')
            if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,199}',identifier):continue
            if (identifier,name) not in [(p['id'],p['source']) for p in result]:result.append({'id':identifier,'source':name})
    return result


def install_queue(service, selected):
    root=no_links(Path(service.preferences['restore']))
    packages=package_ids(root,service.checkpoint)
    keys={p['source']+':'+p['id'] for p in packages}
    if not isinstance(selected,list) or not selected or any(not isinstance(i,str) or i not in keys for i in selected):raise ValueError('Неверный выбор пакетов.')
    if not winget_ops.is_available():raise ValueError('winget недоступен. Установите App Installer.')
    filename='package-progress.json'
    path=service.profile/filename
    state=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    key=digest(root/'manifest.json',service.checkpoint)
    if state.get('backup')!=key:state={'backup':key,'items':{}}
    for item in packages:
        name=item['source']+':'+item['id']
        if name not in selected:continue
        service.checkpoint()
        if state['items'].get(name)=='done':
            code=winget_ops.run_streaming(['winget','list','--id',item['id'],'--exact','--source',item['source'],'--disable-interactivity'],service.log)
            if code==0:continue
        # running from a prior session is uncertain and must not be retried implicitly.
        if state['items'].get(name) in {'running','uncertain'}:raise ValueError('Прежняя установка прервана: проверьте программу вручную и сбросьте отметку очереди.')
        state['items'][name]='running';service.save(filename,state)
        try:
            code=winget_ops.run_streaming(['winget','install','--id',item['id'],'--exact','--source',item['source'],'--accept-source-agreements','--accept-package-agreements','--disable-interactivity'],service.log)
            state['items'][name]='done' if code==0 else 'error:'+str(code)
        except Exception:
            state['items'][name]='uncertain';service.save(filename,state);raise
        service.save(filename,state)
    return {'path':str(root),'items':state['items'],'warnings':[k+': '+v for k,v in state['items'].items() if v!='done']}


def prepare_kit(root, destination, runtime, checkpoint):
    root=no_links(Path(root));destination=no_links(Path(destination));runtime=no_links(Path(runtime))
    manifest,_=engine.verify(root,checkpoint)
    if manifest.status=='incomplete':raise ValueError('Нельзя использовать незавершённую копию.')
    if not (runtime/'WinReinstallAssistant.exe').is_file():raise ValueError('Нужна готовая сборка приложения.')
    for source in (root,runtime):
        if destination.is_relative_to(source) or source.is_relative_to(destination):raise ValueError('Хранилище комплекта должно быть отдельно от копии и приложения.')
    files=[(p,'Backup/'+p.relative_to(root).as_posix()) for p in walk_files(root,checkpoint)]
    files += [(p,'App/'+p.relative_to(runtime).as_posix()) for p in walk_files(runtime,checkpoint)]
    if shutil.disk_usage(destination).free<sum(p.stat().st_size for p,_ in files)+32*1024*1024:raise ValueError('Недостаточно места для комплекта.')
    target=destination/('RecoveryKit-'+uuid4().hex[:12]);target.mkdir()
    try:
        for source,relative in files:
            checkpoint();output=inside(target,relative);output.parent.mkdir(parents=True,exist_ok=True)
            before=digest(source,checkpoint);shutil.copyfile(source,output)
            if digest(output,checkpoint)!=before:raise ValueError('Файл изменился при подготовке комплекта.')
        (target/'README.txt').write_text(GUIDE,encoding='utf-8-sig')
        (target/'START.cmd').write_text('@echo off\r\ncd /d "%~dp0"\r\nstart "" "App\\WinReinstallAssistant.exe" --portable-kit\r\n',encoding='ascii')
        engine.verify(target/'Backup',checkpoint)
        (target/'READY.txt').write_text('Копирование завершено. Прочитайте README.txt.\n',encoding='utf-8')
        return {'path':str(target),'warnings':['После подготовки запустите START.cmd с носителя и повторно проверьте копию до переустановки.']}
    except BaseException:
        (target/'INCOMPLETE.txt').write_text('Комплект не завершён. Не используйте для переустановки.',encoding='utf-8');raise


def hydrate(sources,checkpoint,log):
    from winreinstall.proc import run_streaming
    if not sources:raise ValueError('Сначала выберите личные папки.')
    warnings=[]
    for source in sources:
        checkpoint();root=no_links(Path(source))
        # Reject name-surrogate links before asking Windows to pin the selected tree.
        for _ in walk_files(root,checkpoint):pass
        code=run_streaming([str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/attrib.exe'),'+P','-U',str(root/'*'),'/S','/D'],log)
        if code:warnings.append(str(root)+': запрос локального хранения завершился с ошибкой.')
    warnings.append('Запрос отправлен облачному провайдеру. Дождитесь отметки «всегда доступно» и повторите план копии; готовность байтов проверяется отдельно.')
    return {'path':str(sources[0]),'warnings':warnings}


def network_backup(root,destination,checkpoint,log,progress):
    from winreinstall.safety import fingerprint
    root=no_links(Path(root));destination=no_links(Path(destination))
    manifest,_=engine.verify(root,checkpoint)
    folder=manifest.system_settings.drivers_backup_path
    if manifest.status=='incomplete' or not folder:raise ValueError('Сначала создайте и выберите проверенную копию драйверов.')
    drivers=inside(root,folder)
    groups=[]
    for file in walk_files(drivers,checkpoint):
        if file.suffix.lower()!='.inf':continue
        raw=file.read_bytes()
        text=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8',errors='replace')
        if re.search(r'^\s*Class\s*=\s*Net\s*(?:;.*)?$',text,re.I|re.M) and file.parent not in groups:groups.append(file.parent)
    if not groups:raise ValueError('Сетевые INF класса Net не найдены. Подготовьте драйвер производителя вручную.')
    entries=[]
    for i,group in enumerate(groups,1):
        for file in walk_files(group,checkpoint):
            entries.append({'source':str(file),'relative':f'Personal/NetworkDrivers-{i}/'+file.relative_to(group).as_posix(),'stat':fingerprint(file),'sha256':digest(file,checkpoint)})
    if destination.is_relative_to(root) or root.is_relative_to(destination):raise ValueError('Выберите отдельное хранилище.')
    result=personal.execute({'kind':'personal_backup','target':str(destination/('Network-'+uuid4().hex[:12])),'entries':entries,'folders':[str(p) for p in groups],'bytes':sum(e['stat']['size'] for e in entries)},log,progress,checkpoint)
    result['warnings'].append('Для совместимого ПК: после возврата файлов откройте Диспетчер устройств → обновить сетевой драйвер → поиск на этом компьютере с подпапками. На другом ПК подготовьте драйвер производителя; совместимость не подтверждена.')
    return result
