from copy import deepcopy
import json

import pytest

from backend import readiness
from backend.service import Service


@pytest.fixture
def inventory():
    return {
        'os': {'SystemDrive': 'C:'}, 'disks': [
            {'id': 'system', 'bus': 'NVMe'}, {'id': 'external', 'bus': 'USB'}],
        'volumes': [
            {'id': 'system:1', 'disk_id': 'system', 'mounts': ['C:\\'], 'filesystem': 'NTFS'},
            {'id': 'system:2', 'disk_id': 'system', 'mounts': ['D:\\'], 'filesystem': 'NTFS'},
            {'id': 'external:1', 'disk_id': 'external', 'mounts': ['E:\\', 'C:\\Mount\\External\\'], 'filesystem': 'NTFS'}],
        'destination': {'path': 'E:\\Backup', 'writable': True, 'error': None}, 'issues': [],
    }


def preparation(target='disk:system'):
    return {'scenario': 'clean', 'erase_target': target, 'checks': {key: True for key in readiness.CHECKS}}


def codes(result):
    return {r['code'] for r in result['risks']}


def test_same_disk_different_partition_is_not_independent(inventory):
    inventory['destination']['path'] = 'D:\\Backup'
    result = readiness.assess(inventory, preparation('volume:system:1'), 'D:\\Backup')
    assert result['status'] == 'attention'
    assert {'same_physical_disk', 'system_disk'} <= codes(result)
    result = readiness.assess(inventory, preparation(), 'D:\\Backup')
    assert result['status'] == 'blocked'
    assert 'erase_collision' in codes(result)


def test_same_volume_and_whole_external_disk_collisions(inventory):
    for target in ('volume:external:1', 'disk:external'):
        result = readiness.assess(inventory, preparation(target), 'E:\\Backup')
        assert result['status'] == 'blocked'
        assert 'erase_collision' in codes(result)


def test_external_copy_review_does_not_claim_windows_is_ready(inventory):
    assert readiness.assess(inventory, preparation(), 'E:\\Backup')['status'] == 'reviewed'
    settings = preparation()
    settings['checks']['personal_files'] = False
    assert 'personal_files' in codes(readiness.assess(inventory, settings, 'E:\\Backup'))


def test_mount_folder_uses_longest_prefix_and_boundary(inventory):
    assert readiness.locate_volume(inventory, 'c:\\mount\\external\\backup')['id'] == 'external:1'
    assert readiness.locate_volume(inventory, 'C:\\Mount\\ExternalOther\\backup')['id'] == 'system:1'
    assert readiness.locate_volume(inventory, '\\\\server\\backup') is None


def test_unknown_and_changed_storage_cannot_be_reviewed(inventory):
    assert readiness.assess(None, preparation(), 'E:\\Backup')['status'] == 'attention'
    result = readiness.assess(inventory, preparation('disk:removed'), 'Z:\\Backup')
    assert {'missing_target', 'unknown_storage', 'stale_destination'} <= codes(result)
    inventory['disks'][1]['bus'] = 'Spaces'
    assert 'unknown_storage' in codes(readiness.assess(inventory, preparation(), 'E:\\Backup'))


def test_write_failure_and_fat32_are_reported(inventory):
    inventory['destination'].update(writable=False, error='Нет записи')
    inventory['volumes'][2]['filesystem'] = 'FAT32'
    result = readiness.assess(inventory, preparation(), 'E:\\Backup')
    assert result['status'] == 'blocked'
    assert {'not_writable', 'fat32'} <= codes(result)


def test_old_scan_and_full_destination_are_not_ready(inventory):
    inventory['checked_at'] = '2000-01-01T00:00:00+00:00'
    inventory['destination']['free'] = 0
    result = readiness.assess(inventory, preparation(), 'E:\\Backup')
    assert result['status'] == 'blocked'
    assert {'old_scan', 'low_space'} <= codes(result)


