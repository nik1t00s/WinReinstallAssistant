"""Проверка и запрос прав администратора."""
from __future__ import annotations

import ctypes
import sys
import subprocess


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    """Перезапускает текущий скрипт с правами администратора (UAC).

    Возвращает True, если запрос на повышение был отправлен (текущий процесс
    должен завершиться после вызова), False при ошибке.
    """
    try:
        params = subprocess.list2cmdline(sys.argv[1:] if getattr(sys,"frozen",False) else sys.argv)
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, None, 1
        )
        # ShellExecuteW возвращает значение > 32 при успехе
        return ret > 32
    except Exception:
        return False
