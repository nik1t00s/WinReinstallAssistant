from pathlib import Path
import json
import os
import shutil
import threading
import time
import pytest

from backend import engine
from backend.service import Service
from winreinstall.manifest import BackupManifest,InstallerEntry
from winreinstall.safety import inside,digest,no_links
from winreinstall import admin,winget_ops,system_settings as system

def backup(folders,selected=None):
    source,destination=folders
    plan=engine.prepare_backup(destination,[source],selected or {'installers':True})
    result=engine.run_backup(plan,lambda _:None,lambda *args:None,lambda:None)
    return Path(result['path']),result

def test_copy_and_manifest_integrity(folders):
    root,result=backup(folders)
    manifest,actual=engine.verify(root)
    assert len(manifest.installers)==1 and len(actual)==1
    assert manifest.status=='complete'
    path=inside(root,manifest.installers[0].backup_path)
    assert path.read_bytes()==(folders[0]/'installer.exe').read_bytes()

def test_backups_are_separate_and_never_overwrite(folders):
    first,_=backup(folders);second,_=backup(folders)
    assert first!=second and (first/'manifest.json').is_file()
    engine.verify(first);engine.verify(second)

def test_deduplication_is_by_content(folders):
    source,dest=folders
    shutil.copy2(source/'installer.exe',source/'duplicate.msi')
    plan=engine.prepare_backup(dest,[source],{'installers':True})
    assert plan['duplicates']==1
    root,result=backup(folders)
    assert len(result['manifest']['installers'])==1

def test_source_changed_after_plan_is_blocked(folders):
    source,dest=folders
    plan=engine.prepare_backup(dest,[source],{'installers':True})
    (source/'installer.exe').write_bytes(b'changed')
    with pytest.raises(ValueError,match='Источник изменился'):
        engine.run_backup(plan,print,lambda *args:None,lambda:None)
    assert not Path(plan['target']).exists()

def test_same_size_modified_content_is_detected(folders):
    source,dest=folders
    path=source/'installer.exe';info=path.stat()
    plan=engine.prepare_backup(dest,[source],{'installers':True})
    path.write_bytes(b'X'*info.st_size);os.utime(path,ns=(info.st_atime_ns,info.st_mtime_ns))
    result=engine.run_backup(plan,lambda _:None,lambda *args:None,lambda:None)
    assert result['manifest']['status']=='partial'
    assert result['manifest']['installers']==[]

@pytest.mark.parametrize('relative',['../outside.exe','C:/outside.exe','C:outside.exe','\\\\server\\file','/root/file','System/../../outside','file:stream','./file'])
def test_inside_rejects_escape_and_ads(tmp_path,relative):
    with pytest.raises(ValueError):inside(tmp_path,relative)

@pytest.mark.parametrize('nested',[True,False])
def test_source_destination_overlap_rejected(tmp_path,nested):
    root=tmp_path/'root';root.mkdir();child=root/'child';child.mkdir()
    with pytest.raises(ValueError,match='друг внутри друга'):
        engine.prepare_backup(child if nested else root,[root if nested else child],{'installers':True})

def test_corrupt_and_missing_files_are_rejected(folders):
    root,result=backup(folders)
    file=inside(root,result['manifest']['installers'][0]['backup_path'])
    file.write_bytes(b'bad')
    with pytest.raises(ValueError,match='Проверка копии'):engine.verify(root)
    file.unlink()
    with pytest.raises(ValueError,match='отсутствует'):engine.verify(root)

def test_unlisted_file_is_rejected(folders):
    root,_=backup(folders);(root/'unlisted.exe').write_bytes(b'not in manifest')
    with pytest.raises(ValueError,match='отсутствует в манифесте'):engine.verify(root)

def test_junction_is_not_scanned_or_loaded(tmp_path,folders):
    import subprocess
    target=tmp_path/'target';target.mkdir();link=folders[0]/'link'
    result=subprocess.run(['cmd','/c','mklink','/J',str(link),str(target)],capture_output=True)
    assert result.returncode==0
    try:
        with pytest.raises(ValueError,match='junction'):engine.prepare_backup(folders[1],[folders[0]],{'installers':True})
    finally:os.rmdir(link)

def test_cancel_marks_copy_incomplete(folders):
    source,dest=folders
    plan=engine.prepare_backup(dest,[source],{'installers':True})
    count=0
    def checkpoint():
        nonlocal count
        count+=1
        if count>2:raise engine.Cancelled()
    with pytest.raises(engine.Cancelled):engine.run_backup(plan,lambda _:None,lambda *args:None,checkpoint)
    assert BackupManifest.load(Path(plan['target'])).status=='incomplete'

def taskbar_backup(tmp_path,monkeypatch):
    source=tmp_path/'old-taskbar';source.mkdir();(source/'Own.lnk').write_bytes(b'SYNTHETIC SHORTCUT')
    destination=tmp_path/'backups';destination.mkdir()
    monkeypatch.setattr(system,'_taskbar_pins_source',lambda:source)
    plan=engine.prepare_backup(destination,[],{'taskbar':True})
    result=engine.run_backup(plan,lambda _:None,lambda *args:None,lambda:None)
    return Path(result['path'])

