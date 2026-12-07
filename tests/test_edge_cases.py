from pathlib import Path
import json
import threading
import pytest
from backend import engine
from backend.service import Service
from winreinstall import winget_ops,system_settings
from winreinstall.manifest import BackupManifest

@pytest.mark.parametrize('data',[{'hostname':{}},{'status':'pretend'},{'wifi_passwords':'true'},{'warnings':[{}]},{'winget_package_count':-1},{'system_settings':{'drivers_count':-3}},{'registry_programs':[{'name':{},'version':'','publisher':''}]}])
def test_invalid_manifest_types_are_rejected(tmp_path,data):
    (tmp_path/'manifest.json').write_text(json.dumps(data),encoding='utf-8')
    with pytest.raises(ValueError):BackupManifest.load(tmp_path)

def test_no_old_winget_export_is_deleted(tmp_path):
    target=tmp_path/'packages.json';target.write_text('KEEP')
    with pytest.raises(FileExistsError):winget_ops.export_packages(target,print)
    assert target.read_text()=='KEEP'

def test_standalone_wifi_export_does_not_request_clear_passwords(tmp_path,monkeypatch):
    args=[]
    def fake(command,log):args.extend(command);return 0
    monkeypatch.setattr(system_settings,'run_streaming',fake)
    system_settings.backup_wifi_profiles(tmp_path/'wifi',lambda _:None)
    assert 'key=clear' not in args

def test_insufficient_space_before_preview(folders,monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(engine.shutil,'disk_usage',lambda _:SimpleNamespace(free=1))
    with pytest.raises(ValueError,match='Недостаточно'):engine.prepare_backup(folders[1],[folders[0]],{'installers':True})

def test_disk_space_rechecked_before_execution(folders,monkeypatch):
    from types import SimpleNamespace
    plan=engine.prepare_backup(folders[1],[folders[0]],{'installers':True})
    monkeypatch.setattr(engine.shutil,'disk_usage',lambda _:SimpleNamespace(free=1))
    with pytest.raises(ValueError,match='Свободного места'):engine.run_backup(plan,print,lambda *args:None,lambda:None)
    assert not Path(plan['target']).exists()

def test_cancellation_is_cooperative_and_blocks_further_steps(tmp_path):
    service=Service(tmp_path/'profile');started=threading.Event();release=threading.Event()
    def work():
        started.set();release.wait(3);service.checkpoint();pytest.fail('Step after cancellation must not run')
    service.start('test',work);assert started.wait(3)
    service.dispatch('cancel');release.set();service.thread.join(3)
    assert service.snapshot()['job']['status']=='cancelled'
    assert service.dispatch('shutdown') is True

def test_history_error_does_not_hide_successful_operation(tmp_path,monkeypatch):
    service=Service(tmp_path/'profile')
    def fail(*args):raise PermissionError('synthetic write error')
    monkeypatch.setattr(service,'save',fail)
    service.start('backup',lambda:{'path':str(tmp_path),'warnings':[]})
    service.thread.join(3)
    state=service.snapshot()
    assert state['job']['status']=='done'
    assert 'журнал' in state['job']['result']['warnings'][0]

def test_corrupt_history_is_preserved(tmp_path):
    (tmp_path/'history.json').write_text('BROKEN',encoding='utf-8')
    service=Service(tmp_path)
    with pytest.raises(ValueError):service.dispatch('prepare_backup')
    assert (tmp_path/'history.json').read_text()=='BROKEN'
