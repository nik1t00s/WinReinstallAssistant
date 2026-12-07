"""Бэкап/восстановление системных настроек: обои, закреплённые ярлыки, Wi-Fi, драйверы."""
from __future__ import annotations

import ctypes
import os
import shutil
from pathlib import Path

from .proc import LogFn, run_streaming

SPI_GETDESKWALLPAPER = 0x0073
SPI_SETDESKWALLPAPER = 0x0014
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02


# ---------------------------------------------------------------- wallpaper

def get_current_wallpaper_path() -> Path | None:
    buf = ctypes.create_unicode_buffer(260)
    ok = ctypes.windll.user32.SystemParametersInfoW(SPI_GETDESKWALLPAPER, 260, buf, 0)
    if not ok or not buf.value:
        return None
    path = Path(buf.value)
    return path if path.exists() else None


def backup_wallpaper(dest_dir: Path, log: LogFn) -> str | None:
    src = get_current_wallpaper_path()
    if not src:
        log("Обои: текущий файл обоев не найден, пропущено")
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"wallpaper{src.suffix or '.jpg'}"
    try:
        shutil.copy2(src, dest)
        log(f"Обои сохранены: {src}")
        return str(dest)
    except OSError as exc:
        log(f"Не удалось скопировать обои: {exc}")
        return None


def restore_wallpaper(backup_file: Path, log: LogFn) -> bool:
    if not backup_file.exists():
        log("Файл обоев из бэкапа не найден")
        return False
    ok = ctypes.windll.user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER, 0, str(backup_file), SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
    )
    if ok:
        log("Обои восстановлены")
    else:
        log("Не удалось установить обои")
    return bool(ok)


# ----------------------------------------------------------- taskbar pins

def _taskbar_pins_source() -> Path:
    appdata = os.environ.get("APPDATA", "")
    return Path(appdata) / "Microsoft" / "Internet Explorer" / "Quick Launch" / "User Pinned" / "TaskBar"


def backup_taskbar_pins(dest_dir: Path, log: LogFn) -> int:
    src = _taskbar_pins_source()
    if not src.exists():
        log("Закреплённые на панели задач ярлыки не найдены, пропущено")
        return 0
    shutil.copytree(src, dest_dir, dirs_exist_ok=True)
    count = sum(1 for p in dest_dir.glob("*.lnk"))
    log(f"Сохранено закреплённых ярлыков: {count}")
    return count


def restore_taskbar_pins(backup_dir: Path, log: LogFn) -> int:
    if not backup_dir.exists():
        log("Бэкап закреплённых ярлыков не найден")
        return 0
    dest = _taskbar_pins_source()
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    for item in backup_dir.glob("*.lnk"):
        target = dest / item.name
        from .safety import no_links
        no_links(item); no_links(target)
        if target.exists():
            log("Существующий ярлык пропущен: " + item.name)
            continue
        with item.open("rb") as source, target.open("xb") as output:
            shutil.copyfileobj(source, output)
        count += 1
    log(f"Восстановлено ярлыков: {count}. На Windows 11 может потребоваться закрепить их вручную заново — "
        f"новая панель задач не всегда подхватывает файлы автоматически.")
    return count


# ---------------------------------------------------------------- wi-fi

def backup_wifi_profiles(dest_dir: Path, log: LogFn, include_passwords: bool = False) -> int:
    dest_dir.mkdir(parents=True, exist_ok=True)
    code = run_streaming(
        ["netsh", "wlan", "export", "profile", f"folder={dest_dir}"] + (["key=clear"] if include_passwords else []),
        log,
    )
    count = len(list(dest_dir.glob("*.xml")))
    if code != 0 and count == 0:
        log("Экспорт Wi-Fi профилей не удался — см. причину в строках выше "
            "(нужны права администратора либо на этом компьютере нет Wi-Fi-адаптера/службы)")
    else:
        log(f"Сохранено Wi-Fi профилей: {count}" + (" (содержат пароли открытым текстом)" if include_passwords else " (без экспорта открытых паролей)"))
    return count


def restore_wifi_profiles(backup_dir: Path, log: LogFn) -> int:
    if not backup_dir.exists():
        log("Бэкап Wi-Fi профилей не найден")
        return 0
    count = 0
    for xml_file in backup_dir.glob("*.xml"):
        code = run_streaming(["netsh", "wlan", "add", "profile", f"filename={xml_file}"], log)
        if code == 0:
            count += 1
    log(f"Восстановлено Wi-Fi профилей: {count}")
    return count


# --------------------------------------------------------------- drivers

def backup_drivers(dest_dir: Path, log: LogFn) -> int:
    dest_dir.mkdir(parents=True, exist_ok=True)
    code = run_streaming(
        ["dism", "/online", "/export-driver", f"/destination:{dest_dir}"],
        log,
    )
    count = sum(1 for _ in dest_dir.rglob("*.inf"))
    if code != 0 and count == 0:
        log("Экспорт драйверов не удался — см. причину в строках выше (обычно нужны права администратора)")
    else:
        log(f"Сохранено сторонних драйверов: {count}")
    return count


def restore_drivers(backup_dir: Path, log: LogFn) -> bool:
    if not backup_dir.exists():
        log("Бэкап драйверов не найден")
        return False
    code = run_streaming(
        ["pnputil", "/add-driver", str(backup_dir / "*.inf"), "/subdirs", "/install"],
        log,
    )
    if code == 0:
        log("Драйверы установлены")
    else:
        log("Установка драйверов завершилась с ошибкой — см. причину в строках выше (обычно нужны права администратора)")
    return code == 0
