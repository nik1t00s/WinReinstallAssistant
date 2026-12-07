$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectRoot
try {
    $pythonPath = Join-Path $projectRoot '.build-env\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Сначала подготовьте .build-env по README.md.' }
    & $pythonPath scripts/build_icon.py
    if ($LASTEXITCODE -ne 0) { throw 'Icon build failed.' }
    & npm run dist
    if ($LASTEXITCODE -ne 0) { throw 'Application build failed.' }
    Copy-Item -LiteralPath (Join-Path $projectRoot 'assets\icon.ico') -Destination (Join-Path $projectRoot 'dist\win-unpacked\WinReinstallAssistant.ico')
    $shellObject = New-Object -ComObject WScript.Shell
    $shortcut = $shellObject.CreateShortcut((Join-Path $projectRoot 'WinReinstallAssistant.lnk'))
    $shortcut.TargetPath = Join-Path $projectRoot 'dist\win-unpacked\WinReinstallAssistant.exe'
    $shortcut.WorkingDirectory = $projectRoot
    $shortcut.IconLocation = (Join-Path $projectRoot 'assets\icon.ico') + ',0'
    $shortcut.Description = 'WinReinstallAssistant — программы и настройки для новой Windows'
    $shortcut.Save()
} finally {
    Pop-Location
}
