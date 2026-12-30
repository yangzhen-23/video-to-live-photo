# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image

from livephoto.core.android import inspect_motion_photo
from livephoto.core.apple import inspect_live_jpeg, inspect_live_mov
from livephoto.core.probe import probe_video
from livephoto.core.tools import Toolchain, run_capture
from livephoto.core.vivo import verify_vivo_pair


TARGET_ROLES = {
    "iphone": {"iphone_photo", "iphone_video"},
    "android": {"android_motion_photo"},
    "vivo": {"vivo_live_photo_image", "vivo_live_photo_video"},
    "windows": {"windows_photo", "windows_video"},
}


def required_roles(targets: list[str]) -> set[str]:
    unknown = set(targets) - set(TARGET_ROLES)
    if unknown:
        raise ValueError(f"manifest 包含未知目标：{', '.join(sorted(unknown))}")
    roles: set[str] = set()
    for target in targets:
        roles.update(TARGET_ROLES[target])
    return roles


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _discover_media(directory: Path) -> dict[str, Path]:
    """Pair videos first, since a user-supplied iPhone name may also end in MP."""
    files = {
        path for path in directory.iterdir()
        if path.suffix.lower() in {".jpg", ".mov", ".mp4"} and path.is_file()
    }
    if not files:
        raise ValueError("未找到动态照片成品")
    photos = {path for path in files if path.suffix.lower() == ".jpg"}
    paths = {}
    for video in files - photos:
        photo = video.with_suffix(".jpg")
        if video.suffix.lower() == ".mov":
            photo_role, video_role = "iphone_photo", "iphone_video"
        elif video.stem.endswith("_Windows"):
            photo = video.with_name(video.stem + "封面.jpg")
            photo_role, video_role = "windows_photo", "windows_video"
        else:
            photo_role, video_role = "vivo_live_photo_image", "vivo_live_photo_video"
        if photo not in photos:
            raise ValueError(f"缺少与 {video.name} 配对的照片")
        if video_role in paths:
            raise ValueError(f"同一片段存在多组同类视频：{video.name}")
        photos.remove(photo)
        paths[photo_role] = photo
        paths[video_role] = video

    for photo in photos:
        if not photo.stem.endswith("MP") or "android_motion_photo" in paths:
            raise ValueError(f"无法匹配成品文件：{photo.name}")
        paths["android_motion_photo"] = photo
    return paths


def _legacy_paths(directory: Path, manifest: dict) -> dict[str, Path]:
    targets = manifest.get("targets")
    if not isinstance(targets, list) or not targets:
        raise ValueError("manifest 未记录有效的输出目标")
    records = {item["role"]: item for item in manifest["files"]}
    if set(records) != required_roles(targets) | {"instructions"}:
        raise ValueError("manifest 文件角色与所选目标不一致")
    paths = {}
    for role, record in records.items():
        path = directory / record["name"]
        data = path.read_bytes()
        if len(data) != record["size"] or sha256_bytes(data) != record["sha256"]:
            raise ValueError(f"哈希或大小不匹配：{path.name}")
        if role != "instructions":
            paths[role] = path
    return paths


