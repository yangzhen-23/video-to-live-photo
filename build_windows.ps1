# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
param(
    [switch]$SkipInstall,
    [string]$PythonPath
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$oldQtPlatform = $env:QT_QPA_PLATFORM
$oldCache = $env:PYINSTALLER_CONFIG_DIR
$oldUtf8 = $env:PYTHONUTF8
try {
    $env:PYTHONUTF8 = '1'
    $env:QT_QPA_PLATFORM = 'offscreen'
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot 'build\pyinstaller-cache'
    if (-not $PythonPath) {
        $PythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $PythonPath)) {
            python -m venv .venv
            if ($LASTEXITCODE -ne 0) { throw 'Could not create the build environment' }
        }
    }
    $venvPython = (Resolve-Path -LiteralPath $PythonPath).Path
    if (-not $SkipInstall) {
        & $venvPython -m pip install -r requirements-dev.txt
        if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
    }
    & $venvPython -B -m scripts.package_windows prepare
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare application resources' }

    & $venvPython -m PyInstaller --noconfirm --clean livephoto.spec
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed' }

    $files = @('docs\README.md', 'LICENSE', 'NOTICE', 'THIRD_PARTY_NOTICES.md', 'docs\COMPATIBILITY.md')
    & $venvPython -B -m scripts.package_windows zip @files
    if ($LASTEXITCODE -ne 0) { throw 'Package verification failed' }
}
finally {
    $env:QT_QPA_PLATFORM = $oldQtPlatform
    $env:PYINSTALLER_CONFIG_DIR = $oldCache
    $env:PYTHONUTF8 = $oldUtf8
    Pop-Location
}
