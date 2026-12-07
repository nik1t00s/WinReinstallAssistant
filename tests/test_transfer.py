from pathlib import Path
import json
import pytest
from backend import transfer,personal,engine


def copied(tmp_path):
    source=tmp_path/'source';source.mkdir();(source/'doc.txt').write_text('hello')
    (source/'empty').mkdir()
    store=tmp_path/'store';store.mkdir()
    plan=personal.plan_backup(store,[source],lambda:None)
    result=personal.execute(plan,lambda _:None,lambda *a:None,lambda:None)
    return plan,Path(result['path'])


def test_empty_directories_and_resume(tmp_path):
    plan,root=copied(tmp_path)
    assert (root/'Personal/Folder-1/empty').is_dir()
    plan['resume']=True
    result=personal.execute(plan,lambda _:None,lambda *a:None,lambda:None)
    assert not result['warnings']
    destination=tmp_path/'restore';destination.mkdir()
    restored=personal.execute(personal.plan_restore(root,destination,lambda:None),lambda _:None,lambda *a:None,lambda:None)
    assert (Path(restored['path'])/'Personal/Folder-1/empty').is_dir()


def test_kit_copies_runtime_and_verified_backup(tmp_path):
    _,root=copied(tmp_path)
    runtime=tmp_path/'runtime';runtime.mkdir();(runtime/'WinReinstallAssistant.exe').write_bytes(b'fake runtime never executed')
    destination=tmp_path/'kits';destination.mkdir()
    result=transfer.prepare_kit(root,destination,runtime,lambda:None)
    kit=Path(result['path'])
    assert (kit/'START.cmd').is_file() and (kit/'README.txt').is_file()
    assert (kit/'App/WinReinstallAssistant.exe').read_bytes()==b'fake runtime never executed'
    engine.verify(kit/'Backup')


def test_kit_rejects_overlap(tmp_path):
    _,root=copied(tmp_path)
    runtime=tmp_path/'runtime';runtime.mkdir();(runtime/'WinReinstallAssistant.exe').touch()
    with pytest.raises(ValueError):transfer.prepare_kit(root,root,runtime,lambda:None)


def test_package_catalog_rejects_untrusted_ids_and_sources(tmp_path):
    from winreinstall.manifest import BackupManifest
    from winreinstall.safety import digest
    export=tmp_path/'winget.json'
    export.write_text(json.dumps({'Sources':[{'SourceDetails':{'Name':'winget'},'Packages':[{'PackageIdentifier':'Git.Git'},{'PackageIdentifier':'--evil'},{'PackageIdentifier':'x;cmd'}]},{'SourceDetails':{'Name':'untrusted'},'Packages':[{'PackageIdentifier':'Foo.Bar'}]}]}))
    manifest=BackupManifest(winget_export_path='winget.json',files={'winget.json':{'size':export.stat().st_size,'sha256':digest(export)}});manifest.save(tmp_path)
    assert transfer.package_ids(tmp_path,lambda:None)==[{'id':'Git.Git','source':'winget'}]


def test_resume_skips_already_verified_file_but_not_modified_source(tmp_path):
    plan,root=copied(tmp_path);plan['resume']=True
    Path(plan['entries'][0]['source']).write_text('changed')
    with pytest.raises(ValueError):personal.execute(plan,lambda _:None,lambda *a:None,lambda:None)


def test_queue_persists_results_and_retries_only_errors(tmp_path,monkeypatch):
    from backend.service import Service
    service=Service(tmp_path/'profile')
    root=tmp_path/'backup';root.mkdir();(root/'manifest.json').write_text('{}')
    service.preferences['restore']=str(root)
    monkeypatch.setattr(transfer,'package_ids',lambda *a:[{'id':'A.App','source':'winget'},{'id':'B.App','source':'winget'}])
    monkeypatch.setattr(transfer.winget_ops,'is_available',lambda:True)
    calls=[]
    def command(args,log):
        calls.append(args)
        return 1 if 'B.App' in args else 0
    monkeypatch.setattr(transfer.winget_ops,'run_streaming',command)
    transfer.install_queue(service,['winget:A.App','winget:B.App'])
    calls.clear()
    result=transfer.install_queue(service,['winget:A.App','winget:B.App'])
    assert len([a for a in calls if a[1]=='install'])==1
    assert result['warnings']


