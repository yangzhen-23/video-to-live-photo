# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""Small native Qt controls with shared light and dark palettes."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QCheckBox, QStyle, QStyledItemDelegate, QTabBar

from .icons import symbol
from .theme import LIGHT


class LayoutTabs(QTabBar):
    def __init__(self) -> None:
        super().__init__()
        self.setAccessibleName("工作区布局")
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setIconSize(QSize(17, 17))
        for title, value in (("预览剪辑", "edit"), ("批量列表", "list")):
            self.setTabData(self.addTab(title), value)

    def currentData(self) -> str:
        return self.tabData(self.currentIndex())

    def findData(self, value: str) -> int:
        return next((i for i in range(self.count()) if self.tabData(i) == value), -1)


class DeviceCheckBox(QCheckBox):
    colors = LIGHT

    def __init__(self, target: str, title: str) -> None:
        super().__init__(title)
        self.target = target
        self.title, self.formats = title.split("\n")
        self.setAccessibleName(title.replace("\n", "，"))
        self.setMinimumWidth(135)

    def hitButton(self, point: QPoint) -> bool:
        return self.rect().contains(point)

    def sizeHint(self) -> QSize:
        return QSize(160, 53)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = self.colors
        selected = self.isChecked()
        ink = colors["accent" if selected else "ink"]
        if not self.isEnabled():
            ink = colors["faint"]
        fill = "selected" if selected else "hover" if self.underMouse() else "field"
        border = colors["primary"] if self.hasFocus() or selected else colors[fill]
        p.setBrush(QColor(colors[fill]))
        p.setPen(QPen(QColor(border), 1.7 if self.hasFocus() else 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 11, 11)
        y = self.height() // 2
        compact = self.width() < 153
        if not compact:
            symbol(self.target, ink).paint(p, QRect(10, y - 11, 22, 22))
        x = 11 if compact else 40
        text_width = self.width() - x - 26
        font = QFont(self.font())
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor(ink))
        p.drawText(QRect(x, y - 20, text_width, 22), Qt.AlignmentFlag.AlignVCenter, self.title)
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Normal)
        p.setFont(font)
        p.setPen(QColor(colors["accent" if selected else "muted"]))
        p.drawText(QRect(x, y, text_width, 19), Qt.AlignmentFlag.AlignVCenter, self.formats)
        if selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(colors["primary"]))
            p.drawEllipse(self.width() - 24, y - 8, 16, 16)
            symbol("check", "#ffffff").paint(p, QRect(self.width() - 23, y - 7, 14, 14))


class ExportMuteSwitch(QCheckBox):
    colors = LIGHT

    def sizeHint(self) -> QSize:
        return QSize(116, 28)

    def hitButton(self, point: QPoint) -> bool:
        return self.rect().contains(point)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = self.colors
        p.setPen(QColor(colors["ink" if self.isEnabled() else "faint"]))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter, self.text())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(colors["primary" if self.isChecked() else "track"]))
        if self.hasFocus():
            p.setPen(QPen(QColor(colors["accent"]), 1.5))
        x, y = self.width() - 40, self.height() // 2
        p.drawRoundedRect(x, y - 11, 38, 22, 11, 11)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(x + (18 if self.isChecked() else 2), y - 9, 18, 18)


class ClipDelegate(QStyledItemDelegate):
    colors = LIGHT

    def sizeHint(self, option, index) -> QSize:
        return QSize(190, 58)

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        colors = self.colors
        rect = option.rect.adjusted(0, 1, -1, -1)
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        title, _, times = text.partition("\n")
        if not times:
            painter.setPen(QColor(colors["muted"]))
            painter.drawText(option.widget.viewport().rect(), Qt.AlignmentFlag.AlignCenter, title)
            painter.restore()
            return
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["selected" if selected else "hover"]))
            painter.drawRoundedRect(rect, 11, 11)

        tile = QRect(rect.left() + 8, rect.top() + 8, 68, 40)
        mask = QPainterPath()
        mask.addRoundedRect(QRectF(tile), 7, 7)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon and not icon.isNull():
            image = icon.pixmap(136, 84)
            crop = tile.size().scaled(image.size(), Qt.AspectRatioMode.KeepAspectRatio)
            source = QRect(QPoint(), crop)
            source.moveCenter(image.rect().center())
            painter.save()
            painter.setClipPath(mask)
            painter.drawPixmap(tile, image, source)
            painter.restore()
        else:
            painter.fillPath(mask, QColor(colors["field"]))
            symbol("play", colors["faint"]).paint(painter, tile.center().x() - 7, tile.center().y() - 7, 14, 14)
        font = QFont(option.font)
        x = tile.right() + 12
        width = max(0, rect.right() - x - 9)
        for i, line in enumerate((title, times)):
            font.setWeight(QFont.Weight.DemiBold if i == 0 else QFont.Weight.Normal)
            font.setPixelSize(14 if i == 0 else 13)
            painter.setFont(font)
            ink = colors["ink" if i == 0 else "muted"]
            painter.setPen(QColor(colors["accent"] if selected else ink))
            visible = painter.fontMetrics().elidedText(line, Qt.TextElideMode.ElideMiddle, width)
            painter.drawText(QRect(x, rect.top() + 7 + i * 21, width, 21),
                             Qt.AlignmentFlag.AlignVCenter, visible)
        painter.restore()