def test_restore_taskbar_uses_selected_verified_files_and_no_overwrite(tmp_path,monkeypatch):
    root=taskbar_backup(tmp_path,monkeypatch)
    dest=tmp_path/'restored';dest.mkdir();(dest/'Own.lnk').write_bytes(b'KEEP')
    monkeypatch.setattr(system,'_taskbar_pins_source',lambda:dest)
    plan=engine.prepare_restore(root,{'taskbar':True})
    result=engine.run_restore(plan,lambda _:None,lambda *args:None,lambda:None)
    assert (dest/'Own.lnk').read_bytes()==b'KEEP'
    assert result['warnings']

def test_manifest_changed_after_restore_preview_is_blocked(tmp_path,monkeypatch):
    root=taskbar_backup(tmp_path,monkeypatch)
    plan=engine.prepare_restore(root,{'taskbar':True})
    (root/'manifest.json').write_text((root/'manifest.json').read_text(encoding='utf-8')+' ',encoding='utf-8')
    with pytest.raises(ValueError,match='Манифест изменился'):engine.run_restore(plan,print,lambda *args:None,lambda:None)

def test_system_export_failure_is_partial_not_success(tmp_path,monkeypatch):
    monkeypatch.setattr(winget_ops,'is_available',lambda:True)
    monkeypatch.setattr(winget_ops,'export_packages',lambda *args:False)
    dest=tmp_path/'backup';dest.mkdir()
    plan=engine.prepare_backup(dest,[],{'winget':True})
    result=engine.run_backup(plan,lambda _:None,lambda *args:None,lambda:None)
    assert result['manifest']['status']=='partial' and result['warnings']

def test_wifi_passwords_are_explicit(tmp_path,monkeypatch):
    calls=[]
    def command(args,log):
        calls.append(args);directory=Path(next(arg[7:] for arg in args if arg.startswith('folder=')))
        (directory/'fake.xml').write_text('<synthetic/>');return 0
    monkeypatch.setattr(engine,'run_streaming',command)
    dest=tmp_path/'backup';dest.mkdir()
    plan=engine.prepare_backup(dest,[],{'wifi':True})
    engine.run_backup(plan,lambda _:None,lambda *args:None,lambda:None)
    assert 'key=clear' not in calls[0]
    with pytest.raises(ValueError,match='права'):engine.prepare_backup(dest,[],{'wifi':True,'wifi_passwords':True})
    monkeypatch.setattr(admin,'is_admin',lambda:True)
    plan=engine.prepare_backup(dest,[],{'wifi':True,'wifi_passwords':True})
    result=engine.run_backup(plan,lambda _:None,lambda *args:None,lambda:None)
    assert 'key=clear' in calls[1] and result['manifest']['wifi_passwords']

def test_winget_import_returns_false_on_error(tmp_path,monkeypatch):
    path=tmp_path/'packages.json';path.write_text('{}')
    monkeypatch.setattr(winget_ops,'run_streaming',lambda *args:5)
    assert winget_ops.import_packages(path,lambda _:None) is False

def test_legacy_requires_explicit_trust(tmp_path,monkeypatch):
    root=taskbar_backup(tmp_path,monkeypatch);path=root/'manifest.json'
    data=json.loads(path.read_text(encoding='utf-8'));data.pop('schema_version');data.pop('files')
    path.write_text(json.dumps(data),encoding='utf-8')
    with pytest.raises(ValueError,match='старого формата'):engine.prepare_restore(root,{'taskbar':True})
    assert engine.prepare_restore(root,{'taskbar':True},True)['legacy'] is True

def wait(service):
    if service.thread:service.thread.join(10)
    assert not service.busy()
    return service.snapshot()

def test_service_plan_persistence_and_installer_integrity(folders,tmp_path):
    service=Service(tmp_path/'profile')
    service.dispatch('configure',{'destination':str(folders[1]),'source':str(folders[0]),'selected':{key:key=='installers' for key in service.preferences['selected']}})
    service.dispatch('prepare_backup');state=wait(service)
    assert state['plan'] and state['plan']['installer_count']==1
    identifier=state['plan']['id']
    service.dispatch('execute',{'id':identifier});state=wait(service)
    assert state['job']['status']=='done'
    service.dispatch('configure',{'restore':state['job']['result']['path']})
    service.dispatch('inspect');wait(service)
    installer=service.dispatch('installer',{'index':0})
    Path(installer['path']).write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='Контрольная сумма'):service.dispatch('installer',{'index':0})
    assert len(Service(tmp_path/'profile').history)==1

def test_changed_configuration_invalidates_plan(folders,tmp_path):
    service=Service(tmp_path/'profile')
    service.dispatch('configure',{'destination':str(folders[1]),'selected':{key:key=='registry' for key in service.preferences['selected']}})
    service.dispatch('prepare_backup');state=wait(service)
    identifier=state['plan']['id']
    service.dispatch('configure',{'selected':{'wallpaper':True}})
    with pytest.raises(ValueError,match='устарел'):service.dispatch('execute',{'id':identifier})

def test_corrupt_preferences_are_not_overwritten(tmp_path):
    profile=tmp_path/'profile';profile.mkdir();path=profile/'preferences.json';path.write_text('BROKEN')
    service=Service(profile)
    with pytest.raises(ValueError):service.dispatch('configure',{'selected':{'registry':False}})
    assert path.read_text()=='BROKEN'

def test_busy_operations_and_shutdown_are_blocked(tmp_path):
    service=Service(tmp_path/'profile');release=threading.Event()
    service.start('test',lambda:release.wait(5))
    try:
        with pytest.raises(ValueError):service.dispatch('shutdown')
        with pytest.raises(ValueError):service.dispatch('prepare_backup')
    finally:release.set();service.thread.join(5)
