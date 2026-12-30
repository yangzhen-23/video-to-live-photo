# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import os
import shutil
import tempfile
import uuid
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock

from .android import create_motion_photo, inspect_motion_photo
from .apple import inspect_live_jpeg, inspect_live_mov, write_live_jpeg, write_live_mov
from .models import OUTPUT_FPS, TARGET_ORDER, ConversionOptions, OutputBundle, OutputFile, VideoInfo
from .naming import safe_stem, unique_bundle_dir, vivo_pair_stem
from .probe import ProbeCache, probe_video
from .tools import Toolchain
from .transcode import (
    ConversionCancelled,
    TranscodeError,
    build_transcode_command,
    run_ffmpeg,
)
from .vivo import (
    generate_live_photo_id,
    verify_vivo_pair,
    write_vivo_live_photo,
)


ProgressCallback = Callable[[int, str], None]


TARGET_ROLES = {
    "iphone": ("iphone_photo", "iphone_video"),
    "android": ("android_motion_photo",),
    "vivo": ("vivo_live_photo_image", "vivo_live_photo_video"),
    "windows": ("windows_photo", "windows_video"),
}


def _output_paths(root: Path, stem: str, vivo_stem: str) -> dict[str, Path]:
    return {
        "iphone_photo": root / f"{stem}.jpg",
        "iphone_video": root / f"{stem}.mov",
        "android_motion_photo": root / f"{stem}MP.jpg",
        "vivo_live_photo_image": root / f"{vivo_stem}.jpg",
        "vivo_live_photo_video": root / f"{vivo_stem}.mp4",
        "windows_photo": root / f"{stem}_Windows封面.jpg",
        "windows_video": root / f"{stem}_Windows.mp4",
    }


def _verify_outputs(
    paths: Mapping[str, Path],
    targets: frozenset[str],
    asset_id: str | None,
    vivo_id: str | None,
) -> None:
    if "iphone" in targets:
        jpeg_id = inspect_live_jpeg(paths["iphone_photo"])
        mov_info = inspect_live_mov(paths["iphone_video"])
        if jpeg_id != asset_id or mov_info.asset_id != asset_id:
            raise ValueError("iPhone 配对文件的资产标识不一致")
        if mov_info.sample_value != -1:
            raise ValueError("iPhone MOV 的封面定时样本无效")
    if "android" in targets:
        inspect_motion_photo(paths["android_motion_photo"])
    if "vivo" in targets:
        vivo_info = verify_vivo_pair(
            paths["vivo_live_photo_image"], paths["vivo_live_photo_video"]
        )
        if vivo_info.live_photo_id != vivo_id:
            raise ValueError("vivo/iQOO 配对文件的资产标识不一致")


