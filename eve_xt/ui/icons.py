"""Einfache, selbst gezeichnete Icons (passen sich der Theme-Farbe an)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

S = 64


def _pen(c: QColor, w: float = 5.0) -> QPen:
    p = QPen(c, w)
    p.setCapStyle(Qt.RoundCap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


def icon(name: str, color: str) -> QIcon:
    pm = QPixmap(S, S)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    qp.setRenderHint(QPainter.Antialiasing)
    c = QColor(color)
    qp.setPen(_pen(c))
    qp.setBrush(Qt.NoBrush)
    fn = globals().get("_" + name)
    if fn:
        fn(qp, c)
    qp.end()
    return QIcon(pm)


def _select(qp, c):
    p = QPainterPath()
    p.moveTo(16, 8)
    p.lineTo(16, 50)
    p.lineTo(27, 40)
    p.lineTo(35, 56)
    p.lineTo(42, 53)
    p.lineTo(34, 37)
    p.lineTo(49, 36)
    p.closeSubpath()
    qp.drawPath(p)


def _delete(qp, c):
    qp.drawLine(14, 18, 50, 18)
    qp.drawLine(26, 18, 28, 10)
    qp.drawLine(28, 10, 36, 10)
    qp.drawLine(36, 10, 38, 18)
    p = QPainterPath()
    p.moveTo(18, 18)
    p.lineTo(21, 54)
    p.lineTo(43, 54)
    p.lineTo(46, 18)
    qp.drawPath(p)
    qp.drawLine(28, 26, 29, 46)
    qp.drawLine(36, 26, 35, 46)


def _pan(qp, c):
    qp.drawLine(32, 8, 32, 56)
    qp.drawLine(8, 32, 56, 32)
    for a, b, d in (((32, 8), (25, 15), (39, 15)), ((32, 56), (25, 49), (39, 49)),
                    ((8, 32), (15, 25), (15, 39)), ((56, 32), (49, 25), (49, 39))):
        qp.drawLine(*a, *b)
        qp.drawLine(*a, *d)


def _fit(qp, c):
    for x, y, dx, dy in ((10, 10, 1, 1), (54, 10, -1, 1), (10, 54, 1, -1), (54, 54, -1, -1)):
        qp.drawLine(x, y, x + 12 * dx, y)
        qp.drawLine(x, y, x, y + 12 * dy)
    qp.drawRect(QRectF(22, 24, 20, 16))


def _arrow_arc(qp, c, mirror=False):
    qp.save()
    if mirror:
        qp.translate(S, 0)
        qp.scale(-1, 1)
    p = QPainterPath()
    p.moveTo(18, 26)
    p.cubicTo(28, 14, 50, 16, 52, 34)
    p.cubicTo(53, 46, 40, 54, 28, 50)
    qp.drawPath(p)
    qp.drawLine(18, 26, 18, 12)
    qp.drawLine(18, 26, 32, 28)
    qp.restore()


def _undo(qp, c):
    _arrow_arc(qp, c)


def _redo(qp, c):
    _arrow_arc(qp, c, True)


def _open(qp, c):
    p = QPainterPath()
    p.moveTo(8, 50)
    p.lineTo(8, 14)
    p.lineTo(24, 14)
    p.lineTo(29, 20)
    p.lineTo(52, 20)
    p.lineTo(52, 28)
    qp.drawPath(p)
    p = QPainterPath()
    p.moveTo(8, 50)
    p.lineTo(16, 28)
    p.lineTo(58, 28)
    p.lineTo(50, 50)
    p.closeSubpath()
    qp.drawPath(p)


def _save(qp, c):
    p = QPainterPath()
    p.moveTo(10, 10)
    p.lineTo(46, 10)
    p.lineTo(54, 18)
    p.lineTo(54, 54)
    p.lineTo(10, 54)
    p.closeSubpath()
    qp.drawPath(p)
    qp.drawRect(QRectF(20, 10, 22, 13))
    qp.drawRect(QRectF(18, 34, 28, 20))


def _load(qp, c):
    _open(qp, c)


def _pdf(qp, c):
    p = QPainterPath()
    p.moveTo(14, 6)
    p.lineTo(38, 6)
    p.lineTo(50, 18)
    p.lineTo(50, 58)
    p.lineTo(14, 58)
    p.closeSubpath()
    qp.drawPath(p)
    qp.drawLine(38, 6, 38, 18)
    qp.drawLine(38, 18, 50, 18)
    for y in (30, 39, 48):
        qp.drawLine(22, y, 42, y)


def _params(qp, c):
    for y, x in ((16, 40), (32, 22), (48, 34)):
        qp.drawLine(8, y, 56, y)
        qp.setBrush(QColor(c))
        qp.drawEllipse(QPointF(x, y), 5, 5)
        qp.setBrush(Qt.NoBrush)


def _settings(qp, c):
    cx = cy = 32
    p = QPainterPath()
    n = 8
    for i in range(n * 2):
        a = i * math.pi / n
        r = 24 if i % 2 == 0 else 18
        a1, a2 = a - math.pi / n / 2.2, a + math.pi / n / 2.2
        for aa in (a1, a2):
            pt = QPointF(cx + r * math.cos(aa), cy + r * math.sin(aa))
            if p.elementCount() == 0:
                p.moveTo(pt)
            else:
                p.lineTo(pt)
    p.closeSubpath()
    qp.drawPath(p)
    qp.drawEllipse(QPointF(cx, cy), 8, 8)


def _help(qp, c):
    qp.drawEllipse(QPointF(32, 32), 24, 24)
    p = QPainterPath()
    p.moveTo(24, 25)
    p.cubicTo(24, 15, 40, 15, 40, 25)
    p.cubicTo(40, 32, 32, 32, 32, 39)
    qp.drawPath(p)
    qp.drawPoint(32, 47)


def _theme(qp, c):
    p = QPainterPath()
    p.addEllipse(QPointF(32, 32), 22, 22)
    cut = QPainterPath()
    cut.addEllipse(QPointF(44, 22), 18, 18)
    qp.setBrush(QColor(c))
    qp.drawPath(p.subtracted(cut))


def _calibrate(qp, c):
    qp.save()
    qp.translate(32, 32)
    qp.rotate(-35)
    qp.drawRect(QRectF(-26, -9, 52, 18))
    for i, x in enumerate(range(-18, 22, 6)):
        qp.drawLine(x, -9, x, -9 + (8 if i % 2 == 0 else 4))
    qp.restore()
