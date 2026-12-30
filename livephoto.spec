# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
import os
from pathlib import Path

from PySide6 import __file__ as pyside_init


project_root = Path(SPECPATH)
ffmpeg_binary = project_root / "build_tools" / "ffmpeg.exe"
if not ffmpeg_binary.is_file():
    raise FileNotFoundError("请先运行 build_windows.ps1，让脚本准备 FFmpeg")

pyside_root = Path(pyside_init).parent
plugins = ("platforms/qwindows.dll", "platforms/qoffscreen.dll", "imageformats/qjpeg.dll", "imageformats/qico.dll")
qt_plugin_binaries = [
    (str(pyside_root / "plugins" / plugin), f"PySide6/plugins/{Path(plugin).parent}")
    for plugin in plugins if (pyside_root / "plugins" / plugin).is_file()
]
if not any(Path(source).name == "qwindows.dll" for source, _target in qt_plugin_binaries):
    raise FileNotFoundError("PySide6 的 Windows 平台插件 qwindows.dll 不存在")

a = Analysis(
    [str(project_root / "run_gui.py")],
    pathex=[str(project_root)],
    binaries=[(str(ffmpeg_binary), "tools"), *qt_plugin_binaries],
    datas=[],
    hiddenimports=["PIL.JpegImagePlugin"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "numpy", "imageio_ffmpeg", "PIL._tkinter_finder",
        "PIL.AvifImagePlugin", "PIL._avif", "PIL.WebPImagePlugin", "PIL._webp",
        "PySide6.QtPdf", "PySide6.QtSvg",
    ],
    noarchive=False,
    optimize=0,
)
# Hooks may add every Qt image plugin and pick up a second ICU from Conda.
# The GUI uses Fusion and loads JPEG previews. System ICU is preloaded by qt_compat.
system_icu = Path(os.environ["SystemRoot"]) / "System32" / "icuuc.dll"


def needed(entry):
    name = entry[0].replace("\\", "/")
    if name.startswith("PySide6/plugins/"):
        return name.removeprefix("PySide6/plugins/") in plugins
    base = Path(name).name.lower()
    if system_icu.exists() and (base == "icuuc.dll" or base.startswith("icudt") and base.endswith(".dll")):
        return False
    return base not in {"qt6pdf.dll", "qt6svg.dll"}


a.binaries = [entry for entry in a.binaries if needed(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="视频转Live图",
    icon=str(project_root / "build_tools" / "livephoto.png"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="视频转Live图",
)