class Converter:
    def __init__(
        self,
        toolchain: Toolchain,
        *,
        probe_fn: Callable[[Path, Toolchain], VideoInfo] = probe_video,
        ffmpeg_fn: Callable[..., None] = run_ffmpeg,
        apple_jpeg_fn: Callable[..., None] = write_live_jpeg,
        apple_mov_fn: Callable[..., None] = write_live_mov,
        motion_fn: Callable[..., None] = create_motion_photo,
        vivo_fn: Callable[..., object] = write_vivo_live_photo,
        verify_fn: Callable[..., None] = _verify_outputs,
    ) -> None:
        self.toolchain = toolchain
        self.probe_fn = probe_fn if isinstance(probe_fn, ProbeCache) else ProbeCache(probe_fn)
        self._lock = Lock()
        self._last_vivo_stamp: datetime | None = None
        self._unavailable: set[str] = set()
        self.ffmpeg_fn = ffmpeg_fn
        self.apple_jpeg_fn = apple_jpeg_fn
        self.apple_mov_fn = apple_mov_fn
        self.motion_fn = motion_fn
        self.vivo_fn = vivo_fn
        self.verify_fn = verify_fn

    def _next_vivo_stem(self) -> str:
        # Keep the camera's exact filename pattern even for simultaneous exports.
        with self._lock:
            stamp = datetime.now().replace(microsecond=0)
            if self._last_vivo_stamp and stamp <= self._last_vivo_stamp:
                stamp = self._last_vivo_stamp + timedelta(seconds=1)
            self._last_vivo_stamp = stamp
            return vivo_pair_stem(stamp)

    def _encode(
        self,
        options: ConversionOptions,
        info: VideoInfo,
        output: Path,
        cover: Path,
        report: Callable[[float, str], None],
        cancel: Callable[[], bool] | None,
    ) -> str:
        candidates = ("nvenc", "qsv", "amf") if options.encoder == "auto" else (options.encoder,)
        for encoder in dict.fromkeys((*candidates, "cpu")):
            if cancel and cancel():
                raise ConversionCancelled("用户取消了转换")
            with self._lock:
                if encoder in self._unavailable:
                    continue
            command = build_transcode_command(
                replace(options, encoder=encoder), info, self.toolchain, output, cover_output=cover
            )
            label = f"生成视频和封面 · {encoder.upper()}"
            try:
                self.ffmpeg_fn(
                    command, options.duration,
                    progress=lambda fraction: report(5 + fraction * 73, label),
                    cancel=cancel,
                )
                return encoder
            except TranscodeError:
                if encoder == "cpu":
                    raise
                with self._lock:
                    self._unavailable.add(encoder)
                report(5, f"{encoder.upper()} 编码失败，正在切换编码器")
        raise TranscodeError("没有可用的视频编码器")

    def convert(
        self,
        options: ConversionOptions,
        progress: ProgressCallback | None = None,
        cancel: Callable[[], bool] | None = None,
    ) -> OutputBundle:
        last_value = -1

        def report(value: float, text: str) -> None:
            nonlocal last_value
            integer = max(last_value, min(100, max(0, round(value))))
            if integer != last_value or text:
                last_value = integer
                if progress:
                    progress(integer, text)

        def check_cancel() -> None:
            if cancel and cancel():
                raise ConversionCancelled("用户取消了转换")

        report(0, "探测视频")
        info = self.probe_fn(options.input_path, self.toolchain)
        options.validate(info.duration)
        check_cancel()

        options.output_dir.mkdir(parents=True, exist_ok=True)
        stem = safe_stem(options.input_path.stem)
        if options.segment_label:
            suffix = safe_stem(options.segment_label, 32)
            stem = f"{safe_stem(stem, 79 - len(suffix))}_{suffix}"
        final_dir = unique_bundle_dir(options.output_dir, stem)
        temp_dir = Path(tempfile.mkdtemp(prefix=".livephoto-", dir=options.output_dir))
        vivo_stem = self._next_vivo_stem() if "vivo" in options.targets else ""
        paths = _output_paths(temp_dir, stem, vivo_stem)
        common_video = temp_dir / ".common.mp4"
        common_photo = temp_dir / ".common.jpg"
        asset_id = str(uuid.uuid4()).upper() if "iphone" in options.targets else None
        vivo_id = generate_live_photo_id() if "vivo" in options.targets else None

        try:
            report(5, "生成共用视频和封面")
            frame = options.cover_frame
            relative_cover = frame / OUTPUT_FPS
            encoder = self._encode(options, info, common_video, common_photo, report, cancel)
            check_cancel()
            if not common_photo.is_file() or not common_photo.stat().st_size:
                raise TranscodeError("无法提取封面，请将封面向前移动一帧")

            selected_paths: dict[str, Path] = {}
            selected_targets = [
                target for target in TARGET_ORDER if target in options.targets
            ]
            package_step = 12 / len(selected_targets)
            for index, target in enumerate(selected_targets):
                stage_start = 78 + package_step * index
                if target == "iphone":
                    report(stage_start, "封装 iPhone Live Photo")
                    assert asset_id is not None
                    self.apple_jpeg_fn(common_photo, paths["iphone_photo"], asset_id)
                    self.apple_mov_fn(
                        common_video,
                        paths["iphone_video"],
                        asset_id,
                        relative_cover,
                        options.duration,
                    )
                elif target == "android":
                    report(stage_start, "封装 Android Motion Photo")
                    self.motion_fn(
                        common_photo,
                        common_video,
                        paths["android_motion_photo"],
                        round(relative_cover * 1_000_000),
                    )
                elif target == "vivo":
                    report(stage_start, "封装 vivo/iQOO OriginOS 动态照片")
                    assert vivo_id is not None
                    self.vivo_fn(
                        common_photo,
                        common_video,
                        paths["vivo_live_photo_image"],
                        paths["vivo_live_photo_video"],
                        live_photo_id=vivo_id,
                        image_time=frame,
                    )
                else:
                    report(stage_start, "准备 Windows 兼容文件")
                    # Windows is last in TARGET_ORDER. Both files are already on this volume.
                    common_photo.replace(paths["windows_photo"])
                    common_video.replace(paths["windows_video"])
                for role in TARGET_ROLES[target]:
                    selected_paths[role] = paths[role]
                check_cancel()

            report(90, "校验输出文件")
            self.verify_fn(selected_paths, options.targets, asset_id, vivo_id)
            common_photo.unlink(missing_ok=True)
            common_video.unlink(missing_ok=True)
            check_cancel()

            if any(path.stat().st_size == 0 for path in selected_paths.values()):
                raise ValueError("成品文件为空，未保存本次转换")

            with self._lock:
                if final_dir.exists():
                    final_dir = unique_bundle_dir(options.output_dir, stem)
                os.replace(temp_dir, final_dir)
            report(100, "转换完成")
            outputs = tuple(
                OutputFile(role, final_dir / path.name)
                for role, path in selected_paths.items()
            )
            return OutputBundle(final_dir, outputs, encoder_used=encoder)
        except BaseException:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
