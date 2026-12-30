# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

from math import floor
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget,
)

from ..core.models import OUTPUT_FPS, ClipSegment, cover_frame_index
from .audio import PreviewAudio
from .icons import symbol
from .preview import DropArea, PreviewDecoder, Timeline, pixmap_for
from .theme import LIGHT
from .time_spinbox import TimeSpinBox, format_time


def editable_duration(seconds: float) -> float:
    # The spin boxes display centiseconds. Rounding up can put a clip beyond EOF.
    return floor(seconds * 100 + 1e-6) / 100


class ClipEditor(QWidget):
    changed = Signal(object)
    thumbnail = Signal(QPixmap)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("editor")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._colors = LIGHT
        self.decoder = PreviewDecoder(self)
        self.decoder.ready.connect(self._loaded)
        self.decoder.failed.connect(self._preview_failed)
        self.frames: tuple[bytes, ...] = ()
        self.segment = ClipSegment()
        self._duration = 3.0
        self._path: Path | None = None
        self._ffmpeg: Path | None = None
        self._position = 0
        self._start_frame = 0
        self._has_audio = False
        self._pcm = b""
        self._audio = PreviewAudio()
        self.destroyed.connect(self._audio.stop)
        self._sound_error = False
        self._clock = QElapsedTimer()
        self._timer = QTimer(self, interval=1000 // OUTPUT_FPS)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._build_ui()
        self.clear()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 12)
        outer.setSpacing(0)
        self.drop_area = DropArea()
        self.drop_area.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.drop_area.play_requested.connect(self.toggle_playback)
        outer.addWidget(self.drop_area, 1)
        self.controls = QFrame()
        self.controls.setObjectName("controls")
        outer.addWidget(self.controls)
        body = QVBoxLayout(self.controls)
        body.setContentsMargins(7, 9, 7, 0)
        body.setSpacing(9)
        bar = QHBoxLayout()
        self.preview_mute = QPushButton()
        self.preview_mute.setObjectName("sound")
        self.preview_mute.setAccessibleName("预览静音")
        self.preview_mute.setCheckable(True)
        self.preview_mute.toggled.connect(self._toggle_mute)
        self.preview_mute.setIconSize(QSize(17, 17))
        self.play = QPushButton()
        self.play.setObjectName("play")
        self.play.setFixedSize(38, 38)
        self.play.setIconSize(QSize(20, 20))
        self.play.clicked.connect(self.toggle_playback)
        self.back = QPushButton()
        self.next = QPushButton()
        for button, title in ((self.back, "上一帧"), (self.next, "下一帧")):
            button.setObjectName("frame")
            button.setToolTip(title)
            button.setAccessibleName(title)
            button.setFixedSize(32, 32)
            button.setIconSize(QSize(21, 21))
        self.back.clicked.connect(lambda: self.step(-1))
        self.next.clicked.connect(lambda: self.step(1))
        self.position_label = QLabel("封面 00:01.50")
        self.position_label.setObjectName("position")
        self.position_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        # The two ends share the same space so toggling sound never shifts the play button.
        bar.addWidget(self.preview_mute, 1, Qt.AlignmentFlag.AlignLeft)
        bar.addWidget(self.back)
        bar.addWidget(self.play)
        bar.addWidget(self.next)
        bar.addWidget(self.position_label, 1)
        body.addLayout(bar)
        self.cover_slider = Timeline()
        self.cover_slider.setToolTip("拖动选择封面，左右方向键微调")
        body.addWidget(self.cover_slider)
        fields = QGridLayout()
        fields.setVerticalSpacing(4)
        fields.setHorizontalSpacing(10)
        self.start_spin = TimeSpinBox()
        self.duration_spin = TimeSpinBox()
        self.cover_spin = TimeSpinBox()
        for column, (title, spin) in enumerate((
            ("开始时间", self.start_spin), ("片段时长", self.duration_spin),
            ("封面时刻", self.cover_spin),
        )):
            spin.setAccessibleName(title)
            spin.setKeyboardTracking(False)
            spin.setMinimumWidth(84)
            label = QLabel(title)
            label.setObjectName("muted")
            label.setBuddy(spin)
            fields.addWidget(label, 0, column)
            fields.addWidget(spin, 1, column)
            fields.setColumnStretch(column, 1)
        body.addLayout(fields)
        seek = QHBoxLayout()
        seek_label = QLabel("片段起点")
        seek_label.setObjectName("muted")
        seek.addWidget(seek_label)
        self.start_slider = QSlider(Qt.Orientation.Horizontal)
        self.start_slider.setMinimumHeight(21)
        self.start_slider.setAccessibleName("片段起点")
        self.start_slider.setSingleStep(100)
        self.start_slider.setPageStep(1000)
        seek.addWidget(self.start_slider, 1)
        self.end_label = QLabel()
        self.end_label.setObjectName("muted")
        seek.addWidget(self.end_label)
        body.addLayout(seek)
        self.start_slider.valueChanged.connect(lambda ms: self.start_spin.setValue(ms / 1000))
        self.cover_slider.valueChanged.connect(lambda ms: self.cover_spin.setValue(ms / 1000))
        self.start_spin.valueChanged.connect(self._move)
        self.duration_spin.valueChanged.connect(self._resize)
        self.cover_spin.valueChanged.connect(self._select_cover)

    def apply_theme(self, colors: dict[str, str]) -> None:
        self._colors = colors
        self.back.setIcon(symbol("back", colors["ink"]))
        self.next.setIcon(symbol("next", colors["ink"]))
        self._update_play_button()
        self._update_sound()

    def _update_play_button(self) -> None:
        playing = self._timer.isActive()
        title = "暂停选帧" if playing else "循环播放"
        self.play.setToolTip(f"{title}（空格键）")
        self.play.setAccessibleName(title)
        self.play.setIcon(symbol("pause" if playing else "play", self._colors["panel"]))

    def clear(self, message: str = "") -> None:
        self.decoder.reset(clear_cache=True)
        self._path = None
        self._ffmpeg = None
        self._has_audio = False
        self._duration = 3.0
        self._sync(ClipSegment())
        self._clear_frames(message)
        self.controls.setEnabled(False)

    def load(
        self, path: Path, duration: float, segment: ClipSegment, ffmpeg: Path | None,
        *, has_audio: bool = False,
    ) -> None:
        self._has_audio = has_audio
        self._duration = editable_duration(duration)
        self._path = path
        self._ffmpeg = ffmpeg
        self.controls.setEnabled(True)
        self._sync(segment)
        self.request_preview()

    def _sync(self, segment: ClipSegment) -> None:
        self.segment = segment
        start, length, cover = segment.start_time, segment.duration, segment.cover_time
        end = round(start + length, 2)
        max_start = round(self._duration - length, 2)
        for spin, low, high, value in (
            (self.duration_spin, 1, min(5, self._duration), length),
            (self.start_spin, 0, max_start, start),
            (self.cover_spin, start, end, cover),
        ):
            with QSignalBlocker(spin):
                spin.setRange(low, high)
                spin.setValue(value)
        for slider, lo, hi, value in (
            (self.start_slider, 0, max_start, start), (self.cover_slider, start, end, cover),
        ):
            with QSignalBlocker(slider):
                slider.setRange(round(lo * 1000), round(hi * 1000))
                slider.setValue(round(value * 1000))
        self.end_label.setText(format_time(self._duration))
        self.position_label.setText(f"封面 {format_time(cover)}")

    def _update_range(self, start: float, length: float, cover: float) -> None:
        cover = round(max(start, min(cover, start + length)), 2)
        self._sync(ClipSegment(start, length, cover))
        self.changed.emit(self.segment)
        self.thumbnail.emit(QPixmap())
        self.request_preview()

    def _move(self, start: float) -> None:
        old = self.segment
        self._update_range(start, old.duration, old.cover_time + start - old.start_time)

    def _resize(self, length: float) -> None:
        start = min(self.segment.start_time, round(self._duration - length, 2))
        self._update_range(start, length, self.segment.cover_time)

    def _select_cover(self, cover: float) -> None:
        self.pause()
        self.segment = ClipSegment(self.segment.start_time, self.segment.duration, cover)
        with QSignalBlocker(self.cover_slider):
            self.cover_slider.setValue(round(cover * 1000))
        self.changed.emit(self.segment)
        self._show_cover()

    def _clear_frames(self, message: str) -> None:
        self.pause()
        self.frames = ()
        self._pcm = b""
        self._sound_error = False
        self._update_sound()
        self.cover_slider.set_frames(())
        self.drop_area.show_message(message)
        for button in (self.play, self.back, self.next):
            button.setEnabled(False)

    def request_preview(self) -> None:
        self._clear_frames("正在加载预览…")
        if self._path and self._ffmpeg:
            self.decoder.request(
                self._ffmpeg, self._path, self.segment.start_time, self.segment.duration,
                with_audio=self._has_audio,
            )

    def _preview_failed(self, message: str) -> None:
        self._clear_frames(message)

    def _loaded(self, frames: tuple[bytes, ...]) -> None:
        self.frames = frames
        self._pcm = self.decoder.audio
        self._update_sound()
        self.cover_slider.set_frames(frames)
        self.play.setEnabled(True)
        self._show_cover()

    def _show_cover(self) -> None:
        self.position_label.setText(f"封面 {format_time(self.segment.cover_time)}")
        if self.frames:
            index = cover_frame_index(
                self.segment.cover_time - self.segment.start_time, OUTPUT_FPS, self.segment.duration
            )
            self._position = min(index, len(self.frames) - 1)
            pixmap = pixmap_for(self.frames[self._position])
            self.drop_area.show_frame(pixmap)
            self.thumbnail.emit(pixmap)
            self.back.setEnabled(self._position > 0)
            self.next.setEnabled(self._position < len(self.frames) - 1)

    def step(self, delta: int) -> None:
        if self.frames:
            self.pause()
            index = max(0, min(len(self.frames) - 1, self._position + delta))
            value = round(self.segment.start_time + index / OUTPUT_FPS, 2)
            if self.cover_spin.value() == value:
                self._show_cover()
            else:
                self.cover_spin.setValue(value)

    def suspend(self) -> None:
        self.pause()
        self.decoder.reset()
        if self.frames:
            self._show_cover()

    def _update_sound(self) -> None:
        muted = self.preview_mute.isChecked()
        available = self._has_audio and (not self.frames or bool(self._pcm))
        self.preview_mute.setEnabled(available)
        label = "已静音" if muted else "原声"
        tip = "打开预览声音" if muted else "静音预览"
        if self._path and not self._has_audio:
            label, tip = "无音轨", "当前视频没有音轨"
        elif self._sound_error or (self._has_audio and self.frames and not self._pcm):
            label, tip = "声音不可用", "请检查音轨或播放设备，仍可预览画面"
        silent = muted or self._sound_error or (self._path and not available)
        color = self._colors["accent" if muted and available else "ink"]
        self.preview_mute.setIcon(symbol("mute" if silent else "sound", color))
        self.preview_mute.setText(label)
        self.preview_mute.setToolTip(tip + "。导出声音单独设置。")

    def _toggle_mute(self) -> None:
        if self._timer.isActive():
            self._start_clock(self._position)
        else:
            self._sound_error = False
            self._update_sound()

    def _start_clock(self, frame: int) -> None:
        self._start_frame = frame
        self._sound_error = False
        if self._pcm and not self.preview_mute.isChecked():
            self._sound_error = not self._audio.play(self._pcm, frame)
        else:
            self._audio.stop()
        self._clock.start()
        self._update_sound()

    def pause(self) -> None:
        self._timer.stop()
        self._audio.stop()
        self._update_play_button()
        self.cover_slider.playhead = None
        self.cover_slider.update()

    def toggle_playback(self) -> None:
        if self._timer.isActive():
            self.step(0)
        elif self.frames:
            self.back.setEnabled(True)
            self.next.setEnabled(True)
            self._start_clock(0)
            self._timer.start()
            self._update_play_button()
            self._tick()

    def _tick(self) -> None:
        frame = self._audio.frame()
        if frame is None:
            frame = self._start_frame + self._clock.elapsed() * OUTPUT_FPS // 1000
        self._position = frame % len(self.frames)
        self.drop_area.show_frame(pixmap_for(self.frames[self._position]))
        self.cover_slider.playhead = self._position / max(1, len(self.frames) - 1)
        self.cover_slider.update()
        current = self.segment.start_time + self._position / OUTPUT_FPS
        self.position_label.setText(f"预览 {format_time(current)}")
