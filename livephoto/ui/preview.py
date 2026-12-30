# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""Low-resolution local clip decoding, preview canvas and cover timeline."""
from __future__ import annotations

from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QProcess, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QSlider, QSizePolicy, QWidget

from ..core.models import OUTPUT_FPS
from ..core.probe import source_key
from ..core.transcode import clip_filter
from .audio import BYTES_PER_FRAME, SAMPLE_RATE
from .icons import symbol
from .theme import DARK, LIGHT


class PreviewDecoder(QObject):
    ready = Signal(object)
    failed = Signal(str)
    CACHE_LIMIT = 24 * 1024 * 1024

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._timer = QTimer(self, singleShot=True, interval=160)
        self._timer.timeout.connect(self._decode)
        self._cache: OrderedDict[tuple, tuple[tuple[bytes, ...], bytes]] = OrderedDict()
        self.audio = b""
        self._job = None
        self._process: QProcess | None = None

    def reset(self, clear_cache: bool = False) -> None:
        self._timer.stop()
        self.audio = b""
        self._job = None
        if self._process:
            process, self._process = self._process, None
            process.kill()
        if clear_cache:
            self._cache.clear()

    def request(
        self, ffmpeg: Path, path: Path, start: float, duration: float, *, with_audio: bool = False,
    ) -> None:
        self.reset()
        try:
            key = (source_key(path), start, duration, with_audio)
        except OSError:
            self.failed.emit("找不到视频，请重新导入")
            return
        if key in self._cache:
            self._cache.move_to_end(key)
            frames, self.audio = self._cache[key]
            self.ready.emit(frames)
            return
        self._job = ffmpeg, key
        self._timer.start()

    def _decode(self) -> None:
        if self._job is None:
            return
        ffmpeg, key = self._job
        (path, _, _), start, duration, with_audio = key
        process = QProcess(self)
        self._process = process
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._error)
        timeout = QTimer(process, singleShot=True, interval=20000)
        timeout.timeout.connect(process.kill)
        timeout.start()
        frame_count = round(duration * OUTPUT_FPS)
        # Each QProcess channel carries one binary stream. Keep diagnostics off pipe:2.
        args = [
            "-hide_banner", "-loglevel", "quiet", "-nostdin", "-nostats",
            "-ss", f"{start:.6f}", "-i", str(path), "-t", f"{duration:.6f}",
            "-map", "0:v:0", "-an", "-vf",
            clip_filter(
                "scale=640:360:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=fast_bilinear",
                duration,
            ),
            "-r", str(OUTPUT_FPS), "-frames:v", str(frame_count),
            "-c:v", "mjpeg", "-q:v", "5", "-f", "image2pipe", "pipe:1",
        ]
        if with_audio:
            args.extend([
                "-map", "0:a:0", "-t", f"{frame_count / OUTPUT_FPS:.6f}",
                "-af", f"aresample={SAMPLE_RATE}:async=1:first_pts=0",
                "-ac", "2", "-c:a", "pcm_s16le", "-f", "s16le", "pipe:2",
            ])
        process.start(str(ffmpeg), args)

    def _error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            process = self.sender()
            process.deleteLater()
            if process is self._process:
                self._process = None
                self.failed.emit("预览启动失败，请检查 FFmpeg")

    def _finished(self, code: int, status) -> None:
        process = self.sender()
        process.deleteLater()
        if process is not self._process or self._job is None:
            return
        self._process = None
        data = bytes(process.readAllStandardOutput())
        frames = tuple(
            part + b"\xff\xd9" for part in data.split(b"\xff\xd9")[:-1]
            if part.startswith(b"\xff\xd8")
        )
        ffmpeg, key = self._job
        (path, _, _), start, duration, with_audio = key
        if code or not frames:
            if with_audio:
                # An unsupported audio stream must not disable frame selection.
                self.request(ffmpeg, path, start, duration)
            else:
                self.failed.emit("无法加载预览，请尝试调整片段")
            return
        if with_audio:
            raw = bytes(process.readAllStandardError())
            if raw:
                length = len(frames) * BYTES_PER_FRAME
                self.audio = raw[:length].ljust(length, b"\0")
        self._cache[key] = frames, self.audio
        while len(self._cache) > 6 or sum(
            len(audio) + sum(map(len, clip)) for clip, audio in self._cache.values()
        ) > self.CACHE_LIMIT:
            self._cache.popitem(last=False)
        self.ready.emit(frames)

    def shutdown(self) -> None:
        self.reset(clear_cache=True)
        for process in self.findChildren(QProcess):
            if process.state() != QProcess.ProcessState.NotRunning:
                process.kill()
                process.waitForFinished(1500)


