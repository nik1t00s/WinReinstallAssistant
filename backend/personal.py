"""Explicit personal-folder copies. Restore always creates a new isolated directory."""
from pathlib import Path
from datetime import datetime
import shutil
import json
from uuid import uuid4

from . import engine
from winreinstall.manifest import BackupManifest
from winreinstall.safety import no_links, inside, walk_files, fingerprint, digest


def plan_backup(destination, sources, checkpoint):
    destination = no_links(Path(destination))
    if not destination.is_dir() or not sources:
        raise ValueError('Выберите хранилище и хотя бы одну личную папку.')
    roots = [no_links(Path(p)) for p in sources]
    for i, root in enumerate(roots):
        if not root.is_dir() or root.is_relative_to(destination) or destination.is_relative_to(root):
            raise ValueError('Личная папка и хранилище недоступны или вложены друг в друга.')
        if any(root.is_relative_to(other) or other.is_relative_to(root) for other in roots[:i]):
            raise ValueError('Выбранные личные папки пересекаются. Оставьте одну из них.')
    entries = []
    directories = []
    for index, root in enumerate(roots, 1):
        for directory,subdirs,_ in __import__('os').walk(root):
            checkpoint()
            no_links(Path(directory))
            directories.append(f'Personal/Folder-{index}/' if Path(directory)==root else f'Personal/Folder-{index}/'+Path(directory).relative_to(root).as_posix())
            if len(directories)>10000:raise ValueError('Слишком много папок.')
        for path in walk_files(root, checkpoint):
            checkpoint()
            if getattr(path.stat(), 'st_file_attributes', 0) & (0x1000 | 0x40000 | 0x400000):
                raise ValueError('Облачный или автономный файл: сначала сохраните локальное содержимое: ' + str(path))
            entries.append({'source': str(path), 'relative': f'Personal/Folder-{index}/' + path.relative_to(root).as_posix(), 'stat': fingerprint(path), 'sha256': digest(path, checkpoint)})
            if len(entries) > 10000:
                raise ValueError('Больше 10 000 файлов. Разделите копирование на несколько наборов.')
    if not entries and not directories:
        raise ValueError('В выбранных папках нет доступных файлов или каталогов.')
    if len(json.dumps({'files':{e['relative']:{'size':e['stat']['size'],'sha256':e['sha256']} for e in entries},'directories':directories,'personal_folders':[str(p) for p in roots]},ensure_ascii=False).encode('utf-8')) > 7*1024*1024:
        raise ValueError('Слишком большой каталог файлов. Разделите набор на части.')
    required = sum(e['stat']['size'] for e in entries)
    if shutil.disk_usage(destination).free < required + 16 * 1024 * 1024:
        raise ValueError('Недостаточно места для личных файлов.')
    return {'id': uuid4().hex, 'kind': 'personal_backup', 'target': str(destination / ('Personal-' + datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid4().hex[:8])),
            'root': str(destination), 'directories':directories, 'entries': entries, 'folders': [str(p) for p in roots], 'bytes': required, 'file_count': len(entries), 'steps': ['personal'],
            'warnings': ['Сохраняются обычные файлы выбранных папок. Пустые папки и времена файлов сохраняются. ACL, альтернативные потоки и согласованный снимок открытых приложений не сохраняются.']}


