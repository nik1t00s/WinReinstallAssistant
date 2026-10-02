"""Поиск и копирование установочных файлов (.exe/.msi) в бэкап."""
from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Callable

from .manifest import InstallerEntry

INSTALLER_EXTENSIONS = {".exe", ".msi"}

ProgressFn = Callable[[int, int, str], None]  # (текущий, всего, имя файла)


def _sanitize(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    return name.strip() or "root"


def find_installers(source_folders: list[Path]) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for folder in source_folders:
        if not folder.exists() or not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in INSTALLER_EXTENSIONS:
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            found.append(path)
    return found


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def copy_installers(
    source_folders: list[Path],
    installers_dir: Path,
    log: Callable[[str], None],
    progress: ProgressFn | None = None,
) -> list[InstallerEntry]:
    installers_dir.mkdir(parents=True, exist_ok=True)
    files = find_installers(source_folders)
    total = len(files)
    log(f"Найдено установочных файлов: {total}")

    entries: list[InstallerEntry] = []
    seen_hashes: dict[str, str] = {}

    for i, src in enumerate(files, start=1):
        if progress:
            progress(i, total, src.name)
        try:
            root_name = _sanitize(src.parts[-2] if len(src.parts) > 1 else "root")
            dest_dir = installers_dir / root_name
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_name = src.name
            dest_path = dest_dir / dest_name
            counter = 1
            while dest_path.exists():
                dest_path = dest_dir / f"{dest_path.stem}_{counter}{dest_path.suffix}"
                counter += 1

            sha256 = _sha256_of(src)
            if sha256 in seen_hashes:
                log(f"Пропущен дубликат: {src.name} (уже есть {seen_hashes[sha256]})")
                continue

            shutil.copy2(src, dest_path)
            seen_hashes[sha256] = dest_path.name
            entries.append(
                InstallerEntry(
                    original_path=str(src),
                    backup_path=str(dest_path.relative_to(installers_dir.parent)),
                    size_bytes=dest_path.stat().st_size,
                    sha256=sha256,
                )
            )
            log(f"Скопирован: {src}")
        except OSError as exc:
            log(f"Ошибка копирования {src}: {exc}")

    return entries