def verify_bundle(directory: Path) -> dict[str, object]:
    manifest_path = directory / "manifest.json"
    manifest = None
    expect_audio = None
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        paths = _legacy_paths(directory, manifest)
        expect_audio = manifest.get("video", {}).get("has_audio", True) and not manifest.get("options", {}).get("mute")
    else:
        paths = _discover_media(directory)
    targets = [target for target, roles in TARGET_ROLES.items() if roles <= paths.keys()]

    jpeg_id = None
    mov_info = None
    motion_info = None
    vivo_info = None
    embedded = None
    if "iphone" in targets:
        jpeg_id = inspect_live_jpeg(paths["iphone_photo"])
        mov_info = inspect_live_mov(paths["iphone_video"])
        if jpeg_id != mov_info.asset_id or (manifest is not None and jpeg_id != manifest.get("asset_id")):
            raise ValueError("Apple 配对 UUID 不一致")
    if "android" in targets:
        motion_path = paths["android_motion_photo"]
        motion_info = inspect_motion_photo(motion_path)
        motion_data = motion_path.read_bytes()
        embedded = motion_data[motion_info.video_offset :]
    if "vivo" in targets:
        vivo_video = paths["vivo_live_photo_video"]
        vivo_info = verify_vivo_pair(paths["vivo_live_photo_image"], vivo_video)
        if manifest is not None and vivo_info.live_photo_id != manifest.get("vivo_live_photo_id"):
            raise ValueError("vivo 配对 ID 与 manifest 不一致")
    if "windows" in targets:
        windows_video = paths["windows_video"]
        if embedded is not None and sha256_bytes(embedded) != sha256_bytes(
            windows_video.read_bytes()
        ):
            raise ValueError("Android 内嵌视频与 Windows MP4 不一致")
        if vivo_info is not None and not vivo_video.read_bytes().startswith(
            windows_video.read_bytes()
        ):
            raise ValueError("vivo MP4 的媒体内容与 Windows MP4 不一致")

    image_roles = {
        "iphone_photo",
        "android_motion_photo",
        "vivo_live_photo_image",
        "windows_photo",
    }
    for role in image_roles.intersection(paths):
        path = paths[role]
        with Image.open(path) as image:
            image.load()
            if image.width <= 0 or image.height <= 0:
                raise ValueError(f"图片尺寸无效：{path.name}")

    tools = Toolchain.discover()
    video_paths = [
        paths[role]
        for role in ("iphone_video", "vivo_live_photo_video", "windows_video")
        if role in paths
    ]
    temporary_video = None
    temporary_directory = None
    if not video_paths and embedded is not None:
        temporary_directory = tempfile.TemporaryDirectory()
        temporary_video = Path(temporary_directory.name) / "embedded.mp4"
        temporary_video.write_bytes(embedded)
        video_paths.append(temporary_video)
    video_infos = []
    try:
        for path in video_paths:
            video_info = probe_video(path, tools)
            video_infos.append(video_info)
            codec_banner = run_capture(
                [tools.ffmpeg, "-hide_banner", "-i", path], timeout=30
            ).stderr
            if "Video: h264" not in codec_banner:
                raise ValueError(f"输出视频不是预期的 H.264：{path.name}")
            if expect_audio is None:
                expect_audio = video_info.has_audio
            if expect_audio and "Audio: aac" not in codec_banner:
                raise ValueError(f"输出视频不是预期的 AAC 音频：{path.name}")
            if not expect_audio and video_info.has_audio:
                raise ValueError(f"静音视频中存在意外音轨：{path.name}")
            if not 1.0 <= video_info.duration <= 5.1:
                raise ValueError(f"输出视频时长不在 Live Photo 范围：{path.name}")
    finally:
        if temporary_directory is not None:
            temporary_directory.cleanup()

    result: dict[str, object] = {
        "targets": targets,
        "verified_files": len(paths) + (2 if manifest is not None else 0),
    }
    if jpeg_id is not None and mov_info is not None:
        result["asset_id"] = jpeg_id
        result["apple_still_time"] = mov_info.still_time
    if motion_info is not None:
        result["android_video_length"] = motion_info.video_length
    if vivo_info is not None:
        result["vivo_live_photo_id"] = vivo_info.live_photo_id
        result["vivo_image_time"] = vivo_info.video.image_time
    if video_infos:
        first = video_infos[0]
        result["video"] = {
            "duration": first.duration,
            "width": first.width,
            "height": first.height,
            "fps": first.fps,
            "has_audio": first.has_audio,
            "codecs": "H.264/AAC" if first.has_audio else "H.264",
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="独立校验动态照片兼容包")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_bundle(args.directory), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
