from pathlib import Path
import pytest
from backend import personal, engine


@pytest.fixture
def folders(tmp_path):
    source=tmp_path/'Документы'; source.mkdir()
    (source/'manifest.json').write_text('personal document',encoding='utf-8')
    (source/'письмо.txt').write_text('текст',encoding='utf-8')
    dest=tmp_path/'backup'; dest.mkdir()
    restored=tmp_path/'other-user'; restored.mkdir()
    return source,dest,restored


def run(plan):
    return personal.execute(plan,lambda _:None,lambda *args:None,lambda:None)


def backup(folders):
    source,dest,_=folders
    return run(personal.plan_backup(dest,[source],lambda:None))


def test_roundtrip_new_user_and_existing_files_are_preserved(folders):
    source,_,restored=folders
    (restored/'письмо.txt').write_text('existing',encoding='utf-8')
    result=backup(folders)
    manifest,_=engine.verify(Path(result['path']))
    assert manifest.schema_version==3 and len(manifest.files)==2
    plan=personal.plan_restore(result['path'],restored,lambda:None)
    output=run(plan)
    assert (Path(output['path'])/'Personal/Folder-1/manifest.json').read_text()=='personal document'
    assert (restored/'письмо.txt').read_text()=='existing'
    second=run(personal.plan_restore(result['path'],restored,lambda:None))
    assert second['path']!=output['path']


def test_corruption_blocks_restore(folders):
    result=backup(folders)
    (Path(result['path'])/'Personal/Folder-1/письмо.txt').write_text('corrupt')
    with pytest.raises(ValueError):personal.plan_restore(result['path'],folders[2],lambda:None)


def test_changed_source_is_reported_partial(folders):
    source,dest,_=folders
    plan=personal.plan_backup(dest,[source],lambda:None)
    (source/'письмо.txt').write_text('changed')
    result=run(plan)
    manifest,_=engine.verify(Path(result['path']))
    assert result['warnings'] and manifest.status=='partial' and len(manifest.files)==1


def test_overlap_and_nested_sources_rejected(folders):
    source,dest,_=folders
    nested=source/'child';nested.mkdir()
    for target,sources in [(source,[source]),(dest,[source,nested])]:
        with pytest.raises(ValueError):personal.plan_backup(target,sources,lambda:None)


def test_changed_manifest_blocks_execution(folders):
    result=backup(folders)
    plan=personal.plan_restore(result['path'],folders[2],lambda:None)
    manifest=Path(result['path'])/'manifest.json'
    manifest.write_text(manifest.read_text()+' ')
    with pytest.raises(ValueError):run(plan)
    assert not Path(plan['target']).exists()


def test_cancel_keeps_incomplete_copy(folders):
    source,dest,_=folders
    plan=personal.plan_backup(dest,[source],lambda:None)
    def stop():raise engine.Cancelled('stop')
    with pytest.raises(engine.Cancelled):personal.execute(plan,lambda _:None,lambda *args:None,stop)
    with pytest.raises(ValueError):personal.plan_restore(plan['target'],folders[2],lambda:None)


def test_existing_target_is_never_removed_on_exclusive_copy_failure(folders):
    from winreinstall.safety import fingerprint,digest
    source,_,restored=folders
    original=source/'письмо.txt'; target=restored/'keep.txt'; target.write_text('KEEP')
    with pytest.raises(FileExistsError):
        engine.copy_checked(original,target,{'stat':fingerprint(original),'sha256':digest(original)},lambda:None)
    assert target.read_text()=='KEEP'
