"""Stable ScriptLauncher entry point for the ready React application."""
from pathlib import Path
import os
import subprocess

def main():
    root=Path(__file__).resolve().parent
    executable=root/'dist/win-unpacked/WinReinstallAssistant.exe'
    if not executable.is_file():raise SystemExit('Сборка не найдена. См. README.md, раздел «Сборка».')
    subprocess.Popen([str(executable)],cwd=root,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)

if __name__=='__main__':main()
