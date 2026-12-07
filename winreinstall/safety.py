"""Path validation shared by plans, manifests and execution."""
from pathlib import Path, PureWindowsPath
import os
import stat
import hashlib


def no_links(path: Path) -> Path:
    path = Path(os.path.abspath(path))
    for item in [path, *path.parents]:
        if item.exists() or item.is_symlink():
            info = item.lstat()
            cloud=(getattr(info,'st_reparse_tag',0) & 0xffff0fff)==0x9000001a
            if stat.S_ISLNK(info.st_mode) or (getattr(info, 'st_file_attributes', 0) & 0x400 and not cloud):
                raise ValueError('Ссылки и junction не поддерживаются: ' + str(item))
    return path


def inside(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or ':' in relative or '\x00' in relative:
        raise ValueError('Некорректный путь в копии.')
    relative = relative.replace('\\', '/')
    if PureWindowsPath(relative).drive or relative.startswith('/') or any(p in {'..','.'} for p in relative.split('/')):
        raise ValueError('Путь выходит за папку копии: ' + relative)
    base = no_links(root)
    path = no_links(base / relative)
    if path == base or not path.is_relative_to(base):
        raise ValueError('Путь выходит за папку копии: ' + relative)
    return path


def digest(path: Path, checkpoint=lambda: None):
    no_links(path)
    value = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(1024*1024):
            checkpoint()
            value.update(chunk)
    return value.hexdigest()


def fingerprint(path: Path):
    no_links(path)
    info = path.stat()
    if not path.is_file():
        raise ValueError('Ожидался обычный файл: ' + str(path))
    return {'size':info.st_size,'mtime':info.st_mtime_ns,'device':info.st_dev,'inode':info.st_ino}


def walk_files(root: Path, checkpoint=lambda: None):
    root=no_links(root)
    def fail(error):
        raise error
    for directory, folders, files in os.walk(root, followlinks=False, onerror=fail):
        checkpoint()
        for name in folders:
            no_links(Path(directory)/name)
        for name in sorted(files):
            path=no_links(Path(directory)/name)
            if path.is_file():
                yield path
