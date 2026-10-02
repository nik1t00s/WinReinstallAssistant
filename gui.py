"""GUI приложения WinReinstallAssistant на PySide6."""
from __future__ import annotations

import os
import sys
from desktop_theme import apply_theme
import traceback
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSettings, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QFileDialog, QFrame, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QTabWidget,
    QVBoxLayout, QWidget,
)

from winreinstall import admin, restore_runner, winget_ops
from winreinstall.backup_runner import BackupOptions, run_backup
from winreinstall.manifest import BackupManifest
from winreinstall.restore_runner import RestoreOptions

ORG_NAME = "WinReinstallAssistant"
APP_NAME = "WinReinstallAssistant"
DEFAULT_BACKUP_DIR = r"D:\WindowsBackup"


def default_downloads_folder() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Downloads"


def open_in_explorer(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606


class BackupWorker(QThread):
    log = Signal(str)
    progress = Signal(int, int, str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, options: BackupOptions):
        super().__init__()
        self.options = options

    def run(self):
        try:
            manifest = run_backup(
                self.options,
                log=lambda s: self.log.emit(s),
                progress=lambda cur, total, name: self.progress.emit(cur, total, name),
            )
            self.finished_ok.emit(manifest)
        except Exception:
            self.failed.emit(traceback.format_exc())


class RestoreWorker(QThread):
    log = Signal(str)
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(self, options: RestoreOptions, manifest: BackupManifest):
        super().__init__()
        self.options = options
        self.manifest = manifest

    def run(self):
        try:
            restore_runner.run_restore(
                self.options, self.manifest, log=lambda s: self.log.emit(s)
            )
            self.finished_ok.emit()
        except Exception:
            self.failed.emit(traceback.format_exc())


class AdminBanner(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(
            "background-color: #4a3b00; border: 1px solid #a67c00; border-radius: 4px;"
        )
        layout = QHBoxLayout(self)
        label = QLabel(
            "Запущено без прав администратора. Wi-Fi пароли и драйверы не будут "
            "сохранены/восстановлены без повышенных прав."
        )
        label.setWordWrap(True)
        layout.addWidget(label, stretch=1)
        btn = QPushButton("Перезапустить от имени администратора")
        btn.clicked.connect(self._relaunch)
        layout.addWidget(btn)

    def _relaunch(self):
        if admin.relaunch_as_admin():
            QApplication.quit()
        else:
            QMessageBox.warning(self, APP_NAME, "Не удалось запросить права администратора.")


class BackupTab(QWidget):
    def __init__(self, settings: QSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.worker: Optional[BackupWorker] = None

        layout = QVBoxLayout(self)

        dir_row = QHBoxLayout()
        dir_row.addWidget(QLabel("Папка бэкапа:"))
        self.dir_edit = QLineEdit(self.settings.value("backup_dir", DEFAULT_BACKUP_DIR))
        dir_row.addWidget(self.dir_edit, stretch=1)
        browse_btn = QPushButton("Обзор...")
        browse_btn.clicked.connect(self._browse_backup_dir)
        dir_row.addWidget(browse_btn)
        layout.addLayout(dir_row)

        options_box = QGroupBox("Что бэкапить")
        options_layout = QVBoxLayout(options_box)

        self.winget_check = QCheckBox("Программы (winget export) — рекомендуется")
        self.winget_check.setChecked(True)
        options_layout.addWidget(self.winget_check)

        self.installers_check = QCheckBox("Установочные файлы (.exe/.msi) из папок:")
        self.installers_check.setChecked(True)
        options_layout.addWidget(self.installers_check)

        self.folders_list = QListWidget()
        self.folders_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.folders_list.setMaximumHeight(90)
        saved_folders = self.settings.value("installer_folders", [])
        if not saved_folders:
            saved_folders = [str(default_downloads_folder())]
        for f in saved_folders:
            self.folders_list.addItem(f)
        options_layout.addWidget(self.folders_list)

        folders_btn_row = QHBoxLayout()
        add_folder_btn = QPushButton("Добавить папку...")
        add_folder_btn.clicked.connect(self._add_folder)
        remove_folder_btn = QPushButton("Убрать выбранное")
        remove_folder_btn.clicked.connect(self._remove_folder)
        folders_btn_row.addWidget(add_folder_btn)
        folders_btn_row.addWidget(remove_folder_btn)
        folders_btn_row.addStretch(1)
        options_layout.addLayout(folders_btn_row)

        self.system_check = QCheckBox(
            "Настройки системы и сети (обои, закреплённые ярлыки, Wi-Fi профили, драйверы)"
        )
        self.system_check.setChecked(True)
        options_layout.addWidget(self.system_check)

        layout.addWidget(options_box)

        self.start_btn = QPushButton("Начать бэкап")
        self.start_btn.clicked.connect(self._start_backup)
        layout.addWidget(self.start_btn)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1)
        layout.addWidget(self.progress_bar)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        layout.addWidget(self.log_view, stretch=1)

        open_folder_btn = QPushButton("Открыть папку с бэкапом")
        open_folder_btn.clicked.connect(
            lambda: open_in_explorer(Path(self.dir_edit.text().strip() or DEFAULT_BACKUP_DIR))
        )
        layout.addWidget(open_folder_btn)

    def _browse_backup_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Выберите папку для бэкапа", self.dir_edit.text())
        if d:
            self.dir_edit.setText(d)

    def _add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Выберите папку с установщиками")
        if d:
            self.folders_list.addItem(d)

    def _remove_folder(self):
        for item in self.folders_list.selectedItems():
            self.folders_list.takeItem(self.folders_list.row(item))

    def _log(self, text: str):
        self.log_view.appendPlainText(text)

    def _start_backup(self):
        backup_dir_text = self.dir_edit.text().strip()
        if not backup_dir_text:
            QMessageBox.warning(self, APP_NAME, "Укажите папку для бэкапа.")
            return
        backup_dir = Path(backup_dir_text)

        folders = [Path(self.folders_list.item(i).text()) for i in range(self.folders_list.count())]

        self.settings.setValue("backup_dir", backup_dir_text)
        self.settings.setValue("installer_folders", [str(f) for f in folders])

        options = BackupOptions(
            backup_dir=backup_dir,
            include_winget=self.winget_check.isChecked(),
            include_installers=self.installers_check.isChecked(),
            installer_source_folders=folders,
            include_system_settings=self.system_check.isChecked(),
        )

        self.log_view.clear()
        self.start_btn.setEnabled(False)
        self.progress_bar.setRange(0, 0)

        self.worker = BackupWorker(options)
        self.worker.log.connect(self._log)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_progress(self, current: int, total: int, name: str):
        if total > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(current)

    def _on_finished(self, manifest: BackupManifest):
        self.start_btn.setEnabled(True)
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(1)
        self._log("")
        self._log("=== Бэкап завершён ===")
        self._log(f"Программ через winget: {manifest.winget_package_count}")
        self._log(f"Всего программ в реестре: {len(manifest.registry_programs)}")
        self._log(f"Установщиков скопировано: {len(manifest.installers)}")
        if not manifest.winget_available:
            self._log(
                "ВНИМАНИЕ: winget не найден — установите App Installer из Microsoft Store, "
                "иначе список программ для авто-восстановления будет пустым."
            )
        QMessageBox.information(self, APP_NAME, "Бэкап завершён.")

    def _on_failed(self, error: str):
        self.start_btn.setEnabled(True)
        self.progress_bar.setRange(0, 1)
        self._log("ОШИБКА:")
        self._log(error)
        QMessageBox.critical(self, APP_NAME, "Во время бэкапа произошла ошибка. Подробности в логе.")


class RestoreTab(QWidget):
    def __init__(self, settings: QSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.worker: Optional[RestoreWorker] = None
        self.manifest: Optional[BackupManifest] = None
        self.backup_dir: Optional[Path] = None

        layout = QVBoxLayout(self)

        dir_row = QHBoxLayout()
        dir_row.addWidget(QLabel("Папка бэкапа:"))
        self.dir_edit = QLineEdit(self.settings.value("backup_dir", DEFAULT_BACKUP_DIR))
        dir_row.addWidget(self.dir_edit, stretch=1)
        browse_btn = QPushButton("Обзор...")
        browse_btn.clicked.connect(self._browse_backup_dir)
        dir_row.addWidget(browse_btn)
        load_btn = QPushButton("Загрузить")
        load_btn.clicked.connect(self._load_manifest)
        dir_row.addWidget(load_btn)
        layout.addLayout(dir_row)

        self.info_label = QLabel("Бэкап не загружен.")
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)

        options_box = QGroupBox("Что восстановить")
        options_layout = QVBoxLayout(options_box)
        self.winget_check = QCheckBox("Программы (winget import)")
        self.wallpaper_check = QCheckBox("Обои рабочего стола")
        self.taskbar_check = QCheckBox("Закреплённые ярлыки на панели задач")
        self.wifi_check = QCheckBox("Wi-Fi профили")
        self.drivers_check = QCheckBox("Драйверы")
        for cb in (self.winget_check, self.wallpaper_check, self.taskbar_check, self.wifi_check, self.drivers_check):
            cb.setChecked(True)
            cb.setEnabled(False)
            options_layout.addWidget(cb)
        layout.addWidget(options_box)

        self.restore_btn = QPushButton("Восстановить выбранное")
        self.restore_btn.setEnabled(False)
        self.restore_btn.clicked.connect(self._start_restore)
        layout.addWidget(self.restore_btn)

        installers_box = QGroupBox("Установочные файлы из бэкапа")
        installers_layout = QVBoxLayout(installers_box)
        self.installers_list = QListWidget()
        installers_layout.addWidget(self.installers_list)
        installer_btn_row = QHBoxLayout()
        open_installer_btn = QPushButton("Открыть установщик")
        open_installer_btn.clicked.connect(self._open_selected_installer)
        open_folder_installer_btn = QPushButton("Показать в папке")
        open_folder_installer_btn.clicked.connect(self._open_selected_installer_folder)
        installer_btn_row.addWidget(open_installer_btn)
        installer_btn_row.addWidget(open_folder_installer_btn)
        installer_btn_row.addStretch(1)
        installers_layout.addLayout(installer_btn_row)
        layout.addWidget(installers_box)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        layout.addWidget(self.log_view, stretch=1)

    def _browse_backup_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Выберите папку с бэкапом", self.dir_edit.text())
        if d:
            self.dir_edit.setText(d)

    def _log(self, text: str):
        self.log_view.appendPlainText(text)

    def _load_manifest(self):
        backup_dir = Path(self.dir_edit.text().strip())
        manifest_path = backup_dir / "manifest.json"
        if not manifest_path.exists():
            QMessageBox.warning(self, APP_NAME, f"Файл manifest.json не найден в {backup_dir}")
            return
        try:
            manifest = restore_runner.load_manifest(backup_dir)
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, f"Не удалось прочитать бэкап: {exc}")
            return

        self.manifest = manifest
        self.backup_dir = backup_dir
        self.settings.setValue("backup_dir", str(backup_dir))

        info = (
            f"Бэкап от {manifest.created_at} (компьютер: {manifest.hostname})\n"
            f"Программ через winget: {manifest.winget_package_count}\n"
            f"Всего программ в реестре на момент бэкапа: {len(manifest.registry_programs)} "
            f"(если нужной программы нет среди winget-пакетов — установите её вручную)\n"
            f"Установщиков в бэкапе: {len(manifest.installers)}"
        )
        self.info_label.setText(info)

        self.winget_check.setEnabled(bool(manifest.winget_export_path))
        self.winget_check.setChecked(bool(manifest.winget_export_path))
        self.wallpaper_check.setEnabled(bool(manifest.system_settings.wallpaper_backup_path))
        self.wallpaper_check.setChecked(bool(manifest.system_settings.wallpaper_backup_path))
        self.taskbar_check.setEnabled(bool(manifest.system_settings.taskbar_pins_backup_path))
        self.taskbar_check.setChecked(bool(manifest.system_settings.taskbar_pins_backup_path))
        self.wifi_check.setEnabled(bool(manifest.system_settings.wifi_profiles_backup_path))
        self.wifi_check.setChecked(bool(manifest.system_settings.wifi_profiles_backup_path))
        self.drivers_check.setEnabled(bool(manifest.system_settings.drivers_backup_path))
        self.drivers_check.setChecked(bool(manifest.system_settings.drivers_backup_path))

        self.installers_list.clear()
        for entry in manifest.installers:
            item = QListWidgetItem(f"{entry.backup_path}  ({entry.size_bytes / 1_048_576:.1f} МБ)")
            item.setData(Qt.ItemDataRole.UserRole, entry.backup_path)
            self.installers_list.addItem(item)

        self.restore_btn.setEnabled(True)
        self._log(f"Бэкап загружен: {backup_dir}")

    def _selected_installer_path(self) -> Optional[Path]:
        item = self.installers_list.currentItem()
        if not item or not self.backup_dir:
            return None
        rel = item.data(Qt.ItemDataRole.UserRole)
        return self.backup_dir / rel

    def _open_selected_installer(self):
        path = self._selected_installer_path()
        if path:
            restore_runner.open_installer(path, self._log)
        else:
            QMessageBox.information(self, APP_NAME, "Выберите установщик в списке.")

    def _open_selected_installer_folder(self):
        path = self._selected_installer_path()
        if path:
            restore_runner.open_in_explorer(path)
        else:
            QMessageBox.information(self, APP_NAME, "Выберите установщик в списке.")

    def _start_restore(self):
        if not self.manifest or not self.backup_dir:
            return
        options = RestoreOptions(
            backup_dir=self.backup_dir,
            restore_winget=self.winget_check.isChecked(),
            restore_wallpaper=self.wallpaper_check.isChecked(),
            restore_taskbar_pins=self.taskbar_check.isChecked(),
            restore_wifi=self.wifi_check.isChecked(),
            restore_drivers=self.drivers_check.isChecked(),
        )
        self.restore_btn.setEnabled(False)
        self.worker = RestoreWorker(options, self.manifest)
        self.worker.log.connect(self._log)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_finished(self):
        self.restore_btn.setEnabled(True)
        QMessageBox.information(self, APP_NAME, "Восстановление завершено. Подробности в логе.")

    def _on_failed(self, error: str):
        self.restore_btn.setEnabled(True)
        self._log("ОШИБКА:")
        self._log(error)
        QMessageBox.critical(self, APP_NAME, "Во время восстановления произошла ошибка. Подробности в логе.")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WinReinstallAssistant — бэкап и восстановление перед переустановкой Windows")
        self.resize(1040, 860)

        settings = QSettings(ORG_NAME, APP_NAME)

        central = QWidget()
        layout = QVBoxLayout(central)

        if not admin.is_admin():
            layout.addWidget(AdminBanner())

        if not winget_ops.is_available():
            warn = QLabel(
                "winget не найден в системе. Установите «App Installer» из Microsoft Store, "
                "чтобы бэкап и восстановление программ работали автоматически."
            )
            warn.setWordWrap(True)
            warn.setStyleSheet("color: #d9822b; font-weight: bold;")
            layout.addWidget(warn)

        tabs = QTabWidget()
        tabs.addTab(BackupTab(settings), "Бэкап")
        tabs.addTab(RestoreTab(settings), "Восстановление")
        layout.addWidget(tabs)

        self.setCentralWidget(central)

    def closeEvent(self, event):
        workers = [getattr(widget, "worker", None) for widget in self.findChildren(QWidget)]
        if any(worker is not None and worker.isRunning() for worker in workers):
            QMessageBox.information(self, "Операция выполняется", "Дождитесь завершения обработки перед закрытием окна.")
            event.ignore()
            return
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    window = MainWindow()
    apply_theme(window, 'Windows · новый старт', 'Сохраните важное. Верните рабочее окружение после переустановки.', ())
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
