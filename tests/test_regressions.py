import json
from pathlib import Path
import pytest
from winreinstall.manifest import BackupManifest

def test_backup_roundtrip(tmp_path):
    manifest=BackupManifest(winget_export_path="winget-packages.json")
    manifest.save(tmp_path)
    assert BackupManifest.load(tmp_path).winget_export_path=="winget-packages.json"

@pytest.mark.parametrize("path",["../outside.exe","C:/outside.exe","System/../../outside.exe"])
def test_manifest_cannot_restore_files_outside_backup(tmp_path,path):
    (tmp_path/"manifest.json").write_text(json.dumps({"winget_export_path":path}),encoding="utf-8")
    with pytest.raises(ValueError): BackupManifest.load(tmp_path)
