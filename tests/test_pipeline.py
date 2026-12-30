# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PIL import Image

from livephoto.core.models import ConversionOptions, VideoInfo
from livephoto.core.pipeline import Converter
from livephoto.core.tools import Toolchain


def options(tmp_path: Path, **changes) -> ConversionOptions:
    source = tmp_path / "家庭 视频.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "输出"
    values = {
        "input_path": source,
        "output_dir": output,
        "start_time": 0.0,
        "duration": 3.0,
        "cover_time": 1.5,
    }
    values.update(changes)
    return ConversionOptions(**values)


def fake_dependencies(calls: list[str], fail_on_run: int | None = None):
    run_count = 0

    def probe(_path, _tools):
        calls.append("probe")
        return VideoInfo(6.0, 1280, 720, 30.0, True)

    def run(command, _duration, progress=None, cancel=None):
        nonlocal run_count
        run_count += 1
        calls.append("run:video+cover")
        assert "-filter_complex" in command and "[cover]" in command
        movie = next(Path(arg) for arg in command if arg.endswith(".common.mp4"))
        movie.write_bytes(b"fake-video")
        if fail_on_run == run_count:
            raise RuntimeError("planned failure")
        Image.new("RGB", (32, 18), (20, 80, 160)).save(Path(command[-1]))
        if progress:
            progress(1.0)

    def apple_jpeg(source, output, _asset_id):
        calls.append("apple-jpeg")
        shutil.copy2(source, output)

    def apple_mov(source, output, _asset_id, _still, _duration):
        calls.append("apple-mov")
        shutil.copy2(source, output)

    def motion(still, video, output, _presentation):
        calls.append("android")
        output.write_bytes(still.read_bytes() + video.read_bytes())

    def vivo(still, video, output_jpeg, output_mp4, *, live_photo_id, image_time):
        calls.append(f"vivo:{image_time}")
        output_jpeg.write_bytes(still.read_bytes() + live_photo_id.encode("ascii"))
        output_mp4.write_bytes(video.read_bytes() + live_photo_id.encode("ascii"))

    def verify(paths, targets, _asset_id, _vivo_id):
        calls.append(f"verify:{','.join(sorted(targets))}")
        assert all(path.is_file() for path in paths.values())

    return dict(
        probe_fn=probe,
        ffmpeg_fn=run,
        apple_jpeg_fn=apple_jpeg,
        apple_mov_fn=apple_mov,
        motion_fn=motion,
        vivo_fn=vivo,
        verify_fn=verify,
    )


def test_converter_runs_stages_and_publishes_only_media(tmp_path: Path):
    calls: list[str] = []
    progress: list[tuple[int, str]] = []
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls)
    )

    bundle = converter.convert(options(tmp_path), progress=lambda value, text: progress.append((value, text)))

    assert bundle.directory.is_dir()
    apple_photo = bundle.by_role("iphone_photo")
    apple_video = bundle.by_role("iphone_video")
    android_photo = bundle.by_role("android_motion_photo")
    vivo_photo = bundle.by_role("vivo_live_photo_image")
    vivo_video = bundle.by_role("vivo_live_photo_video")
    assert apple_photo is not None and apple_video is not None
    assert apple_photo.stem == apple_video.stem
    assert android_photo is not None and android_photo.stem.endswith("MP")
    assert vivo_photo is not None and vivo_video is not None
    assert vivo_photo.stem == vivo_video.stem
    assert vivo_photo.stem.startswith("IMG_")
    assert len(bundle.files) == 7
    assert set(bundle.directory.iterdir()) == set(bundle.files)
    assert all(path.suffix in {".jpg", ".mp4", ".mov"} for path in bundle.files)
    assert calls == [
        "probe",
        "run:video+cover",
        "apple-jpeg",
        "apple-mov",
        "android",
        "vivo:45",
        "verify:android,iphone,vivo,windows",
    ]
    assert progress[0] == (0, "探测视频")
    assert progress[-1] == (100, "转换完成")
    assert [value for value, _text in progress] == sorted(value for value, _text in progress)

    assert {item.role for item in bundle.outputs} == {
        "iphone_photo",
        "iphone_video",
        "android_motion_photo",
        "vivo_live_photo_image",
        "vivo_live_photo_video",
        "windows_photo",
        "windows_video",
    }


