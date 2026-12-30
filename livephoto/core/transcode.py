# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Sequence
from contextlib import suppress
from pathlib import Path
from threading import Event, Thread

from .models import OUTPUT_FPS, ConversionOptions, VideoInfo
from .tools import Toolchain


QUALITY = {
    "fast": ("veryfast", "24"),
    "balanced": ("medium", "20"),
    "high": ("slow", "18"),
}


class TranscodeError(RuntimeError):
    pass


class ConversionCancelled(RuntimeError):
    pass


def scale_filter(resolution: str) -> str:
    if resolution == "original":
        return "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    width, height = {"1080p": (1920, 1080), "720p": (1280, 720)}[resolution]
    return (
        f"scale=w='min(iw,if(gte(iw,ih),{width},{height}))':"
        f"h='min(ih,if(gte(iw,ih),{height},{width}))':"
        "force_original_aspect_ratio=decrease:force_divisible_by=2"
    )


def clip_filter(scale: str, duration: float) -> str:
    # A fractional seek can drop the final frame. Use the same 30 fps grid for
    # previews and exports, padding only a missing tail before trimming it.
    frames = round(duration * OUTPUT_FPS)
    return (
        f"fps={OUTPUT_FPS}:start_time=0,{scale},"
        f"tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames}"
    )


def _codec_args(encoder: str, quality: str) -> list[str]:
    preset, crf = QUALITY[quality]
    if encoder == "nvenc":
        speed = {"fast": "p2", "balanced": "p4", "high": "p6"}[quality]
        return ["-c:v", "h264_nvenc", "-preset", speed, "-rc", "vbr", "-cq", crf, "-b:v", "0"]
    if encoder == "qsv":
        return ["-c:v", "h264_qsv", "-preset", preset, "-global_quality", crf]
    if encoder == "amf":
        return ["-c:v", "h264_amf", "-rc", "cqp", "-qp_i", crf, "-qp_p", crf, "-qp_b", crf]
    return ["-c:v", "libx264", "-preset", preset, "-crf", crf]


def build_transcode_command(
    options: ConversionOptions,
    info: VideoInfo,
    toolchain: Toolchain,
    output: Path,
    *,
    cover_output: Path | None = None,
) -> list[str]:
    video_filter = clip_filter(scale_filter(options.resolution), options.duration)
    video_args = ["-map", "0:v:0", "-vf", video_filter]
    if cover_output is not None:
        # Split after frame-rate conversion so JPEG, MP4 and platform timestamps agree.
        # Isolate the JPEG full-range conversion from the video branch.
        graph = (
            f"[0:v:0]{video_filter},format=yuv420p,split[clip][stills];"
            f"[stills]select='eq(n,{options.cover_frame})',scale=iw:ih:out_range=full[cover]"
        )
        video_args = ["-filter_complex", graph, "-map", "[clip]"]
    command = [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-nostdin",
        "-y",
        "-ss",
        f"{options.start_time:.6f}",
        "-i",
        str(options.input_path),
        "-t",
        f"{options.duration:.6f}",
        *video_args,
        *_codec_args(options.encoder, options.quality),
        "-profile:v",
        "high",
        "-pix_fmt",
        "nv12" if options.encoder == "qsv" else "yuv420p",
        "-r",
        str(OUTPUT_FPS),
        "-metadata:s:v:0",
        "rotate=0",
    ]
    if info.has_audio and not options.mute:
        command.extend(
            ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
        )
    else:
        command.append("-an")
    container = "mov" if output.suffix.lower() == ".mov" else "mp4"
    if container == "mp4":
        command.extend(["-movflags", "+faststart"])
    command.extend(
        [
            "-f",
            container,
            "-progress",
            "pipe:1",
            "-nostats",
            str(output),
        ]
    )
    if cover_output is not None:
        command.extend([
            "-map", "[cover]", "-frames:v", "1", "-q:v", "2", "-update", "1", str(cover_output),
        ])
    return command


def build_cover_command(
    options: ConversionOptions,
    toolchain: Toolchain,
    output: Path,
) -> list[str]:
    return [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-nostdin",
        "-y",
        "-ss",
        f"{options.cover_time:.6f}",
        "-i",
        str(options.input_path),
        "-map",
        "0:v:0",
        "-frames:v",
        "1",
        "-vf",
        scale_filter(options.resolution),
        "-q:v",
        "2",
        "-update",
        "1",
        str(output),
    ]


def run_ffmpeg(
    command: Sequence[str | os.PathLike[str]],
    duration: float,
    progress: Callable[[float], None] | None = None,
    cancel: Callable[[], bool] | None = None,
) -> None:
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    process = subprocess.Popen(
        [str(item) for item in command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        shell=False,
        creationflags=creationflags,
    )
    assert process.stdout is not None
    done = Event()

    def watch_cancel() -> None:
        # Some drivers and damaged files produce no progress lines during startup.
        while not done.wait(0.1):
            if cancel and cancel():
                with suppress(OSError):
                    process.terminate()
                return

    watcher = Thread(target=watch_cancel, daemon=True) if cancel else None
    if watcher:
        watcher.start()
    try:
        _read_progress(process, duration, progress, cancel)
    finally:
        done.set()
        if watcher:
            watcher.join()
        if process.returncode is None:
            with suppress(OSError):
                process.terminate()
            process.wait()


def _read_progress(
    process: subprocess.Popen[str],
    duration: float,
    progress: Callable[[float], None] | None,
    cancel: Callable[[], bool] | None,
) -> None:
    assert process.stdout is not None
    last_progress = -1.0
    output_tail: list[str] = []
    for line in process.stdout:
        output_tail.append(line.rstrip())
        if len(output_tail) > 120:
            del output_tail[:20]
        if cancel and cancel():
            process.terminate()
            process.wait()
            raise ConversionCancelled("用户取消了转换")
        key, separator, value = line.strip().partition("=")
        current: float | None = None
        if separator and key in {"out_time_us", "out_time_ms"}:
            try:
                current = min(1.0, max(0.0, int(value) / 1_000_000 / duration))
            except (ValueError, ZeroDivisionError):
                current = None
        elif separator and key == "progress" and value == "end":
            current = 1.0
        if current is not None and current > last_progress:
            last_progress = current
            if progress:
                progress(current)
    returncode = process.wait()
    if cancel and cancel():
        raise ConversionCancelled("用户取消了转换")
    if returncode != 0:
        detail = "\n".join(output_tail).strip()[-2000:] or f"FFmpeg 退出代码 {returncode}"
        raise TranscodeError(f"视频处理失败：{detail}")
