# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""Build resources and check the frozen application before publishing its ZIP."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

from livephoto import __version__


def prepare() -> None:
    import imageio_ffmpeg
    from livephoto.ui.theme import app_icon
    from PySide6.QtWidgets import QApplication

    tools = Path("build_tools")
    tools.mkdir(exist_ok=True)
    binaries = Path(imageio_ffmpeg.__file__).parent / "binaries"
    shutil.copyfile(next(binaries.glob("ffmpeg*.exe")), tools / "ffmpeg.exe")
    app = QApplication.instance() or QApplication([])
    if not app_icon().pixmap(256, 256).save(str(tools / "livephoto.png")):
        raise RuntimeError("无法生成程序图标")


def package(files: list[Path]) -> None:
    folder = Path("dist/视频转Live图").resolve()
    tool = folder / "_internal" / "tools" / "ffmpeg.exe"
    if not tool.is_file() or len(list(folder.rglob("ffmpeg*.exe"))) != 1:
        raise RuntimeError("发行包应只包含一份 FFmpeg")
    for path in files:
        shutil.copy2(path, folder / path.name)
    subprocess.run([folder / "视频转Live图.exe", "--smoke-test"], check=True, timeout=25)
    archive = folder.parent / f"video-to-live-photo-Windows-v{__version__}.zip"
    temporary = archive.with_suffix(".tmp")
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(folder.parent))
    os.replace(temporary, archive)
    print(f"{archive.name}  {archive.stat().st_size / 2**20:.2f} MiB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "zip"))
    parser.add_argument("files", nargs="*", type=Path)
    arguments = parser.parse_args()
    if arguments.action == "prepare":
        prepare()
    else:
        package(arguments.files)
