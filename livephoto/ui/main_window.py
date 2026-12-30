# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPoint, QSettings, QSignalBlocker, QSize, Qt, QThread, QUrl, Slot
from PySide6.QtGui import (
    QCloseEvent, QDesktopServices, QGuiApplication, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut,
)
from PySide6.QtWidgets import (
    QBoxLayout, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QTextEdit, QVBoxLayout, QWidget,
)

from ..core.models import OUTPUT_FPS, ClipSegment, ConversionOptions, OutputBundle, VideoInfo
from ..core.pipeline import Converter
from ..core.probe import ProbeCache, probe_video
from ..core.tools import Toolchain
from .controls import ClipDelegate, DeviceCheckBox, ExportMuteSwitch, LayoutTabs
from .editor import ClipEditor, editable_duration
from .icons import symbol
from .preview import PreviewDecoder, pixmap_for
from .theme import APP_STYLE, DARK_STYLE, DARK, LIGHT, app_icon
from .time_spinbox import format_time
from .worker import BatchConversionWorker, ProbeWorker


@dataclass
class Clip:
    path: Path
    info: VideoInfo
    segment: ClipSegment

    @classmethod
    def create(cls, path: Path, info: VideoInfo, start: float = 0.0) -> "Clip":
        length = min(3.0, round(editable_duration(info.duration) - start, 2))
        return cls(path, info, ClipSegment(start, length, round(start + length / 2, 2)))


def _label(text: str, name: str = "section") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(name)
    return label


class ChoiceBox(QComboBox):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.palette().text().color(), 1.5))
        x, y = self.width() - 13, self.height() // 2
        painter.drawLine(x - 4, y - 2, x, y + 2)
        painter.drawLine(x, y + 2, x + 4, y - 2)


def _choices(label: str, choices: list[tuple[str, str]]) -> QComboBox:
    combo = ChoiceBox()
    combo.setAccessibleName(label)
    combo.setToolTip(label)
    for title, value in choices:
        combo.addItem(title, value)
    return combo


