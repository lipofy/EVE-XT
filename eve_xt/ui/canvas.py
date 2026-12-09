"""Zeichenfläche: Werkzeuge (Markieren, Löschen, Verschieben), Zoom/Pan, Drag & Drop.

Maus:
- Mausrad = Zoom zur Mausposition
- Mausrad gedrückt halten + ziehen = Zeichnung verschieben (in jedem Werkzeug)
- Doppelklick mit dem Mausrad = alles zeigen
Markieren: Klick = Kontur, Alt+Klick = Einzelelement, Shift/Strg+Klick = hinzufügen/entfernen,
           Rahmen ziehen = alles darin, Entf = Auswahl löschen
Löschen:   Klick = Kontur weg (Alt = nur Element), Rahmen = alles darin weg
"""
from __future__ import annotations

import os
from typing import List, Optional, Set

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (QGraphicsPathItem, QGraphicsScene, QGraphicsView, QLabel, QMenu,
                               QRubberBand)
from shapely.geometry import LineString, Point, box
from shapely.strtree import STRtree

from ..core.project import Project
from ..core.shapes import de, segment_info
from .theme import theme

SELECT, DELETE, PAN = "select", "delete", "pan"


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
    deleteRequested = Signal(object)      # set[int]
    assignRequested = Signal(str)         # Gruppen-ID für aktuelle Auswahl
    newGroupRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.project: Optional[Project] = None
        self.items: List[QGraphicsPathItem] = []
        self.geoms = []
        self.tree: Optional[STRtree] = None
        self.selected: Set[int] = set()
        self.hover = -1
        self.tool = SELECT
        self._rubber = QRubberBand(QRubberBand.Rectangle, self.viewport())
        self._press: Optional[QPoint] = None
        self._pan: Optional[QPoint] = None
        self._press_mods = Qt.NoModifier
        self._content = QRectF(0, 0, 100, 100)
        self._colors, self._active, self._dups = {}, set(), set()
        self._hl: Set[int] = set()
        # Maß-Etikett neben dem Mauszeiger
        self.tip = QLabel(self.viewport())
        self.tip.setVisible(False)
        self.tip.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.apply_theme()

    # ------------------------------------------------------------ Theme
    def apply_theme(self):
        c = theme.c
        self.setBackgroundBrush(QColor(c["canvas"]))
        self.tip.setStyleSheet(f"background:{c['card']}; color:{c['text']}; border:1px solid {c['border']};"
                               "border-radius:6px; padding:3px 7px; font-size:9pt;")
        self.refresh_styles()
        self.viewport().update()

    # ------------------------------------------------------------ Aufbau
    def set_project(self, project: Optional[Project]):
        self.scene().clear()
        self.items, self.geoms, self.selected, self.hover = [], [], set(), -1
        self.tree = None
        self._hl = set()
        self.project = project
        self.tip.hide()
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
            self.geoms.append(LineString(pts) if len(set(pts)) > 1 else Point(pts[0]))
        if self.geoms:
            self.tree = STRtree(self.geoms)
        pad = diag * 0.06
        self._content = QRectF(ext[0] - pad, ext[1] - pad,
                               ext[2] - ext[0] + 2 * pad, ext[3] - ext[1] + 2 * pad)
        big = diag * 50
        self.scene().setSceneRect(self._content.adjusted(-big, -big, big, big))
        self.refresh_styles()
        self.fit()

    def fit(self):
        if not self.project:
            return
        self.setTransform(QTransform.fromScale(1, -1))
        self.fitInView(self._content, Qt.KeepAspectRatio)

    def set_tool(self, tool: str):
        self.tool = tool
        self.setCursor({SELECT: Qt.ArrowCursor, DELETE: Qt.CrossCursor, PAN: Qt.OpenHandCursor}[tool])
        self._clear_hl()

    # ------------------------------------------------------------ Darstellung
    def refresh_styles(self):
        p = self.project
        if not p:
            return
        self._colors = {g.id: theme.group_color(g.color) for g in p.groups}
        self._active = set(p.active)
        self._dups = p.dups.duplicates if p.remove_duplicates else set()
        self._hl = set()
        for i in range(len(self.items)):
            self._style(i)

    def _style(self, i: int):
        p = self.project
        if not p or i < 0 or i >= len(self.items):
            return
        item = self.items[i]
        if i in p.deleted:
            item.setVisible(False)
            return
        item.setVisible(True)
        c = theme.c
        if i in self._hl:
            col = c["delete"] if self.tool == DELETE else None
            pen = _pen(QColor(col) if col else self._colors.get(p.group_of(i), QColor(c["text"])), 3.0)
            z = 4
        elif i in self.selected:
            pen, z = _pen(QColor(c["sel"]), 3.2), 3
        elif i in self._active:
            col = self._colors.get(p.group_of(i), QColor(c["text"]))
            pen, z = _pen(col, 1.6), 1
        elif i in self._dups and p.is_enabled(i):
            pen, z = _pen(QColor(c["delete"]), 1.0, Qt.DashLine), 0
        else:
            pen, z = _pen(QColor(c["off"]), 1.0, Qt.DashLine), -1
        item.setPen(pen)
        item.setZValue(z)

    def _set_hl(self, ids: Set[int]):
        old = self._hl
        self._hl = set(ids)
        for i in old | self._hl:
            self._style(i)

    def _clear_hl(self):
        if self._hl:
            self._set_hl(set())

    # ------------------------------------------------------------ Treffer
    def _pick(self, vp: QPoint) -> int:
        if not self.tree or not self.project:
            return -1
        sp = self.mapToScene(vp)
        tol = 7.0 / max(abs(self.transform().m11()), 1e-12)
        pt = Point(sp.x(), sp.y())
        best, bestd = -1, None
        for k in self.tree.query(box(sp.x() - tol, sp.y() - tol, sp.x() + tol, sp.y() + tol)):
            k = int(k)
            if k not in self._active:
                continue
            d = self.geoms[k].distance(pt)
            if d <= tol and (bestd is None or d < bestd):
                best, bestd = k, d
        return best

    def expand(self, i: int, single: bool) -> Set[int]:
        if i < 0:
            return set()
        if single or self.project is None:
            return {i}
        ci = self.project.seg_contour.get(i)
        if ci is None:
            return {i}
        return set(self.project.contours[ci].segment_ids)

    def _in_rect(self, r: QRect, single: bool) -> Set[int]:
        if not self.tree or not self.project:
            return set()
        a = self.mapToScene(r.topLeft())
        b = self.mapToScene(r.bottomRight())
        rect = box(min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y()))
        inside = {int(k) for k in self.tree.query(rect, predicate="contains") if int(k) in self._active}
        if single:
            return inside
        full = set()
        for c in self.project.contours:
            ids = set(c.segment_ids)
            if ids and ids <= inside:
                full |= ids
        return full | {i for i in inside if i not in self.project.seg_contour}

    # ------------------------------------------------------------ Auswahl
    def select_all(self):
        if self.project:
            self.select_ids(self.project.active)

    def clear_selection(self):
        if self.selected:
            self.select_ids(set())

    def select_ids(self, ids):
        old = self.selected
        self.selected = set(ids)
        for i in old ^ self.selected:
            self._style(i)
        self.selectionChanged.emit()

    # ------------------------------------------------------------ Maus
    def mousePressEvent(self, e):
        pan_btn = e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and self.tool == PAN)
        if pan_btn and self.project:
            self._pan = e.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            self.tip.hide()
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
                self.tip.hide()
            return
        if self.tool == PAN:
            return
        h = self._pick(pos)
        if h != self.hover:
            self.hover = h
            self._set_hl(self.expand(h, bool(e.modifiers() & Qt.AltModifier)))
            self.hoverChanged.emit(h)
        self._show_tip(h, pos)

    def _show_tip(self, h: int, pos: QPoint):
        if h < 0 or not self.project:
            self.tip.hide()
            return
        p = self.project
        txt = segment_info(p.drawing.segments[h], p.scale_factor)
        ci = p.seg_contour.get(h)
        if ci is not None and len(p.contours[ci].segment_ids) > 1:
            txt += f"<br><b>Kontur gesamt {de(p.length_of(p.contours[ci].segment_ids), 3)} mm</b>"
        if self.tool == DELETE:
            txt = "<b>Klick = löschen</b><br>" + txt
        self.tip.setText(txt)
        self.tip.adjustSize()
        x = min(pos.x() + 16, self.viewport().width() - self.tip.width() - 4)
        y = min(pos.y() + 18, self.viewport().height() - self.tip.height() - 4)
        self.tip.move(max(x, 4), max(y, 4))
        self.tip.show()
        self.tip.raise_()

    def mouseReleaseEvent(self, e):
        if self._pan is not None and e.button() in (Qt.MiddleButton, Qt.LeftButton):
            self._pan = None
            self.set_tool(self.tool)
            return
        if e.button() == Qt.LeftButton and self._press is not None:
            mods = self._press_mods
            add = bool(mods & (Qt.ShiftModifier | Qt.ControlModifier))
            single = bool(mods & Qt.AltModifier)
            if self._rubber.isVisible():
                self._rubber.hide()
                ids = self._in_rect(self._rubber.geometry(), single)
                if self.tool == DELETE:
                    if ids:
                        self.deleteRequested.emit(ids)
                else:
                    self.select_ids((self.selected | ids) if add else ids)
            else:
                i = self._pick(self._press)
                if self.tool == DELETE:
                    if i >= 0:
                        self.hover = -1
                        self._hl = set()
                        self.tip.hide()
                        self.deleteRequested.emit(self.expand(i, single))
                elif i < 0:
                    if not add:
                        self.clear_selection()
                else:
                    ids = self.expand(i, single)
                    if add:
                        self.select_ids(self.selected - ids if ids <= self.selected else self.selected | ids)
                    else:
                        self.select_ids(ids)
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
        self.tip.hide()

    def contextMenuEvent(self, e):
        if not self.project or self.tool != SELECT:
            return
        i = self._pick(e.pos())
        if i >= 0 and i not in self.selected:
            self.select_ids(self.expand(i, False))
        if not self.selected:
            return
        m = QMenu(self)
        m.addAction("Löschen (Entf)", lambda: self.deleteRequested.emit(set(self.selected)))
        sub = m.addMenu("Anders schneiden → Bereich")
        for g in self.project.groups:
            sub.addAction(g.name, lambda gid=g.id: self.assignRequested.emit(gid))
        sub.addSeparator()
        sub.addAction("Neuer Bereich …", self.newGroupRequested.emit)
        m.exec(e.globalPos())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.clear_selection()
        elif e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.selected:
            self.deleteRequested.emit(set(self.selected))
        elif e.key() == Qt.Key_F:
            self.fit()
        elif e.key() == Qt.Key_A and e.modifiers() & Qt.ControlModifier:
            self.select_all()
        else:
            super().keyPressEvent(e)

    def leaveEvent(self, e):
        self.tip.hide()
        if self.hover != -1:
            self.hover = -1
            self._clear_hl()
            self.hoverChanged.emit(-1)
        super().leaveEvent(e)

    # ------------------------------------------------------------ Drag & Drop
    def _drop_path(self, e) -> Optional[str]:
        md = e.mimeData()
        if md.hasUrls():
            for u in md.urls():
                p = u.toLocalFile()
                if p and os.path.isfile(p):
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
        c = theme.c
        painter.setPen(QPen(QColor(c["border"]), 2, Qt.DashLine))
        painter.drawRoundedRect(vr.adjusted(40, 40, -40, -40), 18, 18)
        f = QFont()
        f.setPointSize(15)
        painter.setFont(f)
        painter.setPen(QColor(c["muted"]))
        painter.drawText(vr, Qt.AlignCenter,
                         "Zeichnung hierher ziehen\n\nDXF · CAD · PDF · AI · SVG · EPS · PS\n\noder Strg+O")
        painter.restore()