def pixmap_for(data: bytes) -> QPixmap:
    image = QPixmap()
    image.loadFromData(data, "JPEG")
    return image


def _draw_video_stack(painter: QPainter, x: int, y: int, scale: float) -> None:
    """Two overlapping frames for the empty import surface."""
    painter.save()
    painter.translate(x, y)
    painter.scale(scale, scale)
    painter.setPen(Qt.PenStyle.NoPen)
    frame = QRectF(-54, -36, 108, 72)
    painter.save()
    painter.translate(-9, -4)
    painter.rotate(-12)
    back = QLinearGradient(-40, -40, 45, 30)
    back.setColorAt(0, QColor("#80ddf9"))
    back.setColorAt(1, QColor("#4870fc"))
    painter.setBrush(back)
    painter.drawRoundedRect(frame, 13, 13)
    painter.restore()
    painter.translate(7, 3)
    painter.rotate(7)
    front = QPainterPath()
    front.addRoundedRect(frame, 13, 13)
    sky = QLinearGradient(0, -36, 0, 32)
    sky.setColorAt(0, QColor("#7884f8"))
    sky.setColorAt(0.54, QColor("#d5bbfc"))
    sky.setColorAt(1, QColor("#ffcca6"))
    painter.fillPath(front, sky)
    painter.setClipPath(front)
    painter.setBrush(QColor("#ffedc9"))
    painter.drawEllipse(QPointF(27, -11), 9, 9)
    ridge = QPainterPath(QPointF(-56, 14))
    ridge.cubicTo(-8, -37, 12, 29, 56, 1)
    ridge.lineTo(56, 38)
    ridge.lineTo(-56, 38)
    painter.fillPath(ridge, QColor("#8369d5"))
    ridge = QPainterPath(QPointF(-56, 16))
    ridge.cubicTo(-9, 49, 24, -7, 56, 13)
    ridge.lineTo(56, 38)
    ridge.lineTo(-56, 38)
    painter.fillPath(ridge, QColor("#4d4fc2"))
    painter.setClipping(False)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, 210), 2))
    painter.drawPath(front)
    painter.rotate(-7)
    symbol("play", "#ffffff").paint(painter, -15, -15, 30, 30)
    painter.restore()