def _panel() -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame()
    panel.setObjectName("panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(16, 12, 16, 12)
    layout.setSpacing(8)
    return panel, layout


class MainWindow(QMainWindow):
    def __init__(self, settings: QSettings | None = None) -> None:
        super().__init__()
        self.setWindowTitle("视频转 Live 图")
        self.setWindowIcon(app_icon())
        self.resize(1140, 828)
        self.setMinimumSize(760, 580)
        self._settings = settings
        self._clips: list[Clip] = []
        self._current_segment_index = 0
        self._video_info: VideoInfo | None = None
        self._toolchain: Toolchain | None = None
        self._probe_cache = ProbeCache(probe_video)
        self._probe_thread: QThread | None = None
        self._probe_worker: ProbeWorker | None = None
        self._pending_paths: tuple[Path, ...] = ()
        self._accept_probe = False
        self._convert_thread: QThread | None = None
        self._convert_worker: BatchConversionWorker | None = None
        self._busy = False
        self._closing = False
        self._result_dir: Path | None = None
        self._saved: dict[int, OutputBundle] = {}
        self._last_stage = ""
        self._poster = PreviewDecoder(self)
        self._poster_index: int | None = None
        self._build_ui()
        self._restore_preferences()
        self._connect_signals()
        self._apply_theme()
        self._arrange()
        self._refresh_segment_list()
        self.update_action_state()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._header())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.content.setObjectName("scrollContent")
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(20, 11, 20, 15)
        content_layout.setSpacing(10)
        inputs = QHBoxLayout()
        self.browse_input_button = QPushButton("打开视频")
        self.browse_input_button.setObjectName("chooseVideo")
        self.browse_input_button.setIconSize(QSize(17, 17))
        self.browse_input_button.setToolTip("可多选，重新打开将替换当前列表")
        self.input_edit = QLineEdit()
        self.input_edit.setObjectName("inputPath")
        self.input_edit.setPlaceholderText("选择或粘贴视频路径")
        self.input_edit.setClearButtonEnabled(True)
        self.info_label = _label("全程在本机处理", "info")
        inputs.addWidget(self.browse_input_button)
        inputs.addWidget(self.input_edit, 1)
        inputs.addWidget(self.info_label)
        content_layout.addLayout(inputs)
        self.workspace = QGridLayout()
        self.workspace.setSpacing(15)
        content_layout.addLayout(self.workspace, 1)
        self.editor = ClipEditor()
        self.drop_area = self.editor.drop_area
        self.start_spin = self.editor.start_spin
        self.duration_spin = self.editor.duration_spin
        self.cover_spin = self.editor.cover_spin
        self.start_slider = self.editor.start_slider
        self.cover_slider = self.editor.cover_slider
        self.clip_panel = self._clip_panel()
        self.settings_panel = self._settings_panel()
        scroll.setWidget(self.content)
        layout.addWidget(scroll, 1)
        layout.addWidget(self._footer())

    def _header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        row = QGridLayout(header)
        row.setContentsMargins(20, 12, 20, 12)
        row.setColumnStretch(0, 1)
        row.setColumnStretch(2, 1)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(36, 36))
        brand.addWidget(mark)
        brand.addWidget(_label("视频转 Live 图", "title"))
        brand.addStretch()
        row.addLayout(brand, 0, 0)
        tabs = QFrame()
        tabs.setObjectName("segments")
        switch = QHBoxLayout(tabs)
        switch.setContentsMargins(3, 3, 3, 3)
        self.layout_combo = LayoutTabs()
        switch.addWidget(self.layout_combo)
        row.addWidget(tabs, 0, 1)
        self.theme_combo = _choices("界面主题", [
            ("跟随系统", "system"), ("浅色模式", "light"), ("深色模式", "dark"),
        ])
        self.theme_combo.setObjectName("appearance")
        row.addWidget(self.theme_combo, 0, 2, Qt.AlignmentFlag.AlignRight)
        return header

    def _clip_panel(self) -> QFrame:
        panel, body = _panel()
        row = QHBoxLayout()
        self.list_title = _label("片段列表")
        row.addWidget(self.list_title)
        row.addStretch()
        self.remove_segment_button = QPushButton()
        self.remove_segment_button.setObjectName("remove")
        self.remove_segment_button.setToolTip("删除当前片段")
        self.remove_segment_button.setAccessibleName("删除当前片段")
        self.remove_segment_button.setIconSize(QSize(17, 17))
        self.add_segment_button = QPushButton("添加片段")
        self.add_segment_button.setObjectName("add")
        row.addWidget(self.remove_segment_button)
        row.addWidget(self.add_segment_button)
        body.addLayout(row)
        self.segment_list = QListWidget()
        self.segment_list.setObjectName("segmentList")
        self.segment_list.setAccessibleName("待转换片段")
        self.clip_delegate = ClipDelegate(self.segment_list)
        self.segment_list.setItemDelegate(self.clip_delegate)
        self.segment_list.setUniformItemSizes(True)
        self.segment_list.setMouseTracking(True)
        self.segment_list.setMinimumHeight(64)
        self.segment_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.segment_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.addWidget(self.segment_list, 1)
        return panel

    def _settings_panel(self) -> QFrame:
        panel, body = _panel()
        self.option_layout = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.option_layout.setSpacing(13)
        body.addLayout(self.option_layout)

        devices = QGridLayout()
        devices.setSpacing(7)
        devices.addWidget(_label("导出设备"), 0, 0, 1, 2)
        self.target_checks = {}
        for i, (target, title) in enumerate((
            ("iphone", "iPhone / iPad\nJPG + MOV"),
            ("android", "标准 Android\nMP.jpg"),
            ("vivo", "vivo / iQOO\nJPG + MP4"),
            ("windows", "Windows\nJPG + MP4"),
        )):
            check = DeviceCheckBox(target, title)
            check.setObjectName("device")
            check.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            self.target_checks[target] = check
            devices.addWidget(check, 1 + i // 2, i % 2)
        devices.setColumnStretch(0, 1)
        devices.setColumnStretch(1, 1)
        self.option_layout.addLayout(devices, 1)

        options = QGridLayout()
        options.setVerticalSpacing(5)
        options.setHorizontalSpacing(10)
        self.quality_combo = _choices("画质", [("快速", "fast"), ("均衡", "balanced"), ("高画质", "high")])
        self.quality_combo.setCurrentIndex(1)
        self.resolution_combo = _choices("分辨率", [
            ("原分辨率", "original"), ("最高 1080p", "1080p"), ("最高 720p", "720p"),
        ])
        self.encoder_combo = _choices("编码器", [
            ("CPU · x264", "cpu"), ("自动硬件加速", "auto"), ("NVIDIA NVENC", "nvenc"),
            ("Intel QSV", "qsv"), ("AMD AMF", "amf"),
        ])
        self.encoder_combo.setToolTip("硬件编码失败时自动回退到 CPU")
        self.jobs_combo = _choices("并行任务", [("自动", "auto"), ("单任务", "1"), ("双任务", "2")])
        self.mute_check = ExportMuteSwitch("静音导出")
        self.mute_check.setToolTip("仅影响导出的文件，预览声音单独设置")
        for i, (title, combo) in enumerate((
            ("画质", self.quality_combo), ("分辨率", self.resolution_combo),
            ("编码器", self.encoder_combo), ("并行任务", self.jobs_combo),
        )):
            row, col = divmod(i, 2)
            options.addWidget(_label(title, "muted"), row * 2, col)
            options.addWidget(combo, row * 2 + 1, col)
            options.setColumnStretch(col, 1)
        options.addWidget(self.mute_check, 4, 0, 1, 2)
        self.option_layout.addLayout(options, 1)
        return panel

    def _footer(self) -> QFrame:
        footer = QFrame()
        footer.setObjectName("footer")
        body = QVBoxLayout(footer)
        body.setContentsMargins(20, 6, 20, 13)
        body.setSpacing(4)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        body.addWidget(self.progress_bar)
        row = QHBoxLayout()
        self.status_label = _label("选择视频开始剪辑", "status")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.status_label, 1)
        self.log_button = QPushButton("详情")
        self.log_button.setObjectName("details")
        self.log_button.setCheckable(True)
        row.addWidget(self.log_button)
        self.open_folder_button = QPushButton("打开成品文件夹")
        self.open_folder_button.setObjectName("link")
        self.open_folder_button.setEnabled(False)
        self.open_folder_button.hide()
        row.addWidget(self.open_folder_button)
        body.addLayout(row)
        self.log_edit = QTextEdit()
        self.log_edit.setReadOnly(True)
        self.log_edit.document().setMaximumBlockCount(500)
        self.log_edit.setFixedHeight(92)
        self.log_edit.hide()
        self.log_button.toggled.connect(self.log_edit.setVisible)
        body.addWidget(self.log_edit)
        output = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setObjectName("outputPath")
        self.output_edit.setPlaceholderText("默认保存到视频所在目录的 Live图成品 文件夹")
        self.browse_output_button = QPushButton("选择目录")
        self.browse_output_button.setObjectName("link")
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setEnabled(False)
        self.cancel_button.hide()
        self.convert_button = QPushButton()
        self.convert_button.setObjectName("primaryButton")
        self.convert_button.setIconSize(QSize(17, 17))
        output.setSpacing(12)
        output.addWidget(_label("保存到", "muted"))
        output.addWidget(self.output_edit, 1)
        output.addWidget(self.browse_output_button)
        output.addWidget(self.cancel_button)
        output.addWidget(self.convert_button)
        body.addLayout(output)
        return footer

    def _arrange(self) -> None:
        batch = self.layout_combo.currentData() == "list"
        grid = self.workspace
        for widget in (self.editor, self.clip_panel, self.settings_panel):
            grid.removeWidget(widget)
        grid.setRowStretch(0, 1)
        grid.setColumnStretch(0, 4 if batch else 5)
        grid.setColumnStretch(1, 5 if batch else 3)
        if batch:
            grid.addWidget(self.clip_panel, 0, 0)
            grid.addWidget(self.editor, 0, 1)
            grid.addWidget(self.settings_panel, 1, 0, 1, 2)
            self.option_layout.setDirection(QBoxLayout.Direction.LeftToRight)
        else:
            grid.addWidget(self.editor, 0, 0, 2, 1)
            grid.addWidget(self.clip_panel, 0, 1)
            grid.addWidget(self.settings_panel, 1, 1)
            self.option_layout.setDirection(QBoxLayout.Direction.TopToBottom)
        for i in range(len(self._clips)):
            self._update_row(i)

    def _apply_theme(self) -> None:
        choice = self.theme_combo.currentData()
        dark = choice == "dark" or (
            choice == "system" and QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        )
        self.setStyleSheet(DARK_STYLE if dark else APP_STYLE)
        colors = DARK if dark else LIGHT
        self.editor.apply_theme(colors)
        self.clip_delegate.colors = colors
        self.segment_list.viewport().update()
        for button in (*self.target_checks.values(), self.mute_check):
            button.colors = colors
            button.update()
        self.layout_combo.setTabIcon(0, symbol("edit", colors["ink"]))
        self.layout_combo.setTabIcon(1, symbol("list", colors["ink"]))
        for index in range(self.theme_combo.count()):
            self.theme_combo.setItemIcon(index, symbol("appearance", colors["ink"]))
        for button, name, tint in (
            (self.browse_input_button, "plus", "accent"),
            (self.add_segment_button, "plus", "accent"),
            (self.remove_segment_button, "trash", "muted"),
            (self.browse_output_button, "folder", "accent"),
            (self.open_folder_button, "folder", "accent"),
            (self.log_button, "details", "muted"),
            (self.convert_button, "export", "on_primary"),
        ):
            button.setIcon(symbol(name, colors[tint]))
        for widget in (self.drop_area, self.cover_slider):
            widget.dark = dark
            widget.update()

    def _preferences(self) -> dict[str, QComboBox]:
        return {
            "theme": self.theme_combo, "layout": self.layout_combo, "quality": self.quality_combo,
            "resolution": self.resolution_combo, "encoder": self.encoder_combo, "jobs": self.jobs_combo,
        }

    def _restore_preferences(self) -> None:
        if self._settings is None:
            return
        for key, combo in self._preferences().items():
            index = combo.findData(self._settings.value(key, ""))
            if index >= 0:
                combo.setCurrentIndex(index)
        self.editor.preview_mute.setChecked(self._settings.value("previewMuted", False, type=bool))
        targets = self._settings.value("targets", "", type=str).split(",")
        for target, box in self.target_checks.items():
            box.setChecked(target in targets)
        directory = self._settings.value("directory", "", type=str)
        if directory and Path(directory).is_dir():
            self.output_edit.setText(directory)

    def _save_preferences(self) -> None:
        if self._settings is None:
            return
        for key, combo in self._preferences().items():
            self._settings.setValue(key, combo.currentData())
        self._settings.setValue("targets", ",".join(t for t, b in self.target_checks.items() if b.isChecked()))
        self._settings.setValue("directory", self.output_edit.text().strip())
        self._settings.setValue("previewMuted", self.editor.preview_mute.isChecked())

    def _connect_signals(self) -> None:
        # Keep Space available for text entry and native activation of focused switches.
        for widget in (self.drop_area, self.segment_list, self.cover_slider, self.start_slider):
            shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), widget)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.editor.toggle_playback)
        self.browse_input_button.clicked.connect(self.choose_input)
        self.browse_output_button.clicked.connect(self.choose_output)
        self.drop_area.files_dropped.connect(self.set_input_paths)
        self.drop_area.clicked.connect(self.choose_input)
        self.input_edit.editingFinished.connect(self._typed_input_finished)
        self.input_edit.textChanged.connect(self._input_changed)
        self.output_edit.textChanged.connect(self.update_action_state)
        self.editor.changed.connect(self._segment_changed)
        self.editor.thumbnail.connect(self._thumbnail)
        self.editor.decoder.ready.connect(self._fill_posters)
        self.layout_combo.currentChanged.connect(self._fill_posters)
        self._poster.ready.connect(self._poster_ready)
        self._poster.failed.connect(self._poster_ready)
        self.segment_list.verticalScrollBar().valueChanged.connect(self._fill_posters)
        self.add_segment_button.clicked.connect(self.add_segment)
        self.remove_segment_button.clicked.connect(self.remove_segment)
        self.segment_list.currentRowChanged.connect(self._segment_selected)
        self.layout_combo.currentChanged.connect(self._arrange)
        self.theme_combo.currentIndexChanged.connect(self._apply_theme)
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._apply_theme)
        for check in self.target_checks.values():
            check.toggled.connect(self.update_action_state)
        self.convert_button.clicked.connect(self.start_conversion)
        self.cancel_button.clicked.connect(self.cancel_conversion)
        self.open_folder_button.clicked.connect(self.open_result_folder)

    def choose_input(self) -> None:
        if self.editor.frames:
            self.editor.suspend()
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择一个或多个视频", "",
            "视频文件 (*.mp4 *.mov *.mkv *.avi *.m4v *.webm);;所有文件 (*.*)",
        )
        if files:
            self.set_input_paths(files)

    def choose_output(self) -> None:
        if self.editor.frames:
            self.editor.suspend()
        folder = QFileDialog.getExistingDirectory(self, "选择成品保存目录", self.output_edit.text())
        if folder:
            self.output_edit.setText(folder)

    def _invalidate_input(self) -> None:
        self._pending_paths = ()
        if self._probe_worker:
            self._probe_worker.cancel()
        self._accept_probe = False
        self._stop_posters()
        self._clips.clear()
        self._saved.clear()
        self._current_segment_index = 0
        self._video_info = None
        self._result_dir = None
        self.open_folder_button.setEnabled(False)
        self.open_folder_button.hide()
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        self.editor.clear()
        self.info_label.setText("全程在本机处理")
        self.status_label.setText("选择视频开始剪辑")
        self._refresh_segment_list()
        self.update_action_state()

    def _input_changed(self) -> None:
        if self._video_info or self._probe_thread:
            self._invalidate_input()
        self.update_action_state()

    def _typed_input_finished(self) -> None:
        path = self.input_edit.text().strip().strip('"')
        if path and not self._video_info and not self._accept_probe:
            self.set_input_path(path)

    def set_input_path(self, filename: str) -> None:
        self.set_input_paths([filename])

    def set_input_paths(self, filenames: list[str]) -> None:
        if self._busy or not filenames:
            return
        self._invalidate_input()
        paths = tuple(dict.fromkeys(Path(name) for name in filenames))
        with QSignalBlocker(self.input_edit):
            self.input_edit.setText(str(paths[0]))
        self.status_label.setText(f"正在读取 {len(paths)} 个视频…")
        self.editor.clear("正在读取视频信息…")
        if self._probe_thread:
            self._pending_paths = paths
        else:
            self._start_probe(paths)

    def _start_probe(self, paths: tuple[Path, ...]) -> None:
        try:
            self._toolchain = Toolchain.discover()
        except Exception as exc:
            self._probe_failed(str(exc))
            return
        self._accept_probe = True
        self._probe_cache = ProbeCache(probe_video)
        thread = QThread(self)
        worker = ProbeWorker(self._probe_cache, paths, self._toolchain)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.succeeded.connect(self._imported)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._probe_thread_finished)
        thread.finished.connect(thread.deleteLater)
        self._probe_thread = thread
        self._probe_worker = worker
        thread.start()

    def _probe_thread_finished(self) -> None:
        self._probe_thread = None
        self._probe_worker = None
        if self._closing:
            self.close()
        elif self._pending_paths:
            paths, self._pending_paths = self._pending_paths, ()
            self._start_probe(paths)

    @Slot(object, object)
    def _imported(self, videos: dict[Path, VideoInfo], errors: list[str]) -> None:
        if self._closing or not self._accept_probe:
            return
        self._accept_probe = False
        if not videos:
            self._probe_failed("\n".join(errors))
            return
        self._clips = [Clip.create(path, info) for path, info in videos.items()]
        if not self.output_edit.text().strip():
            self.output_edit.setText(str(self._clips[0].path.parent / "Live图成品"))
        self._current_segment_index = 0
        self._refresh_segment_list()
        self._load_segment(0)
        self.drop_area.setFocus()
        self._log(f"已导入 {len(videos)} 个视频")
        if errors:
            self._log("\n".join(errors))
            self.status_label.setText(f"已导入 {len(videos)} 个视频，跳过 {len(errors)} 个，请查看详情")
            self.log_button.setChecked(True)

    def apply_video_info(self, info: VideoInfo) -> None:
        """Populate the editor when the caller already knows the video metadata."""
        if info.duration < 1.0:
            self._probe_failed("视频不足 1 秒，无法创建 Live 图片段")
            return
        self._accept_probe = True
        self._imported({Path(self.input_edit.text().strip()): info}, [])

    def _probe_failed(self, message: str) -> None:
        self._accept_probe = False
        self._video_info = None
        self.editor.clear("读取失败，点击重新选择")
        self.status_label.setText("无法读取视频，请查看详情")
        self._log(message)
        self.log_button.setChecked(True)
        self.update_action_state()

    def _update_row(self, index: int) -> None:
        clip = self._clips[index]
        seg = clip.segment
        end = seg.start_time + seg.duration
        times = f"{format_time(seg.start_time)} → {format_time(end)}"
        cover = f"封面 {format_time(seg.cover_time)}"
        title = f"片段 {index + 1}"
        if index in self._saved:
            title += "  ✓"
        title += "   " + clip.path.name
        if self.layout_combo.currentData() == "list":
            times += "   " + cover
        item = self.segment_list.item(index)
        item.setText(f"{title}\n{times}")
        item.setToolTip(f"{clip.path}\n{times}\n{cover}")

    def _refresh_segment_list(self) -> None:
        with QSignalBlocker(self.segment_list):
            self.segment_list.clear()
            for i in range(len(self._clips)):
                self.segment_list.addItem(QListWidgetItem())
                self._update_row(i)
            if not self._clips:
                self.segment_list.addItem("暂无片段")
                self.segment_list.item(0).setFlags(Qt.ItemFlag.NoItemFlags)
            self.segment_list.setCurrentRow(self._current_segment_index)
        self._update_count()

    def _load_segment(self, index: int) -> None:
        clip = self._clips[index]
        self._current_segment_index = index
        self._video_info = info = clip.info
        with QSignalBlocker(self.input_edit):
            self.input_edit.setText(str(clip.path))
            self.input_edit.setCursorPosition(len(self.input_edit.text()))
        self.input_edit.setToolTip(str(clip.path))
        audio = "有音轨" if info.has_audio else "无音轨"
        self.info_label.setText(
            f"{format_time(info.duration)}   ·   {info.width} × {info.height}   ·   "
            f"{info.fps:.2f} fps   ·   {audio}"
        )
        self.editor.load(
            clip.path, info.duration, clip.segment, getattr(self._toolchain, "ffmpeg", None),
            has_audio=info.has_audio,
        )
        self.status_label.setText("视频已就绪")
        self.update_action_state()

    def _segment_selected(self, row: int) -> None:
        if 0 <= row < len(self._clips) and row != self._current_segment_index:
            self._load_segment(row)

    def _segment_changed(self, segment: ClipSegment) -> None:
        index = self._current_segment_index
        if self._clips:
            self._clips[index].segment = segment
            self._saved.pop(index, None)
            self._update_row(index)

    def _thumbnail(self, pixmap: QPixmap) -> None:
        item = self.segment_list.currentItem()
        if item:
            self._set_icon(item, pixmap)

    @staticmethod
    def _set_icon(item: QListWidgetItem, pixmap: QPixmap) -> None:
        if pixmap.isNull():
            item.setIcon(QIcon())
            return
        icon = pixmap.scaled(
            124, 84, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        item.setIcon(QIcon(icon))

    def _stop_posters(self) -> None:
        self._poster_index = None
        self._poster.reset(clear_cache=True)

    @Slot()
    def _fill_posters(self) -> None:
        # Fetch only visible thumbnails, one at a time, after the active clip is ready.
        if self._busy or self._closing or self._poster_index is not None or not self.editor.frames:
            return
        if self._toolchain is None:
            return
        listing = self.segment_list
        top = max(0, listing.indexAt(QPoint(3, 3)).row())
        for index in range(top, len(self._clips)):
            item = listing.item(index)
            if not listing.visualItemRect(item).intersects(listing.viewport().rect()):
                break
            if index == self._current_segment_index or not item.icon().isNull():
                continue
            if item.data(Qt.ItemDataRole.UserRole):
                continue
            self._poster_index = index
            clip = self._clips[index]
            at = min(clip.segment.cover_time, max(0, clip.info.duration - 1 / OUTPUT_FPS))
            self._poster.request(self._toolchain.ffmpeg, clip.path, at, 1 / OUTPUT_FPS)
            return

    def _poster_ready(self, frames) -> None:
        index, self._poster_index = self._poster_index, None
        if index is None:
            return
        item = self.segment_list.item(index)
        if item and index != self._current_segment_index:
            if isinstance(frames, tuple):
                self._set_icon(item, pixmap_for(frames[0]))
            if item.icon().isNull():
                item.setData(Qt.ItemDataRole.UserRole, True)
        self._fill_posters()

    def add_segment(self) -> None:
        if self._busy:
            return
        if not self._clips:
            self.choose_input()
            return
        clip = self._clips[self._current_segment_index]
        start = round(clip.segment.start_time + clip.segment.duration, 2)
        if clip.info.duration - start < 1:
            start = 0.0
        self._clips.append(Clip.create(clip.path, clip.info, start))
        index = len(self._clips) - 1
        self.segment_list.addItem(QListWidgetItem())
        self._update_row(index)
        self.segment_list.setCurrentRow(index)
        self._update_count()

    def _update_count(self) -> None:
        count = len(self._clips)
        self.list_title.setText(f"片段列表 · {count}" if count else "片段列表")
        self.add_segment_button.setEnabled(not self._busy)
        self.remove_segment_button.setEnabled(count > 1 and not self._busy)
        self.convert_button.setText(
            f"生成 {count} 个片段的 Live 图" if count > 1 else "生成所选设备的 Live 图"
        )

    def remove_segment(self) -> None:
        if len(self._clips) <= 1 or self._busy:
            return
        index = self._current_segment_index
        self._stop_posters()
        self._clips.pop(index)
        self._saved.clear()
        index = min(index, len(self._clips) - 1)
        with QSignalBlocker(self.segment_list):
            self.segment_list.takeItem(self._current_segment_index)
            self.segment_list.setCurrentRow(index)
            for row in range(len(self._clips)):
                self._update_row(row)
        self._update_count()
        self._load_segment(index)

    def update_action_state(self, *_args) -> None:
        has_target = any(box.isChecked() for box in self.target_checks.values())
        ready = (
            not self._busy and self._video_info is not None
            and Path(self.input_edit.text().strip()).is_file()
            and bool(self.output_edit.text().strip()) and has_target
        )
        self.convert_button.setEnabled(ready)
        if self._video_info and not self._busy:
            if not has_target:
                self.status_label.setText("请至少选择一种兼容设备")
            elif self.status_label.text() == "请至少选择一种兼容设备":
                self.status_label.setText("视频已就绪")

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.content.setEnabled(not busy)
        self.output_edit.setEnabled(not busy)
        self.browse_output_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
        self.cancel_button.setVisible(busy)
        self.update_action_state()

    def _build_conversion_options(self) -> tuple[ConversionOptions, ...]:
        if not self._clips or self._video_info is None:
            raise ValueError("请先选择并分析视频")
        targets = frozenset(t for t, box in self.target_checks.items() if box.isChecked())
        output = self.output_edit.text().strip()
        if not output:
            raise ValueError("请选择保存目录")
        results = []
        for index, clip in enumerate(self._clips, 1):
            segment = clip.segment
            option = ConversionOptions(
                input_path=clip.path, output_dir=Path(output),
                start_time=segment.start_time, duration=segment.duration, cover_time=segment.cover_time,
                mute=self.mute_check.isChecked(), quality=self.quality_combo.currentData(),
                targets=targets, segment_label=f"片段{index:02d}" if len(self._clips) > 1 else "",
                resolution=self.resolution_combo.currentData(), encoder=self.encoder_combo.currentData(),
            )
            try:
                option.validate(clip.info.duration)
            except ValueError as exc:
                self.segment_list.setCurrentRow(index - 1)
                raise ValueError(f"片段 {index}：{exc}") from exc
            results.append(option)
        return tuple(results)

    def _parallelism(self) -> int:
        choice = self.jobs_combo.currentData()
        if choice != "auto":
            return int(choice)
        large = any(c.info.width * c.info.height > 2560 * 1440 for c in self._clips)
        return 2 if not large and (os.cpu_count() or 1) >= 8 else 1

    def start_conversion(self) -> None:
        if self._video_info is None or self._busy or self._convert_thread:
            return
        try:
            toolchain = self._toolchain or Toolchain.discover()
            options = self._build_conversion_options()
        except Exception as exc:
            QMessageBox.warning(self, "无法开始", str(exc))
            return
        self._save_preferences()
        self._stop_posters()
        self.editor.suspend()
        self._saved.clear()
        for index in range(len(self._clips)):
            self._update_row(index)
        self.progress_bar.setValue(0)
        self.status_label.setText("开始转换")
        self._last_stage = ""
        self._result_dir = None
        self.open_folder_button.setEnabled(False)
        self.open_folder_button.hide()
        self.progress_bar.show()
        self.set_busy(True)
        thread = QThread(self)
        worker = BatchConversionWorker(
            Converter(toolchain, probe_fn=self._probe_cache), options, self._parallelism()
        )
        self._log(f"生成 {len(options)} 个片段，同时处理 {worker.max_workers} 个")
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.saved.connect(self._on_saved)
        worker.completed.connect(self._on_completed)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._conversion_thread_finished)
        thread.finished.connect(thread.deleteLater)
        self._convert_thread = thread
        self._convert_worker = worker
        thread.start()

    def _log(self, text: str) -> None:
        cursor = self.log_edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(text + "\n")
        self.log_edit.setTextCursor(cursor)

    @Slot(int, str)
    def _on_progress(self, value: int, text: str) -> None:
        if not self._busy or not self.cancel_button.isEnabled():
            return
        self.progress_bar.setValue(value)
        self.status_label.setText(f"{value}%   {text}")
        if self._last_stage != text:
            self._log(f"{value:3d}%  {text}")
            self._last_stage = text

    @Slot(int, object)
    def _on_saved(self, index: int, bundle: OutputBundle) -> None:
        self._saved[index] = bundle
        self._update_row(index)
        self._result_dir = bundle.directory if len(self._clips) == 1 else bundle.directory.parent
        self.open_folder_button.setEnabled(True)
        self.open_folder_button.show()
        self._log(f"✓ 片段 {index + 1} 已保存到 {bundle.directory}")

    @Slot(object)
    def _on_completed(self, bundles: tuple[OutputBundle, ...]) -> None:
        self.progress_bar.setValue(100)
        self.status_label.setText(f"转换完成，已保存 {len(bundles)} 个片段")
        self._log(self.status_label.text())

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        cancelled = "取消" in message
        summary = "已取消" if cancelled else "转换失败，请查看详情"
        self.status_label.setText(f"{summary}，已保存 {len(self._saved)} / {len(self._clips)} 个片段")
        self._log(message)
        if not cancelled:
            self.log_button.setChecked(True)

    def _conversion_thread_finished(self) -> None:
        self._convert_thread = None
        self._convert_worker = None
        self.set_busy(False)
        if self._closing:
            self.close()
        elif not self.editor.frames:
            self.editor.request_preview()
        else:
            self._fill_posters()

    def cancel_conversion(self) -> None:
        if self._convert_worker:
            self.status_label.setText("正在取消…")
            self.cancel_button.setEnabled(False)
            self._convert_worker.cancel()

    def open_result_folder(self) -> None:
        if self._result_dir and self._result_dir.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._result_dir.resolve())))

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        self.editor.pause()
        self._poster.shutdown()
        self.editor.decoder.shutdown()
        if self._probe_thread or self._convert_thread:
            event.ignore()
            self.setEnabled(False)
            if self._probe_worker:
                self._probe_worker.cancel()
            self.cancel_conversion()
            self.status_label.setText("正在结束后台任务…")
            return
        self._save_preferences()
        super().closeEvent(event)
