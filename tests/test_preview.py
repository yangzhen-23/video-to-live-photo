# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

from pathlib import Path

import pytest

from livephoto.qt_compat import prepare_qt_runtime

prepare_qt_runtime()

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication

from livephoto.core.models import VideoInfo
from livephoto.core.tools import Toolchain, run_capture
from livephoto.ui.main_window import MainWindow
from livephoto.ui.preview import PreviewDecoder


@pytest.fixture(scope="module")
def app():
    yield QApplication.instance() or QApplication([])


def test_preview_audio_and_export_sound_are_independent(app, tmp_path: Path):
    video = tmp_path / "声音.mp4"
    video.touch()
    settings = QSettings(str(tmp_path / "preview.ini"), QSettings.Format.IniFormat)
    window = MainWindow(settings)
    window.input_edit.setText(str(video))
    window.apply_video_info(VideoInfo(4, 1280, 720, 30, True))
    window.target_checks["iphone"].setChecked(True)
    sound = window.editor.preview_mute
    assert not sound.isChecked()
    assert not window._build_conversion_options()[0].mute
    sound.click()
    assert sound.isChecked() and not window._build_conversion_options()[0].mute
    window.mute_check.setChecked(True)
    sound.click()
    assert not sound.isChecked() and window._build_conversion_options()[0].mute
    sound.click()
    window.close()

    reopened = MainWindow(settings)
    assert reopened.editor.preview_mute.isChecked()
    assert not reopened.mute_check.isChecked()
    reopened.apply_video_info(VideoInfo(4, 720, 1280, 30, False))
    assert not reopened.editor.preview_mute.isEnabled()
    assert "无音轨" in reopened.editor.preview_mute.text()
    reopened.close()


def test_decode_audio_is_aligned_cached_and_cleared(app, tmp_path: Path):
    tools = Toolchain.discover()
    source = tmp_path / "配音.mp4"
    result = run_capture([
        tools.ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i",
        "color=blue:size=320x180:rate=24", "-f", "lavfi", "-i",
        "sine=frequency=300:sample_rate=44100", "-t", "3", "-c:v", "libx264", "-c:a", "aac", source,
    ])
    assert result.returncode == 0, result.stderr
    decoder = PreviewDecoder(app)
    frames = []
    loop = QEventLoop()
    decoder.ready.connect(frames.append)
    decoder.ready.connect(loop.quit)
    decoder.failed.connect(loop.quit)
    decoder.request(tools.ffmpeg, source, 1.38, 1.62, with_audio=True)
    QTimer.singleShot(8000, loop.quit)
    loop.exec()
    assert len(frames[0]) == 49
    audio = decoder.audio
    assert len(audio) == 49 * 1600 * 4 and any(audio)
    decoder.reset()
    assert not decoder.audio
    decoder.request(tools.ffmpeg, source, 1.38, 1.62, with_audio=True)
    assert len(frames) == 2 and decoder.audio == audio
    decoder.request(tools.ffmpeg, source, 1.38, 1.62, with_audio=False)
    assert not decoder.audio and len(frames) == 2
    decoder.shutdown()
    decoder.deleteLater()


def test_playback_tracks_audio_clock_and_resumes_at_visible_frame(app, tmp_path: Path):
    from io import BytesIO

    from PIL import Image
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    class AudioClock:
        position = None

        def play(self, pcm, start):
            self.position = start
            return True

        def frame(self):
            return self.position

        def stop(self):
            self.position = None

    source = tmp_path / "clip.mp4"
    source.touch()
    window = MainWindow()
    editor = window.editor
    clock = AudioClock()
    editor._audio = clock
    window.show()
    try:
        window.input_edit.setText(str(source))
        window.apply_video_info(VideoInfo(3, 1280, 720, 30, True))
        stream = BytesIO()
        Image.new("RGB", (64, 36), "blue").save(stream, "JPEG")
        editor.decoder.audio = bytes(90 * 6400)
        editor._loaded((stream.getvalue(),) * 90)
        app.processEvents()
        window.segment_list.setFocus()
        QTest.keyClick(window.segment_list, Qt.Key.Key_Space)
        assert editor._timer.isActive() and clock.position == 0
        clock.position = 104
        editor._tick()
        assert editor._position == 14
        editor.preview_mute.click()
        assert clock.position is None and editor._position == 14
        editor.preview_mute.click()
        assert clock.position == 14

        window.mute_check.setFocus()
        QTest.keyClick(window.mute_check, Qt.Key.Key_Space)
        assert window.mute_check.isChecked() and clock.position == 14
        editor.play.click()
        assert clock.position is None and not editor._timer.isActive()
        assert window.cover_spin.value() == pytest.approx(0.47)
        editor.play.click()
        window.add_segment()
        assert clock.position is None
    finally:
        window.close()
