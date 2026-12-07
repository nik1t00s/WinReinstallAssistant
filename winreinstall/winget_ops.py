"""Экспорт и импорт списка программ через winget."""
from __future__ import annotations

import json
from pathlib import Path

from .proc import LogFn, command_exists, run_streaming


def is_available() -> bool:
    return command_exists("winget")


def export_packages(export_path: Path, log: LogFn) -> bool:
    """Экспортирует список установленных через winget программ в JSON-файл."""
    export_path.parent.mkdir(parents=True, exist_ok=True)
    if export_path.exists():
        raise FileExistsError("Файл экспорта уже существует. Выберите новую папку копии.")
    code = run_streaming(
        [
            "winget", "export",
            "-o", str(export_path),
            "--accept-source-agreements",
        ],
        log,
    )
    return code == 0 and export_path.exists()


def count_packages(export_path: Path) -> int:
    try:
        data = json.loads(export_path.read_text(encoding="utf-8"))
    except Exception:
        return 0
    total = 0
    for source in data.get("Sources", []):
        total += len(source.get("Packages", []))
    return total


def import_packages(export_path: Path, log: LogFn) -> bool:
    """Устанавливает программы из ранее экспортированного JSON-файла."""
    if not export_path.exists():
        log(f"Файл экспорта не найден: {export_path}")
        return False
    code = run_streaming(
        [
            "winget", "import",
            "-i", str(export_path),
            "--accept-package-agreements",
            "--accept-source-agreements",
            "--ignore-versions",
        ],
        log,
    )
    if code != 0:
        log(f"winget import завершился с кодом {code} (часть пакетов могла быть пропущена, например уже установленные)")
    return code == 0