def test_settings_export_uses_only_allowlisted_files(tmp_path,monkeypatch):
    base=tmp_path/'local';roaming=tmp_path/'roaming'
    chrome=base/'Google/Chrome/User Data/Default';chrome.mkdir(parents=True)
    (chrome/'Bookmarks').write_text('bookmarks');(chrome/'Cookies').write_text('private')
    dest=tmp_path/'dest';dest.mkdir()
    monkeypatch.setenv('LOCALAPPDATA',str(base));monkeypatch.setenv('APPDATA',str(roaming))
    result=transfer.settings_backup(dest,lambda:None,lambda _:None,lambda *a:None)
    manifest,_=engine.verify(Path(result['path']))
    assert list(manifest.files)==['Personal/Settings/Chrome/Bookmarks']


@pytest.mark.parametrize("password",["Synthetic-password-3856","Синтетический-пароль-3856"])
def test_encrypted_archive_roundtrip_and_wrong_password(tmp_path,password):
    from backend import vault
    _,root=copied(tmp_path)
    protected=tmp_path/'protected';protected.mkdir()
    archive=vault.protect(root,protected,password,lambda:None)
    output=tmp_path/'output';output.mkdir()
    with pytest.raises(ValueError):vault.unlock(archive['path'],output,'wrong-password',lambda:None)
    result=vault.unlock(archive['path'],output,password,lambda:None)
    assert (Path(result['path'])/'Personal/Folder-1/doc.txt').read_text()=='hello'


@pytest.mark.parametrize('tag,allowed',[(0x9000001a,True),(0x9000301a,True),(0xa0000003,False),(0xa000000c,False)])
def test_cloud_tags_do_not_allow_name_surrogate_links(tmp_path,monkeypatch,tag,allowed):
    from types import SimpleNamespace
    from winreinstall.safety import no_links
    file=tmp_path/'cloud.txt';file.write_text('local bytes')
    original=Path.lstat
    def info(path,*args,**kwargs):
        actual=original(path,*args,**kwargs)
        if path==file:return SimpleNamespace(st_mode=actual.st_mode,st_file_attributes=0x400,st_reparse_tag=tag)
        return actual
    monkeypatch.setattr(Path,'lstat',info)
    if allowed:assert no_links(file)==file
    else:
        with pytest.raises(ValueError):no_links(file)


def test_network_subset_does_not_include_display_drivers(tmp_path):
    from winreinstall.manifest import BackupManifest
    from winreinstall.safety import digest,walk_files
    _,root=copied(tmp_path)
    for name,category in [('net','Net'),('display','Display')]:
        folder=root/'System/Drivers'/name;folder.mkdir(parents=True)
        (folder/'test.inf').write_text('[Version]\nClass = '+category+'\n')
        (folder/'driver.sys').write_bytes(b'synthetic driver never installed')
    manifest=BackupManifest.load(root);manifest.system_settings.drivers_backup_path='System/Drivers'
    manifest.files={p.relative_to(root).as_posix():{'size':p.stat().st_size,'sha256':digest(p)} for p in walk_files(root) if p!=root/'manifest.json'};manifest.save(root)
    output=tmp_path/'output';output.mkdir()
    result=transfer.network_backup(root,output,lambda:None,lambda _:None,lambda *a:None)
    selected=BackupManifest.load(Path(result['path']))
    assert len(selected.files)==2
    assert all('NetworkDrivers-1' in name for name in selected.files)


@pytest.mark.parametrize('policy',['skip','keep_both'])
def test_restore_conflicts_preserve_existing_data(tmp_path,policy):
    _,root=copied(tmp_path)
    output=tmp_path/'output';(output/'Personal/Folder-1').mkdir(parents=True)
    old=output/'Personal/Folder-1/doc.txt';old.write_text('existing')
    result=personal.execute(personal.plan_restore(root,output,lambda:None,policy),lambda _:None,lambda *a:None,lambda:None)
    assert old.read_text()=='existing'
    assert Path(result['path'])==output
    if policy=='keep_both':assert len(list(old.parent.glob('doc-restored-*.txt')))==1
