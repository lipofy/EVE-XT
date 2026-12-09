"""Firmenlogo: liegt NICHT im Programm/Repository, sondern lokal als
„logo.png“ im Datenordner (Schneiden-Kalkulation-Daten). Fehlt die Datei, wird nichts gezeigt."""
from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from ..core.params import data_dir

NAMES = ("logo.png", "Logo.png", "LOGO.png")


def logo_path() -> Optional[str]:
    d = data_dir()
    for n in NAMES:
        p = os.path.join(d, n)
        if os.path.isfile(p):
            return p
    return None


def _is_light(img: QImage) -> bool:
    """Überwiegend helle (weiße) Pixel? Dann wäre das Logo auf hellem Grund unsichtbar."""
    w, h = img.width(), img.height()
    step = max(1, min(w, h) // 40)
    tot = light = 0
    for y in range(0, h, step):
        for x in range(0, w, step):
            c = img.pixelColor(x, y)
            if c.alpha() > 40:
                tot += 1
                light += c.lightness() > 200
    return tot > 0 and light / tot > 0.7


def logo_pixmap(height: int, background: str, tint: str) -> Optional[QPixmap]:
    """Logo in gewünschter Höhe. Ein helles Logo wird auf hellem Hintergrund in `tint` eingefärbt."""
    p = logo_path()
    if not p:
        return None
    img = QImage(p)
    if img.isNull():
        return None
    img = img.convertToFormat(QImage.Format_ARGB32)
    if QColor(background).lightness() > 128 and _is_light(img):
        painter = QPainter(img)
        painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
        painter.fillRect(img.rect(), QColor(tint))
        painter.end()
    return QPixmap.fromImage(img.scaledToHeight(height, Qt.SmoothTransformation))
