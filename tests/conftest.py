import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

@pytest.fixture(autouse=True)
def no_real_system_operations(monkeypatch,tmp_path):
    from backend import engine
    from winreinstall import registry_scan,system_settings,winget_ops,admin
    monkeypatch.setattr(registry_scan,'list_installed_programs',lambda:[])
    monkeypatch.setattr(winget_ops,'is_available',lambda:False)
    monkeypatch.setattr(admin,'is_admin',lambda:False)
    monkeypatch.setattr(system_settings,'_taskbar_pins_source',lambda:tmp_path/'fake-taskbar')
    def forbidden(*args,**kwargs):raise AssertionError('Real system command blocked in tests')
    monkeypatch.setattr(engine,'run_streaming',forbidden)
    monkeypatch.setattr(winget_ops,'run_streaming',forbidden)
    monkeypatch.setattr(system_settings,'run_streaming',forbidden)
    monkeypatch.setattr(system_settings,'get_current_wallpaper_path',lambda:None)
    monkeypatch.setattr(system_settings,'restore_wallpaper',forbidden)

@pytest.fixture
def folders(tmp_path):
    source=tmp_path/'source';destination=tmp_path/'backups'
    source.mkdir();destination.mkdir()
    (source/'installer.exe').write_bytes(b'OWN NON EXECUTABLE TEST CONTENT')
    return source,destination