@pytest.mark.parametrize(
    ("targets", "expected_roles", "forbidden_calls"),
    [
        (
            frozenset({"iphone"}),
            {"iphone_photo", "iphone_video"},
            {"android", "vivo:45"},
        ),
        (
            frozenset({"android"}),
            {"android_motion_photo"},
            {"apple-jpeg", "apple-mov", "vivo:45"},
        ),
        (
            frozenset({"vivo"}),
            {"vivo_live_photo_image", "vivo_live_photo_video"},
            {"apple-jpeg", "apple-mov", "android"},
        ),
        (
            frozenset({"windows"}),
            {"windows_photo", "windows_video"},
            {"apple-jpeg", "apple-mov", "android", "vivo:45"},
        ),
    ],
)
def test_converter_generates_only_selected_targets(
    tmp_path: Path,
    targets: frozenset[str],
    expected_roles: set[str],
    forbidden_calls: set[str],
):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    bundle = converter.convert(options(tmp_path, targets=targets))

    assert {item.role for item in bundle.outputs} == expected_roles
    assert set(bundle.directory.iterdir()) == {item.path for item in bundle.outputs}
    assert not (bundle.directory / "manifest.json").exists()
    assert not (bundle.directory / "使用说明.txt").exists()
    assert not forbidden_calls.intersection(calls)
    assert calls.count("run:video+cover") == 1


def test_labeled_vivo_clip_only_publishes_a_pair(tmp_path: Path):
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies([]))

    bundle = converter.convert(
        options(
            tmp_path,
            targets=frozenset({"vivo"}),
            segment_label="片段02",
        )
    )

    assert "片段02" in bundle.directory.name
    assert set(bundle.directory.iterdir()) == set(bundle.files)
    assert sorted(path.suffix for path in bundle.files) == [".jpg", ".mp4"]


def test_converter_failure_removes_temporary_directory_and_publishes_nothing(tmp_path: Path):
    calls: list[str] = []
    conversion = options(tmp_path)
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls, fail_on_run=1)
    )

    with pytest.raises(RuntimeError, match="planned failure"):
        converter.convert(conversion)

    assert conversion.output_dir.is_dir()
    assert list(conversion.output_dir.iterdir()) == []


def test_converter_honors_cancellation_between_stages(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls)
    )
    with pytest.raises(RuntimeError, match="取消"):
        converter.convert(options(tmp_path), cancel=lambda: len(calls) >= 2)


def test_shared_probe_refreshes_after_source_change_and_names_are_unique(tmp_path: Path):
    from dataclasses import replace

    calls = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))
    base = options(tmp_path)
    first = converter.convert(replace(base, segment_label="片段01"))
    second = converter.convert(replace(base, segment_label="片段02"))
    assert calls.count("probe") == 1
    assert not {p.path.name for p in first.outputs} & {p.path.name for p in second.outputs}
    base.input_path.write_bytes(b"changed source")
    converter.convert(base)
    assert calls.count("probe") == 2


def test_hardware_error_retries_with_cpu_and_reports_actual_encoder(tmp_path: Path):
    from livephoto.core.transcode import TranscodeError

    dependencies = fake_dependencies([])
    fake_run = dependencies["ffmpeg_fn"]
    attempts = []

    def run(command, *args, **kwargs):
        if "-c:v" in command:
            encoder = command[command.index("-c:v") + 1]
            attempts.append(encoder)
            if encoder != "libx264":
                raise TranscodeError("no supported device")
        fake_run(command, *args, **kwargs)

    dependencies["ffmpeg_fn"] = run
    converter = Converter(Toolchain(Path("ffmpeg")), **dependencies)
    bundle = converter.convert(options(tmp_path, encoder="nvenc"))
    assert attempts == ["h264_nvenc", "libx264"]
    assert bundle.encoder_used == "cpu"


def test_silent_video_fractional_seek_last_frame_and_portrait_limit(tmp_path: Path):
    from livephoto.core.probe import probe_video
    from livephoto.core.tools import run_capture
    from scripts.verify_bundle import verify_bundle

    tools = Toolchain.discover()
    source = tmp_path / "竖屏 无声.mp4"
    sample = run_capture([
        tools.ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i",
        "color=blue:size=900x1600:rate=24", "-t", "3", "-c:v", "libx264",
        "-preset", "ultrafast", "-an", source,
    ])
    assert sample.returncode == 0, sample.stderr
    bundle = Converter(tools).convert(ConversionOptions(
        source, tmp_path / "成品", start_time=1.38, duration=1.62, cover_time=3.0,
        resolution="720p",
    ))
    verified = verify_bundle(bundle.directory)
    assert verified["verified_files"] == 7
    assert verified["vivo_image_time"] == 48
    assert verified["apple_still_time"] == pytest.approx(1.6, abs=0.002)
    video = probe_video(bundle.by_role("windows_video"), tools)
    assert (video.width, video.height, video.has_audio) == (720, 1280, False)
    with Image.open(bundle.by_role("windows_photo")) as cover:
        assert cover.size == (720, 1280)