class DropArea(QWidget):
    files_dropped = Signal(list)
    clicked = Signal()
    play_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("dropArea")
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(142)
        self.setAccessibleName("视频预览，支持拖入多个视频")
        self._hover = False
        self._image = QPixmap()
        self.dark = False
        self.show_message("")

    def show_message(self, message: str) -> None:
        self._message = message
        self._image = QPixmap()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update()

    def show_frame(self, image: QPixmap) -> None:
        self._image = image
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._image.isNull():
                self.clicked.emit()
            else:
                self.play_requested.emit()

    def dragEnterEvent(self, event) -> None:
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            self._hover = True
            self.update()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def dropEvent(self, event) -> None:
        self._hover = False
        self.update()
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        frame = self.rect().adjusted(1, 1, -1, -1)
        if not self._image.isNull() and not self._hover:
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(frame), 11, 11)
            painter.setClipPath(clip)
            painter.fillRect(frame, QColor("#101012"))
            size = self._image.size().scaled(frame.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(frame.topLeft(), size)
            target.moveCenter(frame.center())
            painter.drawPixmap(target, self._image)
            return
        colors = DARK if self.dark else LIGHT
        background = QLinearGradient(frame.topLeft(), frame.bottomRight())
        background.setColorAt(0, QColor("#203348" if self.dark else "#eaf4ff"))
        background.setColorAt(1, QColor("#332845" if self.dark else "#f0ecff"))
        painter.setBrush(background)
        painter.setPen(QPen(QColor(colors["primary"]), 2) if self._hover else Qt.PenStyle.NoPen)
        painter.drawRoundedRect(frame, 12, 12)
        x, y = frame.center().x(), frame.center().y()
        scale = min(1.15, max(0.45, (frame.height() - 86) / 165))
        _draw_video_stack(painter, x, y - 31, scale)
        text_y = int(y - 20 + 51 * scale)
        font = painter.font()
        font.setPixelSize(18)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(colors["accent" if self._hover else "ink"]))
        title = "松开以导入视频" if self._hover else self._message or "拖入视频，或点击选择"
        painter.drawText(0, text_y, self.width(), 30, Qt.AlignmentFlag.AlignCenter, title)
        if not self._message:
            font.setBold(False)
            font.setPixelSize(13)
            painter.setFont(font)
            painter.setPen(QColor(colors["muted"]))
            painter.drawText(0, text_y + 32, self.width(), 22, Qt.AlignmentFlag.AlignCenter,
                             "支持多选  ·  MP4、MOV、MKV、AVI 等")


class Timeline(QSlider):
    """Cover selector with an independent playback cursor."""

    def __init__(self) -> None:
        super().__init__(Qt.Orientation.Horizontal)
        self.setFixedHeight(54)
        self.setAccessibleName("封面时间轴")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSingleStep(round(1000 / OUTPUT_FPS))
        self._tiles: list[QPixmap] = []
        self.playhead: float | None = None
        self.dark = False

    def set_frames(self, frames: tuple[bytes, ...]) -> None:
        self._tiles = [
            pixmap_for(frames[round(i * (len(frames) - 1) / 9)]) for i in range(10)
        ] if frames else []
        self.update()

    def _seek(self, event) -> None:
        ratio = min(1, max(0, (event.position().x() - 3) / max(1, self.width() - 6)))
        self.setValue(self.minimum() + round((self.maximum() - self.minimum()) * ratio))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self._seek(event)

    def mouseMoveEvent(self, event) -> None:
        if self.isSliderDown():
            self._seek(event)

    def mouseReleaseEvent(self, event) -> None:
        self.setSliderDown(False)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        frame = self.rect().adjusted(1, 3, -1, -3)
        border = QPainterPath()
        border.addRoundedRect(QRectF(frame), 7, 7)
        painter.setClipPath(border)
        colors = DARK if self.dark else LIGHT
        painter.fillRect(frame, QColor(colors["field"]))
        if not self._tiles:
            painter.setPen(QPen(QColor(colors["panel"]), 2))
            for i in range(1, 10):
                pos = round(i * w / 10)
                painter.drawLine(pos, 0, pos, h)
            return
        for i, tile in enumerate(self._tiles):
            a, b = round(i * w / len(self._tiles)), round((i + 1) * w / len(self._tiles))
            dest = QRect(a, 3, b - a, h - 6)
            crop = dest.size().scaled(tile.size(), Qt.AspectRatioMode.KeepAspectRatio)
            source = QRect(0, 0, crop.width(), crop.height())
            source.moveCenter(tile.rect().center())
            painter.drawPixmap(dest, tile, source)
        painter.setClipping(False)
        accent = QColor(colors["primary"])
        if self.hasFocus():
            painter.setPen(QPen(accent, 2))
            painter.drawPath(border)
        ratio = (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())
        x = 5 + round((w - 10) * ratio)
        painter.setPen(QPen(QColor("#ffffff"), 2))
        painter.setBrush(accent)
        painter.drawRoundedRect(x - 4, 1, 8, h - 2, 4, 4)
        if self.playhead is not None:
            painter.setPen(QPen(QColor("#ffd05a"), 3))
            pos = 3 + round((w - 6) * self.playhead)
            painter.drawLine(pos, 3, pos, h - 3)
