# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""Resolution-independent application artwork and controls, drawn with Qt."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
    QRadialGradient,
)


def _stroke(color: QColor, width: float) -> QPen:
    return QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def _triangle(painter: QPainter, color: QColor, radius: float = 1.6) -> None:
    # A round join softens the three corners of the play symbol at small sizes.
    painter.setBrush(color)
    painter.setPen(_stroke(color, radius))
    painter.drawPolygon(QPolygonF([QPointF(6, 4), QPointF(19, 12), QPointF(6, 20)]))


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 36, 40, 48, 64, 80, 128, 256):
        image = QPixmap(size, size)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size / 100, size / 100)
        tile = QPainterPath()
        tile.addRoundedRect(QRectF(1, 1, 98, 98), 24, 24)
        color = QLinearGradient(15, 0, 75, 100)
        color.setColorAt(0, QColor("#4be0f4"))
        color.setColorAt(0.46, QColor("#087dff"))
        color.setColorAt(1, QColor("#5640e7"))
        painter.fillPath(tile, color)
        glow = QRadialGradient(90, 100, 71)
        glow.setColorAt(0, QColor("#d385ff"))
        glow.setColorAt(1, QColor(135, 82, 255, 0))
        painter.fillPath(tile, glow)
        painter.setPen(QPen(QColor(255, 255, 255, 94), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(tile)
        painter.translate(50, 50)
        for angle, opacity in ((-21, 100), (-10, 135), (0, 255)):
            painter.save()
            painter.rotate(angle)
            painter.setPen(QPen(QColor(255, 255, 255, opacity), 5.4))
            painter.setBrush(QColor(255, 255, 255, 26))
            painter.drawRoundedRect(QRectF(-27, -23, 54, 46), 11, 11)
            painter.restore()
        painter.scale(1.32, 1.32)
        painter.translate(-11, -12)
        _triangle(painter, QColor("white"), 3.6)
        painter.end()
        icon.addPixmap(image)
    return icon


def _draw_symbol(p: QPainter, name: str, color: QColor) -> None:
    p.setPen(_stroke(color, 1.85))

    def line(*points: tuple[float, float]) -> None:
        p.drawPolyline(QPolygonF([QPointF(*pt) for pt in points]))

    if name == "play":
        p.translate(1, 0)
        _triangle(p, color, 2.8)
    elif name == "pause":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        for x in (5, 14):
            p.drawRoundedRect(x, 3, 5, 18, 1.6, 1.6)
    elif name in {"next", "back"}:
        if name == "back":
            p.translate(24, 0)
            p.scale(-1, 1)
        p.drawLine(20, 5, 20, 19)
        p.translate(0, 1.5)
        p.scale(0.86, 0.86)
        _triangle(p, color)
    elif name in {"sound", "mute"}:
        p.setBrush(color)
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in (
            (2, 9), (6, 9), (11, 5), (11, 19), (6, 15), (2, 15),
        )]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if name == "sound":
            p.drawArc(QRectF(6, 6, 11, 12), -42 * 16, 84 * 16)
            p.drawArc(QRectF(3, 2, 18.5, 20), -43 * 16, 86 * 16)
        else:
            line((16, 9), (22, 15))
            line((16, 15), (22, 9))
    elif name == "plus":
        line((12, 4), (12, 20))
        line((4, 12), (20, 12))
    elif name == "trash":
        line((3, 6), (21, 6))
        line((9, 5), (9, 3), (15, 3), (15, 5))
        line((5, 6), (6.2, 21), (17.8, 21), (19, 6))
        for x in (10, 14):
            p.drawLine(x, 10, x, 17)
    elif name == "folder":
        path = QPainterPath(QPointF(2, 6))
        path.quadTo(2, 4, 4, 4)
        path.lineTo(9, 4)
        path.lineTo(11.5, 6.5)
        path.lineTo(20, 6.5)
        path.quadTo(22, 6.5, 22, 8.5)
        path.lineTo(22, 18)
        path.quadTo(22, 20, 20, 20)
        path.lineTo(4, 20)
        path.quadTo(2, 20, 2, 18)
        path.closeSubpath()
        p.drawPath(path)
        line((3, 10), (21, 10))
    elif name == "export":
        line((12, 15), (12, 2))
        line((7.5, 6.5), (12, 2), (16.5, 6.5))
        line((7, 10), (4, 10), (4, 21), (20, 21), (20, 10), (17, 10))
    elif name == "edit":
        p.drawRoundedRect(2, 4, 20, 16, 3, 3)
        p.drawLine(15, 5, 15, 19)
        p.translate(4, 7)
        p.scale(0.4, 0.4)
        _triangle(p, color, 2.6)
    elif name in {"list", "details"}:
        for y in (5, 12, 19):
            line((3, y), (5, y))
            line((9, y), (21, y))
    elif name == "appearance":
        p.drawEllipse(3, 3, 18, 18)
        p.setBrush(color)
        p.drawPie(3, 3, 18, 18, 90 * 16, 180 * 16)
    elif name == "windows":
        p.drawRoundedRect(1, 3, 22, 14, 2, 2)
        p.drawLine(12, 17, 12, 21)
        p.drawLine(8, 21, 16, 21)
    elif name in {"android", "iphone", "vivo"}:
        p.drawRoundedRect(QRectF(5.5, 1.5, 13, 21), 3, 3)
        if name == "iphone":
            p.drawLine(10, 4, 14, 4)
        else:
            p.drawPoint(12, 4)
        if name == "vivo":
            p.drawEllipse(9, 9, 6, 6)
        p.drawLine(10, 20, 14, 20)
    elif name == "check":
        p.setPen(_stroke(color, 3.1))
        line((5, 12), (10, 17), (19, 7))
    else:
        raise ValueError(name)


@lru_cache(maxsize=80)
def symbol(name: str, color: str) -> QIcon:
    icon = QIcon()
    for size in (14, 16, 17, 18, 20, 21, 22, 24, 32, 40, 48, 64):
        image = QPixmap(size, size)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size / 24, size / 24)
        _draw_symbol(painter, name, QColor(color))
        painter.end()
        icon.addPixmap(image)
    return icon