def test_unavailable_bitlocker_and_missing_target_are_not_success(inventory):
    inventory['issues'] = ['BitLocker неизвестен']
    result = readiness.assess(inventory, preparation(''), 'E:\\Backup')
    assert {'inventory', 'no_erase_target'} <= codes(result)
    assert result['status'] == 'attention'


def test_probe_removes_owned_file_and_leaves_existing_files(tmp_path):
    existing = tmp_path / 'personal.txt'
    existing.write_text('keep')
    result = readiness.probe_destination(str(tmp_path))
    assert result['writable'] and result['free'] > 0
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_text() == 'keep'
    assert not readiness.probe_destination(str(tmp_path / 'missing'))['writable']


def test_normalization_projects_only_non_secret_fields():
    raw = {'disks': [{'Number': 0, 'Size': 100, 'UniqueId': 'PRIVATE-ID', 'FriendlyName': 'SSD', 'BusType': 'NVMe'}],
           'volumes': [{'DiskNumber': 0, 'PartitionNumber': 1, 'AccessPaths': ['C:\\', '\\\\?\\Volume{foo}\\']}],
           'encryption': [{'MountPoint': 'C:', 'Protection': 'Off', 'Status': 'FullyEncrypted', 'KeyProtector': 'SECRET'}]}
    normalized = readiness.normalize(raw)
    serialized = json.dumps(normalized)
    assert 'SECRET' not in serialized and 'PRIVATE-ID' not in serialized
    assert normalized['encryption'][0]['status'] == 'FullyEncrypted'
    assert normalized['volumes'][0]['mounts'] == ['C:\\']
    assert normalized['network_up'] is None


@pytest.mark.parametrize('value', [{'checks': {'accounts': 1}}, {'checks': {'secret': True}}, {'scenario': []}, {'erase_target': 1}, {'unknown': True}])
def test_invalid_preparation_is_rejected(value):
    with pytest.raises(ValueError):
        readiness.validate_preparation(value)


def test_old_preferences_and_manual_checks_survive_restart(tmp_path):
    old = {'sources': [], 'selected': {}, 'destination': ''}
    (tmp_path / 'preferences.json').write_text(json.dumps(old))
    service = Service(tmp_path)
    assert service.readiness is None
    service.dispatch('configure_preparation', {'checks': {'accounts': True}})
    restarted = Service(tmp_path)
    assert restarted.preferences['preparation']['checks']['accounts']
    assert not restarted.preferences['preparation']['checks']['personal_files']
    assert restarted.snapshot()['assessment']['status'] == 'attention'


def test_scan_failure_clears_old_inventory(tmp_path, monkeypatch, inventory):
    service = Service(tmp_path)
    service.readiness = deepcopy(inventory)
    def failed(_, checkpoint):
        raise OSError('Unavailable')
    monkeypatch.setattr(readiness, 'scan', failed)
    service.dispatch('scan_readiness')
    service.thread.join(5)
    assert service.job['status'] == 'error'
    assert service.snapshot()['readiness'] is None


def test_readiness_scan_never_runs_on_bootstrap(tmp_path, monkeypatch):
    def forbidden():
        raise AssertionError('No implicit scan')
    monkeypatch.setattr(readiness, 'collect_inventory', forbidden)
    service = Service(tmp_path)
    assert service.dispatch('bootstrap')['readiness'] is None


def test_cancelled_inventory_does_not_start_destination_probe(monkeypatch):
    from backend.engine import Cancelled
    cancelled = False
    def collect():
        nonlocal cancelled
        cancelled = True
        return {}
    def checkpoint():
        if cancelled:
            raise Cancelled('Stopped')
    def forbidden(_):
        raise AssertionError('Probe must not run after cancellation')
    monkeypatch.setattr(readiness, 'collect_inventory', collect)
    monkeypatch.setattr(readiness, 'probe_destination', forbidden)
    with pytest.raises(Cancelled):
        readiness.scan('E:\\Backup', checkpoint)
