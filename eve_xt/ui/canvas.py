"""Zeichenfläche: Anzeige, Zoom/Pan, Klick-Auswahl, Rahmenauswahl, Drag & Drop."""
from __future__ import annotations

import os
from typing import List, Optional, Set

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QPainter, QPainterPath, QPen,
                           QTransform)
from PySide6.QtWidgets import (QGraphicsPathItem, QGraphicsScene, QGraphicsView, QMenu,
                               QRubberBand)
from shapely.geometry import LineString, Point, box
from shapely.strtree import STRtree

from ..core.importers import SUPPORTED
from ..core.project import Project

SEL_COLOR = QColor("#ff6d00")
OFF_COLOR = QColor("#c9c9c9")
DUP_COLOR = QColor("#e53935")


def _pen(color: QColor, width: float, style=Qt.SolidLine) -> QPen:
    p = QPen(color, width, style)
    p.setCosmetic(True)
    p.setCapStyle(Qt.RoundCap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


class DrawingView(QGraphicsView):
    selectionChanged = Signal()
    hoverChanged = Signal(int)
    fileDropped = Signal(str)
    assignRequested = Signal(str)   # Gruppen-ID für aktuelle Auswahl

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setBackgroundBrush(QColor("#fcfcfc"))
        self.setFocusPolicy(Qt.StrongFocus)
        self.project: Optional[Project] = None
        self.items: List[QGraphicsPathItem] = []
        self.geoms = []
        self.tree: Optional[STRtree] = None
        self.selected: Set[int] = set()
        self.hover = -1
        self._rubber = QRubberBand(QRubberBand.Rectangle, self.viewport())
        self._press: Optional[QPoint] = None
        self._pan: Optional[QPoint] = None
        self._press_mods = Qt.NoModifier
        self._content = QRectF(0, 0, 100, 100)
        self._colors, self._active, self._dups = {}, set(), set()

    # ------------------------------------------------------------ Aufbau
    def set_project(self, project: Optional[Project]):
        self.scene().clear()
        self.items, self.geoms, self.selected, self.hover = [], [], set(), -1
        self.tree = None
        self.project = project
        if project is None:
            self.viewport().update()
            return
        segs = project.drawing.segments
        ext = project.drawing.extents() or (0, 0, 100, 100)
        diag = max(ext[2] - ext[0], ext[3] - ext[1], 1e-6)
        tol = max(diag / 4000.0, 0.0005)
        for s in segs:
            pts = s.flatten(tol)
            path = QPainterPath(QPointF(*pts[0]))
            for p in pts[1:]:
                path.lineTo(QPointF(*p))
            item = QGraphicsPathItem(path)
            self.scene().addItem(item)
            self.items.append(item)
            self.geoms.append(LineString(pts) if len(pts) > 1 and pts[0] != pts[-1] or len(pts) > 2
                              else Point(pts[0]))
        if self.geoms:
            self.tree = STRtree(self.geoms)
        pad = diag * 0.05
        self._content = QRectF(ext[0] - pad, ext[1] - pad,
                               ext[2] - ext[0] + 2 * pad, ext[3] - ext[1] + 2 * pad)
        big = diag * 50
        # Große Szene, damit beim Verschieben nirgends „angeschlagen“ wird
        self.scene().setSceneRect(self._content.adjusted(-big, -big, big, big))
        self.refresh_styles()
        self.fit()

    def fit(self):
        if not self.project:
            return
        self.setTransform(QTransform.fromScale(1, -1))
        self.fitInView(self._content, Qt.KeepAspectRatio)

    def refresh_styles(self):
        p = self.project
        if not p:
            return
        self._colors = {g.id: QColor(g.color) for g in p.groups}
        self._active = set(p.active)
        self._dups = p.dups.duplicates if p.remove_duplicates else set()
        for i in range(len(self.items)):
            self._style(i)

    def _style(self, i: int):
        p = self.project
        if not p or i < 0 or i >= len(self.items):
            return
        if i in self.selected:
            pen, z = _pen(SEL_COLOR, 3.2), 3
        elif i in self._active:
            c = self._colors.get(p.group_of(i), QColor("#000"))
            w = 2.6 if i == self.hover else 1.6
            pen, z = _pen(c, w), 2 if i == self.hover else 1
        elif i in self._dups and p.is_enabled(i):
            pen, z = _pen(DUP_COLOR, 1.2, Qt.DashLine), 0
        else:
            pen, z = _pen(OFF_COLOR, 1.0, Qt.DashLine), -1
        item = self.items[i]
        item.setPen(pen)
        item.setZValue(z)

    # ------------------------------------------------------------ Auswahl
    def _pick(self, vp: QPoint) -> int:
        if not self.tree or not self.project:
            return -1
        sp = self.mapToScene(vp)
        tol = 7.0 / max(abs(self.transform().m11()), 1e-12)
        pt = Point(sp.x(), sp.y())
        best, bestd = -1, None
        active = self.project.active
        aset = set(active)
        for k in self.tree.query(box(sp.x() - tol, sp.y() - tol, sp.x() + tol, sp.y() + tol)):
            k = int(k)
            if k not in aset:
                continue
            d = self.geoms[k].distance(pt)
            if d <= tol and (bestd is None or d < bestd):
                best, bestd = k, d
        return best

    def _expand(self, i: int, single: bool) -> Set[int]:
        if single or self.project is None:
            return {i}
        ci = self.project.seg_contour.get(i)
        if ci is None:
            return {i}
        return set(self.project.contours[ci].segment_ids)

    def select_all(self):
        if self.project:
            self.selected = set(self.project.active)
            self.refresh_styles()
            self.selectionChanged.emit()

    def clear_selection(self):
        if self.selected:
            self.selected.clear()
            self.refresh_styles()
            self.selectionChanged.emit()

    def select_ids(self, ids):
        self.selected = set(ids)
        self.refresh_styles()
        self.selectionChanged.emit()

    def _select_rect(self, r: QRect, add: bool, single: bool):
        if not self.tree or not self.project:
            return
        a = self.mapToScene(r.topLeft())
        b = self.mapToScene(r.bottomRight())
        rect = box(min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y()))
        aset = set(self.project.active)
        inside = {int(k) for k in self.tree.query(rect, predicate="contains") if int(k) in aset}
        if not single:
            full = set()
            for c in self.project.contours:
                ids = set(c.segment_ids)
                if ids and ids <= inside:
                    full |= ids
            # Segmente ohne Kontur (Sonderfälle) zusätzlich
            inside = full | {i for i in inside if i not in self.project.seg_contour}
        self.selected = (self.selected | inside) if add else inside
        self.refresh_styles()
        self.selectionChanged.emit()

    # ------------------------------------------------------------ Maus
    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton
                                              and e.modifiers() & Qt.ControlModifier
                                              and e.modifiers() & Qt.ShiftModifier):
            self._pan = e.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            return
        if e.button() == Qt.LeftButton and self.project:
            self._press = e.position().toPoint()
            self._press_mods = e.modifiers()
            self._rubber.setGeometry(QRect(self._press, QSize()))
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self._pan is not None:
            d = pos - self._pan
            self._pan = pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - d.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - d.y())
            return
        if self._press is not None:
            if (pos - self._press).manhattanLength() > 4:
                self._rubber.setGeometry(QRect(self._press, pos).normalized())
                self._rubber.show()
            return
        h = self._pick(pos)
        if h != self.hover:
            old, self.hover = self.hover, h
            self._style(old)
            self._style(h)
            self.hoverChanged.emit(h)

    def mouseReleaseEvent(self, e):
        if self._pan is not None and e.button() in (Qt.MiddleButton, Qt.LeftButton):
            self._pan = None
            self.unsetCursor()
            return
        if e.button() == Qt.LeftButton and self._press is not None:
            mods = self._press_mods
            add = bool(mods & Qt.ShiftModifier)
            single = bool(mods & Qt.AltModifier)
            if self._rubber.isVisible():
                self._rubber.hide()
                self._select_rect(self._rubber.geometry(), add, single)
            else:
                i = self._pick(self._press)
                if i < 0:
                    if not add:
                        self.clear_selection()
                else:
                    ids = self._expand(i, single)
                    if add:
                        if ids <= self.selected:
                            self.selected -= ids
                        else:
                            self.selected |= ids
                    else:
                        self.selected = ids
                    self.refresh_styles()
                    self.selectionChanged.emit()
            self._press = None
            return
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MiddleButton:
            self.fit()
            return
        super().mouseDoubleClickEvent(e)

    def wheelEvent(self, e):
        if not self.project:
            return
        f = 1.0015 ** e.angleDelta().y()
        self.scale(f, f)

    def contextMenuEvent(self, e):
        if not self.project:
            return
        i = self._pick(e.pos())
        if i >= 0 and i not in self.selected:
            self.select_ids(self._expand(i, False))
        if not self.selected:
            return
        m = QMenu(self)
        m.addSection(f"{len(self.selected)} Element(e) zuweisen zu …")
        for g in self.project.groups:
            act = QAction(g.name, m)
            act.triggered.connect(lambda _=False, gid=g.id: self.assignRequested.emit(gid))
            m.addAction(act)
        m.exec(e.globalPos())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.clear_selection()
        elif e.key() == Qt.Key_F:
            self.fit()
        elif e.key() == Qt.Key_A and e.modifiers() & Qt.ControlModifier:
            self.select_all()
        else:
            super().keyPressEvent(e)

    def leaveEvent(self, e):
        if self.hover != -1:
            old, self.hover = self.hover, -1
            self._style(old)
            self.hoverChanged.emit(-1)
        super().leaveEvent(e)

    # ------------------------------------------------------------ Drag & Drop
    def _drop_path(self, e) -> Optional[str]:
        md = e.mimeData()
        if md.hasUrls():
            for u in md.urls():
                p = u.toLocalFile()
                if p and os.path.splitext(p)[1].lower() in SUPPORTED + (".dwg",):
                    return p
        return None

    def dragEnterEvent(self, e):
        if self._drop_path(e):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if self._drop_path(e):
            e.acceptProposedAction()

    def dropEvent(self, e):
        p = self._drop_path(e)
        if p:
            e.acceptProposedAction()
            self.fileDropped.emit(p)

    def drawForeground(self, painter, rect):
        if self.project:
            return
        painter.save()
        painter.resetTransform()
        vr = self.viewport().rect()
        painter.setPen(QPen(QColor("#9e9e9e"), 2, Qt.DashLine))
        painter.drawRoundedRect(vr.adjusted(30, 30, -30, -30), 16, 16)
        f = QFont()
        f.setPointSize(16)
        painter.setFont(f)
        painter.setPen(QColor("#616161"))
        painter.drawText(vr, Qt.AlignCenter,
                         "Vektordatei hierher ziehen\n(DXF, PDF, AI, EPS)\n\noder Strg+O zum Öffnen")
        painter.restore()