def plan_restore(root, destination, checkpoint, policy="new"):
    if policy not in {"new","skip","keep_both"}:raise ValueError("Неизвестная политика конфликтов.")
    root = no_links(Path(root)); destination = no_links(Path(destination))
    if not destination.is_dir() or destination.is_relative_to(root) or root.is_relative_to(destination):
        raise ValueError('Выберите отдельную папку назначения вне копии.')
    manifest, _ = engine.verify(root, checkpoint)
    if manifest.schema_version != 3 or manifest.status == 'incomplete':
        raise ValueError('Нужна завершённая копия личных файлов нового формата.')
    entries = [{'source': str(inside(root, name)), 'relative': name, 'stat': fingerprint(inside(root, name)), 'sha256': entry['sha256']} for name, entry in manifest.files.items() if name.startswith('Personal/')]
    if not entries and not manifest.directories:
        raise ValueError('В копии нет личных файлов.')
    required = sum(e['stat']['size'] for e in entries)
    if shutil.disk_usage(destination).free < required + 16 * 1024 * 1024:
        raise ValueError('Недостаточно места для восстановления.')
    return {'id': uuid4().hex, 'kind': 'personal_restore', 'root': str(root), 'manifest_hash': digest(root / 'manifest.json', checkpoint),
            'policy':policy,'target': str(destination / ('Restored-' + uuid4().hex[:12])) if policy=='new' else str(destination), 'directories':manifest.directories, 'entries': entries, 'file_count': len(entries), 'bytes': required, 'steps': ['personal'],
            'source_warnings': list(manifest.warnings), 'warnings': list(manifest.warnings) + ['Политика конфликтов: '+policy+'. Существующие файлы не заменяются.']}


def execute(plan, log, progress, checkpoint):
    target = no_links(Path(plan['target']))
    restoring = plan['kind'] == 'personal_restore'
    if restoring:
        if digest(Path(plan['root']) / 'manifest.json', checkpoint) != plan['manifest_hash']:
            raise ValueError('Манифест изменился. Подготовьте новый план.')
        engine.verify(Path(plan['root']), checkpoint)
    if shutil.disk_usage(target.parent).free < plan['bytes'] + 16 * 1024 * 1024:
        raise ValueError('Свободного места стало меньше.')
    resume=plan.get('resume',False)
    if resume:
        old=BackupManifest.load(target)
        if old.schema_version!=3 or old.personal_folders!=plan.get('folders',[]):raise ValueError('Неверная копия для продолжения.')
    else:target.mkdir(exist_ok=restoring and plan.get('policy','new')!='new')
    manifest = BackupManifest(schema_version=3, status='incomplete')
    warnings = list(plan.get('source_warnings', []))
    if not restoring:
        manifest.personal_folders = plan['folders']
        manifest.directories = plan.get('directories',[])
        manifest.save(target)
    try:
        for directory in plan.get('directories',[]):
            checkpoint();inside(target,directory).mkdir(parents=True,exist_ok=True)
        for index, entry in enumerate(plan['entries']):
            checkpoint(); progress(index, len(plan['entries']), 'personal')
            try:
                output=inside(target,entry['relative'])
                if restoring and output.exists():
                    if plan.get('policy')=='skip':
                        warnings.append('Существующий файл пропущен: '+entry['relative']);continue
                    if plan.get('policy')=='keep_both':
                        output=inside(target,str(Path(entry['relative']).with_name(output.stem+'-restored-'+uuid4().hex[:8]+output.suffix)))
                        warnings.append('Файл сохранён рядом: '+str(output.relative_to(target)))
                if not (resume and output.is_file() and digest(output,checkpoint)==entry['sha256'] and fingerprint(Path(entry['source']))==entry['stat']):
                    engine.copy_checked(Path(entry['source']), output, entry, checkpoint)
                shutil.copystat(Path(entry['source']),output,follow_symlinks=False)
                manifest.files[entry['relative']] = {'size': entry['stat']['size'], 'sha256': entry['sha256']}
            except (OSError, ValueError) as exc:
                message = entry['relative'] + ': ' + str(exc)
                warnings.append(message); log(message)
        checkpoint()
        if not restoring:
            manifest.warnings = warnings
            manifest.status = 'partial' if warnings else 'complete'
            manifest.save(target)
            engine.verify(target, checkpoint)
        progress(len(plan['entries']), len(plan['entries']), 'personal')
        return {'path': str(target), 'warnings': warnings, 'saved_count': len(manifest.files)}
    except BaseException:
        if not restoring:
            manifest.status = 'incomplete'; manifest.save(target)
        raise
