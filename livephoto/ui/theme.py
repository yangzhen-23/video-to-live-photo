# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from string import Template

from .icons import app_icon as app_icon

LIGHT = dict(
    page="#f5f5f7", panel="#ffffff", field="#f3f3f6", edge="#e4e4e9", ink="#1d1d1f",
    muted="#64646b", faint="#92929a", hover="#ebebef", selected="#e5f1ff", tab="#ffffff",
    accent="#0066cc", primary="#0071e3", on_primary="#ffffff", active="#0062c7",
    track="#d9d9df", handle="#ffffff", dialog="#f4f7fb", dialog_ink="#17233c",
)
DARK = dict(
    page="#161618", panel="#242426", field="#313134", edge="#39393e", ink="#f5f5f7",
    muted="#b1b1ba", faint="#8d8d96", hover="#3a3a3f", selected="#16395c", tab="#505055",
    accent="#71b8ff", primary="#0a75df", on_primary="#ffffff", active="#005ebd",
    track="#515157", handle="#f6f6f8", dialog="#242426", dialog_ink="#f5f5f7",
)

_STYLE = Template("""
QMainWindow, QWidget#root, QWidget#scrollContent, QScrollArea {
    background: $page; color: $ink; border: none;
}
QWidget {
    color: $ink; font-size: 14px;
    font-family: "Segoe UI Variable", "Segoe UI", "PingFang SC", "Microsoft YaHei UI";
}
QLabel { background: transparent; }
QLabel#muted, QLabel#info, QLabel#status { color: $muted; font-size: 13px; }
QLabel#title { font-size: 19px; font-weight: 700; }
QLabel#section { font-size: 16px; font-weight: 700; }
QLabel#position { color: $muted; font-size: 13px; font-weight: 500; }
QFrame#header { background: $panel; border-bottom: 1px solid $edge; }
QFrame#footer { background: $panel; border-top: 1px solid $edge; }
QFrame#panel, QWidget#editor {
    background: $panel; border: 1px solid $edge; border-radius: 18px;
}
QFrame#controls { background: transparent; border: none; }
QFrame#segments { background: $field; border: 1px solid $edge; border-radius: 12px; }
QTabBar::tab {
    border: 1px solid transparent; border-radius: 9px; padding: 5px 15px;
    background: transparent; color: $muted; font-size: 13px; min-height: 18px;
}
QTabBar::tab:!selected:hover { color: $ink; background: $hover; }
QTabBar::tab:selected { color: $ink; background: $tab; border-color: $edge; font-weight: 600; }
QTabBar:focus::tab:selected { border-color: $accent; }
QLineEdit, QDoubleSpinBox, QComboBox, QTextEdit {
    background: $field; color: $ink; border: 1px solid transparent; border-radius: 9px;
    padding: 5px 10px; min-height: 21px; selection-background-color: $primary;
    selection-color: $on_primary;
}
QLineEdit#inputPath { background: transparent; font-size: 14px; font-weight: 500; }
QLineEdit#inputPath:hover, QLineEdit#inputPath:focus { background: $panel; }
QLineEdit#outputPath { font-size: 13px; }
QDoubleSpinBox { font-size: 15px; font-weight: 500; }
QComboBox::drop-down { width: 23px; border: none; }
QComboBox::down-arrow { width: 0px; height: 0px; }
QComboBox QAbstractItemView {
    background: $panel; color: $ink; selection-background-color: $selected;
    selection-color: $accent; border: 1px solid $edge; outline: none;
}
QComboBox#appearance { border-radius: 15px; font-size: 13px; padding: 4px 10px; }
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus {
    border-color: $accent;
}
QPushButton {
    background: $field; border: 1px solid transparent; border-radius: 10px;
    min-height: 20px; padding: 5px 12px; font-weight: 500; font-size: 13px;
}
QPushButton:hover { background: $hover; }
QPushButton:pressed, QPushButton:checked { background: $selected; color: $accent; }
QPushButton:focus { border-color: $accent; }
QPushButton#primaryButton {
    background: $primary; color: $on_primary; min-height: 24px;
    font-size: 14px; font-weight: 600; padding: 7px 20px; border-radius: 20px;
}
QPushButton#primaryButton:hover { background: $active; }
QPushButton#chooseVideo {
    background: $panel; color: $accent; border-color: $edge;
    padding: 5px 13px; border-radius: 16px; font-weight: 600; font-size: 14px;
}
QPushButton#chooseVideo:hover { background: $selected; }
QPushButton#add, QPushButton#link, QPushButton#details, QPushButton#remove,
QPushButton#frame, QPushButton#sound {
    background: transparent; padding: 4px 7px; color: $accent; border-radius: 9px;
}
QPushButton#remove, QPushButton#details { color: $muted; }
QPushButton#frame { padding: 0px; min-height: 30px; border-radius: 16px; }
QPushButton#sound { color: $ink; border-radius: 15px; padding: 4px 9px; background: $field; }
QPushButton#sound:checked { color: $accent; background: $selected; }
QPushButton#add:hover, QPushButton#link:hover, QPushButton#details:hover,
QPushButton#remove:hover, QPushButton#frame:hover, QPushButton#sound:hover { background: $hover; }
QPushButton#play { background: $ink; padding: 0; min-height: 36px; border-radius: 19px; }
QPushButton#play:hover { background: $accent; }
QPushButton:disabled, QComboBox:disabled, QDoubleSpinBox:disabled, QLineEdit:disabled,
QPushButton#add:disabled, QPushButton#remove:disabled, QPushButton#link:disabled,
QPushButton#sound:disabled, QCheckBox:disabled { color: $faint; }
QPushButton#primaryButton:disabled { background: $edge; color: $muted; }
QPushButton#play:disabled { background: $track; }
QLabel:disabled { color: $faint; }
QListWidget#segmentList {
    color: $ink; border: none; background: $panel; outline: none;
}
QListWidget#segmentList::item {
    color: $ink; background: $panel; border-radius: 11px; margin: 1px 0;
}
QListWidget#segmentList::item:hover { color: $ink; background: $hover; }
QListWidget#segmentList::item:selected { color: $accent; background: $selected; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator:unchecked {
    width: 15px; height: 15px; border: 1px solid $faint; border-radius: 4px; background: $field;
}
QCheckBox::indicator:unchecked:hover { border: 1px solid $accent; background: $hover; }
QSlider::groove:horizontal { height: 5px; border-radius: 2px; background: $track; }
QSlider::sub-page:horizontal { background: $primary; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 16px; height: 16px; margin: -7px 0; background: $handle;
    border-radius: 9px; border: 1px solid #b0b0ba;
}
QSlider::handle:horizontal:focus { border-color: $accent; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: $track; min-height: 26px; border-radius: 4px; }
QScrollBar::handle:vertical:hover { background: $faint; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QProgressBar { background: $edge; max-height: 4px; border-radius: 2px; border: none; }
QProgressBar::chunk { background: $primary; border-radius: 2px; }
QMessageBox { background: $dialog; }
QMessageBox QLabel { color: $dialog_ink; background: transparent; }
QMessageBox QLabel#qt_msgbox_label { min-width: 0px; }
QMessageBox QLabel#qt_msgboxex_icon_label { min-width: 0px; }
QMessageBox QPushButton { background: $panel; color: $dialog_ink; min-width: 72px; }
QMessageBox QPushButton:hover { background: $hover; }
QToolTip { background: $panel; color: $ink; border: 1px solid $edge; padding: 5px; }
""")

APP_STYLE = _STYLE.substitute(LIGHT)
DARK_STYLE = _STYLE.substitute(DARK)
