"""Чтение списка установленных программ из реестра Windows (Uninstall-ветки)."""
from __future__ import annotations

import winreg

from .manifest import RegistryProgram

_UNINSTALL_KEYS = [
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
]


def _read_value(key, name: str, default: str = "") -> str:
    try:
        value, _ = winreg.QueryValueEx(key, name)
        return str(value)
    except FileNotFoundError:
        return default


def _read_dword(key, name: str, default: int = 0) -> int:
    try:
        value, _ = winreg.QueryValueEx(key, name)
        return int(value)
    except (FileNotFoundError, ValueError, TypeError):
        return default


def list_installed_programs() -> list[RegistryProgram]:
    """Возвращает список программ, видимых в «Программы и компоненты»."""
    programs: dict[str, RegistryProgram] = {}

    for hive, subkey_path in _UNINSTALL_KEYS:
        try:
            root = winreg.OpenKey(hive, subkey_path)
        except OSError:
            continue
        with root:
            index = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(root, subkey_name) as subkey:
                        name = _read_value(subkey, "DisplayName")
                        if not name:
                            continue
                        if _read_dword(subkey, "SystemComponent") == 1:
                            continue
                        if _read_value(subkey, "ParentKeyName"):
                            continue  # компонент другого пакета, а не отдельная программа
                        version = _read_value(subkey, "DisplayVersion")
                        publisher = _read_value(subkey, "Publisher")
                        programs[name.lower()] = RegistryProgram(
                            name=name, version=version, publisher=publisher
                        )
                except OSError:
                    continue

    return sorted(programs.values(), key=lambda p: p.name.lower())
