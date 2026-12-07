"""Запуск внешних команд (winget/netsh/dism/pnputil) с построчным выводом в лог."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
from typing import Callable

LogFn = Callable[[str], None]

_CREATE_NO_WINDOW = 0x08000000


def _oem_encoding() -> str:
    """Кодировка консольного вывода легаси-утилит (dism, robocopy) — обычно не UTF-8."""
    try:
        return f"cp{ctypes.windll.kernel32.GetOEMCP()}"
    except Exception:
        return "cp866"


def _decode(raw: bytes) -> str:
    """Пытается декодировать вывод внешней команды — современные утилиты (winget,
    netsh) обычно пишут в UTF-8, легаси-утилиты (dism) — в OEM-кодировке консоли."""
    for enc in ("utf-8", _oem_encoding(), "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def run_streaming(args: list[str], log: LogFn, cwd: str | None = None) -> int:
    """Запускает процесс и построчно передаёт stdout/stderr в log(). Возвращает код возврата."""
    log(f"$ {' '.join(args)}")
    try:
        proc = subprocess.Popen(
            args,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except FileNotFoundError:
        log(f"Команда не найдена: {args[0]}")
        return -1

    assert proc.stdout is not None
    for raw_line in proc.stdout:
        line = _decode(raw_line).rstrip("\r\n")
        if line:
            log(line)
    proc.wait()
    return proc.returncode


def run_capture(args: list[str], cwd: str | None = None, timeout: float | None = None) -> tuple[int, str]:
    """Запускает процесс и возвращает (код возврата, весь stdout+stderr одной строкой)."""
    try:
        result = subprocess.run(
            args,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return result.returncode, _decode(result.stdout or b"")
    except FileNotFoundError:
        return -1, f"Команда не найдена: {args[0]}"
    except subprocess.TimeoutExpired:
        return -1, "Превышено время ожидания команды"


def command_exists(name: str) -> bool:
    return shutil.which(name) is not None
