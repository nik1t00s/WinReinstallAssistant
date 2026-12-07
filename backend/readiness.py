"""Read-only Windows inventory and conservative preparation assessment.

No recovery keys, product keys, network addresses or document contents are read.
Only the explicitly selected destination receives a short-lived write probe.
"""
from __future__ import annotations

import base64
import ctypes
from datetime import datetime
import hashlib
import json
import ntpath
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from winreinstall.safety import no_links

CHECKS = {
    'personal_files': 'Личные файлы сохранены отдельно и открываются из копии.',
    'accounts': 'Есть доступ к аккаунтам, паролям и средствам двухфакторного входа.',
    'licenses': 'Нужные лицензии и способ активации проверены; редакция Windows известна.',
    'recovery_key': 'Ключи BitLocker проверены и доступны отдельно от стираемого диска, либо шифрование проверено и не используется.',
    'installation_media': 'Установочный носитель подготовлен; его создание не уничтожит резервную копию.',
    'network_driver': 'Есть способ подключиться к сети или сетевой драйвер для установки без интернета.',
}
SCENARIOS = {'clean', 'replace', 'other', 'repair'}
DEFAULT = {'scenario': 'clean', 'erase_target': '', 'checks': {key: False for key in CHECKS}}

# Fixed code, never interpolated with renderer input. Explicit projections avoid secrets.
INVENTORY_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$issues = [System.Collections.Generic.List[string]]::new()
$osInfo = $null; $computer = $null; $disks = @(); $volumes = @(); $encryption = @(); $network = $null
try { $osInfo = Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,OSArchitecture,SystemDrive } catch { $issues.Add('Не удалось прочитать сведения о Windows.') }
try { $computer = Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model } catch { $issues.Add('Не удалось определить модель ПК.') }
try {
  $disks = @(Get-Disk | Select-Object Number,FriendlyName,Size,@{n='BusType';e={[string]$_.BusType}},@{n='PartitionStyle';e={[string]$_.PartitionStyle}},UniqueId)
  $volumes = @(foreach ($partition in @(Get-Partition)) {
    $volume = $null
    try { $volume = $partition | Get-Volume -ErrorAction Stop } catch {}
    [pscustomobject]@{
      DiskNumber = $partition.DiskNumber; PartitionNumber = $partition.PartitionNumber
      AccessPaths = @($partition.AccessPaths); Size = $partition.Size; Offset = $partition.Offset
      Label = $volume.FileSystemLabel; FileSystem = [string]$volume.FileSystemType
      Free = $volume.SizeRemaining; VolumeId = $volume.UniqueId
    }
  })
} catch { $issues.Add('Карта дисков недоступна или неполна. Физический носитель нельзя считать проверенным.') }
try {
  $encryption = @(Get-CimInstance -Namespace 'root/CIMV2/Security/MicrosoftVolumeEncryption' -ClassName Win32_EncryptableVolume -Property DriveLetter,ProtectionStatus,ConversionStatus | ForEach-Object {
    $protection = switch ($_.ProtectionStatus) { 0 {'Off'} 1 {'On'} default {'Unknown'} }
    $status = switch ($_.ConversionStatus) { 0 {'FullyDecrypted'} 1 {'FullyEncrypted'} 2 {'EncryptionInProgress'} 3 {'DecryptionInProgress'} 4 {'EncryptionPaused'} 5 {'DecryptionPaused'} default {'Unknown'} }
    [pscustomobject]@{MountPoint=$_.DriveLetter; Protection=$protection; Status=$status}
  })
}
catch { $issues.Add('Состояние BitLocker неизвестно: проверьте шифрование и ключи вручную.') }
try { $network = @(Get-NetAdapter -Physical | Select-Object @{n='Status';e={[string]$_.Status}}) }
catch { $issues.Add('Состояние сетевых адаптеров неизвестно.') }
$activation = $null; $devices = $null
try { $activation = [bool](@(Get-CimInstance SoftwareLicensingProduct -Filter "ApplicationID='55c92734-d682-4d71-983e-d6ec3f16059f' AND LicenseStatus=1" -Property LicenseStatus).Count) } catch {}
try { $devices = @(Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode <> 0' -Property Name,ConfigManagerErrorCode | Select-Object Name,ConfigManagerErrorCode) } catch {}
[pscustomobject]@{ activation=$activation; devices=$devices; os=$osInfo; computer=$computer; disks=@($disks); volumes=@($volumes); encryption=@($encryption); network=$network; issues=@($issues) } | ConvertTo-Json -Depth 6 -Compress
"""


def _list(value):
    return value if isinstance(value, list) else []


def _number(value):
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else None


def normalize(raw):
    """Project raw PowerShell output; discard unique device identifiers after hashing."""
    if not isinstance(raw, dict):
        raise ValueError('Некорректный ответ диагностики.')
    disks = []
    for disk in _list(raw.get('disks')):
        number = _number(disk.get('Number'))
        if number is None:
            continue
        identity = str(disk.get('UniqueId') or '')
        disks.append({'id': hashlib.sha256((identity + '|' + str(number) + '|' + str(disk.get('Size')) + '|' + str(disk.get('FriendlyName'))).encode()).hexdigest()[:24],
                      'number': number, 'model': str(disk.get('FriendlyName') or 'Неизвестная модель'),
                      'size': _number(disk.get('Size')), 'bus': str(disk.get('BusType') or 'Unknown'),
                      'style': str(disk.get('PartitionStyle') or 'Unknown')})
    volumes = []
    for volume in _list(raw.get('volumes')):
        disk = next((d for d in disks if d['number'] == volume.get('DiskNumber')), None)
        if not disk:
            continue
        mounts = [p for p in _list(volume.get('AccessPaths')) if isinstance(p, str) and not p.startswith('\\\\?\\')]
        partition = _number(volume.get('PartitionNumber'))
        if partition is None:
            continue
        volume_identity = str(volume.get('VolumeId') or f"{partition}:{volume.get('Offset')}:{volume.get('Size')}")
        volumes.append({'id': disk['id'] + ':' + hashlib.sha256(volume_identity.encode()).hexdigest()[:16], 'disk_id': disk['id'],
                        'partition': partition, 'mounts': mounts, 'label': str(volume.get('Label') or ''),
                        'filesystem': str(volume.get('FileSystem') or 'Unknown'), 'size': _number(volume.get('Size')),
                        'free': _number(volume.get('Free'))})
    system = raw.get('os') or {}
    computer = raw.get('computer') or {}
    return {'activation':raw.get('activation') if type(raw.get('activation')) is bool else None,'device_errors':None if raw.get('devices') is None else [{'name':str(d.get('Name') or 'Устройство'),'code':d.get('ConfigManagerErrorCode')} for d in _list(raw.get('devices'))],'os': {k: str(system.get(k) or 'Неизвестно') for k in ('Caption', 'Version', 'BuildNumber', 'OSArchitecture', 'SystemDrive')},
            'computer': ' '.join(str(computer.get(k) or '') for k in ('Manufacturer', 'Model')).strip() or 'Неизвестно',
            'disks': disks, 'volumes': volumes,
            'encryption': [{'mount': str(e.get('MountPoint') or ''), 'protection': str(e.get('Protection') or 'Unknown'), 'status': str(e.get('Status') or 'Unknown')} for e in _list(raw.get('encryption'))],
            'network_up': None if raw.get('network') is None else any(n.get('Status') == 'Up' for n in _list(raw.get('network'))),
            'issues': [str(i) for i in _list(raw.get('issues'))]}


def collect_inventory():
    if os.name != 'nt':
        raise OSError('Диагностика доступна только в Windows.')
    executable = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    encoded = base64.b64encode(INVENTORY_SCRIPT.encode('utf-16le')).decode('ascii')
    result = subprocess.run([str(executable), '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                            capture_output=True, timeout=55, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise OSError('Не удалось получить сведения Windows. Системные настройки не изменялись.')
    inventory = normalize(json.loads(result.stdout.decode('utf-8-sig')))
    firmware = ctypes.c_uint()
    ok = ctypes.windll.kernel32.GetFirmwareType(ctypes.byref(firmware))
    inventory['firmware'] = {1: 'BIOS', 2: 'UEFI'}.get(firmware.value, 'Неизвестно') if ok else 'Неизвестно'
    return inventory


def probe_destination(destination):
    if not destination:
        return {'path': '', 'writable': False, 'free': None, 'error': 'Выберите папку для резервной копии.'}
    try:
        root = no_links(Path(destination))
        if not root.is_dir():
            raise OSError('Папка недоступна.')
        # A uniquely named owned file is removed by TemporaryFile even on write failure.
        with tempfile.TemporaryFile(prefix='.wra-probe-', dir=root) as stream:
            stream.write(b'WinReinstallAssistant write probe')
            stream.flush()
            os.fsync(stream.fileno())
        return {'path': str(root), 'writable': True, 'free': shutil.disk_usage(root).free, 'error': None}
    except (OSError, ValueError):
        return {'path': destination, 'writable': False, 'free': None, 'error': 'Папка недоступна для записи. Проверьте подключение носителя и права доступа.'}


def scan(destination, checkpoint=lambda: None):
    checkpoint()
    inventory = collect_inventory()
    checkpoint()
    inventory.update(checked_at=datetime.now().astimezone().isoformat(timespec='seconds'), destination=probe_destination(destination))
    checkpoint()
    return inventory


def locate_volume(inventory, path):
    if not path or path.startswith('\\\\'):
        return None
    normalized = ntpath.normcase(ntpath.abspath(path)).rstrip('\\') + '\\'
    matches = []
    for volume in inventory['volumes']:
        for mount in volume['mounts']:
            prefix = ntpath.normcase(ntpath.abspath(mount)).rstrip('\\') + '\\'
            if normalized.startswith(prefix):
                matches.append((len(prefix), volume))
    return max(matches, key=lambda item: item[0])[1] if matches else None


def assess(inventory, preparation, destination):
    risks = []
    def add(code, level, message):
        risks.append({'code': code, 'level': level, 'message': message})
    if not inventory:
        add('not_scanned', 'attention', 'Запустите проверку: сведения о дисках ещё не получены.')
        return {'status': 'attention', 'risks': risks, 'destination_volume': None}
    probe = inventory['destination']
    if inventory.get('checked_at'):
        try:
            age = (datetime.now().astimezone() - datetime.fromisoformat(inventory['checked_at'])).total_seconds()
        except (ValueError, TypeError):
            age = 901
        if age > 900 or age < -60:
            add('old_scan', 'attention', 'Проверке больше 15 минут или изменились часы. Обновите сведения о носителях перед продолжением.')
    if probe['path'] != destination:
        add('stale_destination', 'attention', 'Папка копии изменилась. Повторите проверку.')
    elif not probe['writable']:
        add('not_writable', 'blocked', probe['error'])
    elif probe.get('free') is not None and probe['free'] < 16 * 1024 * 1024:
        add('low_space', 'blocked', 'На носителе осталось меньше 16 МБ. Выберите другое хранилище или освободите место вручную.')
    volume = locate_volume(inventory, destination)
    disk = next((d for d in inventory['disks'] if volume and d['id'] == volume['disk_id']), None)
    if not volume or not disk or disk['bus'] in {'Spaces', 'Virtual', 'File Backed Virtual', 'Unknown'}:
        add('unknown_storage', 'attention', 'Независимость физического носителя не подтверждена. Для сети, виртуальных и составных дисков проверьте её вручную.')
    target = preparation['erase_target']
    targets = {**{'disk:' + d['id']: ('disk', d['id']) for d in inventory['disks']},
               **{'volume:' + v['id']: ('volume', v['id']) for v in inventory['volumes']}}
    selected = targets.get(target)
    if preparation['scenario'] in {'clean', 'replace'} and not selected:
        add('no_erase_target', 'attention', 'Укажите диск или раздел, который собираетесь очистить. Если его ещё нет, проверку пересечения завершить нельзя.')
    if target and not selected:
        add('missing_target', 'attention', 'Ранее выбранный диск не найден. Выберите его заново после обновления списка.')
    if selected and volume:
        kind, identity = selected
        collision = (kind == 'disk' and identity == volume['disk_id']) or (kind == 'volume' and identity == volume['id'])
        if collision:
            add('erase_collision', 'blocked', 'Резервная копия находится на диске или разделе, который вы собираетесь очистить. Выберите другое хранилище.')
        elif kind == 'volume':
            erased = next(v for v in inventory['volumes'] if v['id'] == identity)
            if erased['disk_id'] == volume['disk_id']:
                add('same_physical_disk', 'attention', 'Разделы разные, но физический диск один. Удаление всех его разделов уничтожит и копию; нужна независимая копия.')
    system_volume = locate_volume(inventory, inventory['os']['SystemDrive'] + '\\')
    if system_volume and volume and system_volume['disk_id'] == volume['disk_id']:
        add('system_disk', 'attention', 'Копия хранится на физическом диске текущей Windows. Другой раздел не защищает от очистки или отказа всего диска.')
    if volume and volume['filesystem'].upper() == 'FAT32':
        add('fat32', 'attention', 'На FAT32 нельзя сохранить один файл размером 4 ГБ или больше. Проверьте состав копии или выберите другой носитель.')
    for issue in inventory['issues']:
        add('inventory', 'attention', issue)
    for key, label in CHECKS.items():
        if not preparation['checks'].get(key):
            add(key, 'attention', label)
    return {'status': 'blocked' if any(r['level'] == 'blocked' for r in risks) else 'attention' if risks else 'reviewed',
            'risks': risks, 'destination_volume': volume['id'] if volume else None}


def validate_preparation(value):
    if not isinstance(value, dict) or set(value) - set(DEFAULT):
        raise ValueError('Неверные параметры подготовки.')
    if 'scenario' in value and (not isinstance(value['scenario'], str) or value['scenario'] not in SCENARIOS):
        raise ValueError('Неизвестный сценарий переустановки.')
    if 'erase_target' in value and (not isinstance(value['erase_target'], str) or len(value['erase_target']) > 100):
        raise ValueError('Неверный диск назначения.')
    if 'checks' in value and (not isinstance(value['checks'], dict) or set(value['checks']) - set(CHECKS) or any(type(v) is not bool for v in value['checks'].values())):
        raise ValueError('Неверные отметки подготовки.')
    return value
