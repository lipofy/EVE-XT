"""Zeichenfläche: Werkzeuge (Markieren, Löschen, Verschieben), Zoom/Pan, Drag & Drop.

Maus:
- Mausrad = Zoom zur Mausposition
- Mausrad gedrückt halten + ziehen = Zeichnung verschieben (in jedem Werkzeug)
- Doppelklick mit dem Mausrad = alles zeigen
Markieren: Klick = Kontur, Alt+Klick = Einzelelement, Shift/Strg+Klick = hinzufügen/entfernen,
           Rahmen ziehen = alles darin, Entf = Auswahl löschen
Löschen:   Radiergummi (quadratischer Zeiger): Klick = sofort weg, Wischen = alles Überfahrene weg,
           Alt = nur Einzelelement
"""
from __future__ import annotations

import math
import os
from typing import List, Optional, Set

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (QGraphicsPathItem, QGraphicsSimpleTextItem, QGraphicsScene, QGraphicsView, QLabel, QMenu,
                               QRubberBand, QWidget)
from shapely.geometry import LineString, Point, box
from shapely.strtree import STRtree

from ..core.project import Project
from ..core.shapes import de, segment_info
from .theme import theme

SELECT, DELETE, PAN = "select", "delete", "pan"


def _eraser_cursor():
    """Quadratischer Mauszeiger für den Radiergummi (Löschen)."""
    from PySide6.QtGui import QCursor, QPixmap
    n = 2 * DrawingView.ERASER + 1
    pm = QPixmap(n + 2, n + 2)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    qp.setPen(QPen(QColor(255, 255, 255), 3))
    qp.drawRect(1, 1, n - 1, n - 1)
    qp.setPen(QPen(QColor(theme.c["delete"]), 1.5))
    qp.drawRect(1, 1, n - 1, n - 1)
    qp.end()
    return QCursor(pm, (n + 2) // 2, (n + 2) // 2)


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
    labelsDeleteRequested = Signal(object)  # set[int] – Beschriftungen (Text aus der Datei)
    assignRequested = Signal(str)         # Gruppen-ID für aktuelle Auswahl ("" = automatisch)
    newGroupRequested = Signal()
    forceRequested = Signal(object)       # ausgeblendete Elemente doch schneiden
    viewChanged = Signal()                # Zoom/Verschieben -> Lineale neu zeichnen
    mouseMoved = Signal(object)           # QPointF Szene oder None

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
        self.sel_labels: Set[int] = set()
        self._hl_labels: Set[int] = set()
        self._erasing_labels: Set[int] = set()
        self.labels = []
        self.hover = -1
        self.tool = SELECT
        self._rubber = QRubberBand(QRubberBand.Rectangle, self.viewport())
        self._press: Optional[QPoint] = None
        self._pan: Optional[QPoint] = None
        self._press_mods = Qt.NoModifier
        self._erasing: Optional[Set[int]] = None
        self._erase_single = False
        self._content = QRectF(0, 0, 100, 100)
        self._colors, self._active, self._dups = {}, set(), set()
        self._ignored, self._pickable, self._nocut = set(), set(), set()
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
        ext = project._raw_extents(range(len(segs))) or (0, 0, 100, 100)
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
        # Beschriftung, die als Text (nicht als Kurven) in der Datei steht: wird nie geschnitten,
        # lässt sich aber einzeln markieren und löschen
        self.labels = []
        self.sel_labels: Set[int] = set()
        self._hl_labels: Set[int] = set()
        for text, x, y, h, ang in project.drawing.labels:
            it = QGraphicsSimpleTextItem(text)
            f = QFont(self.font())
            f.setPixelSize(100)
            it.setFont(f)
            cap = QFontMetricsF(f).capHeight() or 70.0
            sc = h / cap
            br = it.boundingRect()
            asc = QFontMetricsF(f).ascent()
            t = QTransform()
            t.translate(x, y)
            t.rotate(ang)
            t.scale(sc, -sc)
            t.translate(0, -asc)
            it.setTransform(t)
            it.setZValue(-2)
            it.setAcceptedMouseButtons(Qt.NoButton)
            self.scene().addItem(it)
            self.labels.append(it)
            ext = (min(ext[0], x), min(ext[1], y), max(ext[2], x + br.width() * sc), max(ext[3], y + h))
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
        self.viewChanged.emit()

    def set_tool(self, tool: str):
        self.tool = tool
        if tool == DELETE:
            self.setCursor(_eraser_cursor())
        else:
            self.setCursor({SELECT: Qt.ArrowCursor, PAN: Qt.OpenHandCursor}[tool])
        self._clear_hl()

    # ------------------------------------------------------------ Darstellung
    def refresh_styles(self):
        p = self.project
        if not p:
            return
        self._colors = {g.id: theme.group_color(g.color) for g in p.groups}
        self._nocut = {g.id for g in p.groups if not g.cut}
        self._active = set(p.active)
        self._ignored = set(p.ignored)
        self._pickable = self._active | self._ignored
        self._dups = p.dups.duplicates if p.remove_duplicates else set()
        self._hl = set()
        self.style_labels()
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
        hl = i in self._hl
        if hl and self.tool == DELETE:
            pen, z = _pen(QColor(c["delete"]), 3.0), 4
        elif i in self.selected:
            # markiert = sofort orange, auch solange die Maus noch darüber steht
            pen, z = _pen(QColor(c["sel"]), 4.0 if hl else 3.2), 4 if hl else 3
        elif hl:
            col = self._colors.get(p.group_of(i), QColor(c["text"])) if i in self._active else QColor(c["muted"])
            pen, z = _pen(col, 3.0), 4
        elif i in self._active:
            gid = p.group_of(i)
            col = self._colors.get(gid, QColor(c["text"]))
            pen, z = _pen(col, 1.6, Qt.DashLine if gid in self._nocut else Qt.SolidLine), 1
        elif i in self._dups and p.is_enabled(i):
            pen, z = _pen(QColor(c["delete"]), 1.0, Qt.DashLine), 0
        elif i in self._ignored and (i in p.text_segs or p.drawing.segments[i].linetype == "CONTINUOUS"):
            # Beschriftung / gefüllte Fläche: durchgezogen in Grau, damit sie lesbar bleibt
            pen, z = _pen(QColor(c["muted"]), 1.0), -1
        else:
            pen, z = _pen(QColor(c["off"]), 1.0, Qt.DashLine), -1
        item.setPen(pen)
        item.setZValue(z)

    def style_labels(self):
        p = self.project
        c = theme.c
        for k, it in enumerate(getattr(self, "labels", [])):
            it.setVisible(not (p and k in p.deleted_labels))
            if k in self._hl_labels and self.tool == DELETE:
                col, z = c["delete"], 4
            elif k in self.sel_labels:
                col, z = c["sel"], 3
            elif k in self._hl_labels:
                col, z = c["text"], 2
            else:
                col, z = c["muted"], -2
            it.setBrush(QColor(col))
            it.setZValue(z)

    def _label_hits(self, rect: QRectF, contained: bool = False) -> Set[int]:
        p = self.project
        out = set()
        for k, it in enumerate(getattr(self, "labels", [])):
            if p and k in p.deleted_labels:
                continue
            r = it.sceneBoundingRect()
            if (rect.contains(r) if contained else rect.intersects(r)):
                out.add(k)
        return out

    def _pick_label(self, vp: QPoint) -> int:
        sp = self.mapToScene(vp)
        tol = 4.0 / max(abs(self.transform().m11()), 1e-12)
        hits = self._label_hits(QRectF(sp.x() - tol, sp.y() - tol, 2 * tol, 2 * tol))
        return min(hits) if hits else -1

    def _set_hl_labels(self, ks: Set[int]):
        if ks != self._hl_labels:
            self._hl_labels = set(ks)
            self.style_labels()

    def select_labels(self, ks):
        self.sel_labels = set(ks)
        self.style_labels()
        self.selectionChanged.emit()

    def _label_tip(self, k: int, pos: QPoint):
        text = self.project.drawing.labels[k][0]
        head = "<b>Klick = löschen</b><br>" if self.tool == DELETE else ""
        self.tip.setText(f"{head}Beschriftung „{text}“<br><i>Text aus der Datei – wird nicht geschnitten</i>"
                         + ("" if self.tool == DELETE else "<br>Klick markiert · Entf löscht"))
        self.tip.adjustSize()
        x = min(pos.x() + 16, self.viewport().width() - self.tip.width() - 4)
        y = min(pos.y() + 18, self.viewport().height() - self.tip.height() - 4)
        self.tip.move(max(x, 4), max(y, 4))
        self.tip.show()
        self.tip.raise_()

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
            if k not in self._pickable:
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
        p = self.project
        if i in self._ignored:
            ci = p.ign_seg_contour.get(i)
            return set(p.ign_contours[ci].segment_ids) if ci is not None else {i}
        ci = p.seg_contour.get(i)
        if ci is None:
            return {i}
        return set(p.contours[ci].segment_ids)

    def _in_rect(self, r: QRect, single: bool) -> Set[int]:
        if not self.tree or not self.project:
            return set()
        a = self.mapToScene(r.topLeft())
        b = self.mapToScene(r.bottomRight())
        rect = box(min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y()))
        inside = {int(k) for k in self.tree.query(rect, predicate="contains") if int(k) in self._pickable}
        if single:
            return inside
        p = self.project
        full = set()
        for c in list(p.contours) + list(p.ign_contours):
            ids = set(c.segment_ids)
            if ids and ids <= inside:
                full |= ids
        return full | {i for i in inside if i not in p.seg_contour and i not in p.ign_seg_contour}

    # ------------------------------------------------------------ Auswahl
    def select_all(self):
        if self.project:
            self.select_ids(self.project.active)

    def clear_selection(self):
        if getattr(self, "sel_labels", None):
            self.sel_labels = set()
            self.style_labels()
        if self.selected:
            self.select_ids(set())
        else:
            self.selectionChanged.emit()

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
        if e.button() == Qt.LeftButton and self.project and self.tool == DELETE:
            # Radiergummi: sofort löschen, beim Ziehen alles Überfahrene
            self._erasing = set()
            self._erasing_labels = set()
            self._erase_single = bool(e.modifiers() & Qt.AltModifier)
            self._erase_at(e.position().toPoint())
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
        if self._erasing is not None:
            self._erase_at(pos)
            return
        if self._press is not None:
            if (pos - self._press).manhattanLength() > 4:
                self._rubber.setGeometry(QRect(self._press, pos).normalized())
                self._rubber.show()
                self.tip.hide()
            return
        if self.project:
            self.mouseMoved.emit(self.mapToScene(pos))
        if self.tool == PAN:
            return
        if self.tool == DELETE:
            ids = self._erase_hits(pos, bool(e.modifiers() & Qt.AltModifier))
            if ids != self._hl:
                self._set_hl(ids)
            self._set_hl_labels(self._erase_label_hits(pos) if not ids else set())
            self.tip.hide()
            return
        h = self._pick(pos)
        if h != self.hover:
            self.hover = h
            self._set_hl(self.expand(h, bool(e.modifiers() & Qt.AltModifier)))
            self.hoverChanged.emit(h)
        k = self._pick_label(pos) if h < 0 else -1
        self._set_hl_labels({k} if k >= 0 else set())
        if k >= 0:
            self._label_tip(k, pos)
            return
        self._show_tip(h, pos)

    def _show_tip(self, h: int, pos: QPoint):
        if h < 0 or not self.project:
            self.tip.hide()
            return
        p = self.project
        txt = segment_info(p.drawing.segments[h], p.scale_factor)
        if h in self._ignored:
            txt = (f"<i>{p.ignore_reason(h)} – wird nicht geschnitten</i><br>" + txt +
                   "<br>Rechtsklick → „Doch schneiden“")
        else:
            ci = p.seg_contour.get(h)
            if ci is not None and len(p.contours[ci].segment_ids) > 1:
                txt += f"<br><b>Kontur gesamt {de(p.length_of(p.contours[ci].segment_ids), 3)} mm</b>"
            g = p.group(p.group_of(h))
            if g:
                txt += f"<br><span style='color:{theme.c['muted']}'>{g.name}</span>"
        if self.tool == DELETE:
            txt = "<b>Klick = löschen</b><br>" + txt
        self.tip.setText(txt)
        self.tip.adjustSize()
        x = min(pos.x() + 16, self.viewport().width() - self.tip.width() - 4)
        y = min(pos.y() + 18, self.viewport().height() - self.tip.height() - 4)
        self.tip.move(max(x, 4), max(y, 4))
        self.tip.show()
        self.tip.raise_()

    ERASER = 8   # halbe Kantenlänge des Radiergummi-Quadrats in Pixel

    def _erase_hits(self, vp: QPoint, single: bool) -> Set[int]:
        """Alle Elemente, die das Radiergummi-Quadrat berührt (ganze Konturen, Alt = einzeln)."""
        if not self.tree or not self.project:
            return set()
        a = self.mapToScene(vp - QPoint(self.ERASER, self.ERASER))
        b = self.mapToScene(vp + QPoint(self.ERASER, self.ERASER))
        sq = box(min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y()))
        out: Set[int] = set()
        for k in self.tree.query(sq, predicate="intersects"):
            k = int(k)
            if k in self._pickable and k not in self.project.deleted:
                out |= self.expand(k, single)
        return out

    def _erase_label_hits(self, vp: QPoint) -> Set[int]:
        a = self.mapToScene(vp - QPoint(self.ERASER, self.ERASER))
        b = self.mapToScene(vp + QPoint(self.ERASER, self.ERASER))
        return self._label_hits(QRectF(QPointF(min(a.x(), b.x()), min(a.y(), b.y())),
                                       QPointF(max(a.x(), b.x()), max(a.y(), b.y()))))

    def _erase_at(self, vp: QPoint):
        ids = self._erase_hits(vp, self._erase_single) - self._erasing
        if not ids:
            ks = self._erase_label_hits(vp) - self._erasing_labels
            for k in ks:
                self.labels[k].setVisible(False)
            self._erasing_labels |= ks
            return
        self._erasing |= ids
        for i in ids:                       # sofort ausblenden, gelöscht wird beim Loslassen
            if 0 <= i < len(self.items):
                self.items[i].setVisible(False)
        self._hl -= ids

    def mouseReleaseEvent(self, e):
        if self._erasing is not None and e.button() == Qt.LeftButton:
            ids, self._erasing = self._erasing, None
            ks, self._erasing_labels = self._erasing_labels, set()
            self._hl_labels = set()
            if ids:
                self.deleteRequested.emit(ids)
            if ks:
                self.labelsDeleteRequested.emit(ks)
            return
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
                g = self._rubber.geometry()
                a, b = self.mapToScene(g.topLeft()), self.mapToScene(g.bottomRight())
                ks = self._label_hits(QRectF(QPointF(min(a.x(), b.x()), min(a.y(), b.y())),
                                             QPointF(max(a.x(), b.x()), max(a.y(), b.y()))), contained=True)
                if self.tool == DELETE:
                    if ids:
                        self.deleteRequested.emit(ids)
                    if ks:
                        self.labelsDeleteRequested.emit(ks)
                else:
                    self.sel_labels = (self.sel_labels | ks) if add else ks
                    self.style_labels()
                    self.select_ids((self.selected | ids) if add else ids)
            else:
                i = self._pick(self._press)
                k = self._pick_label(self._press) if i < 0 else -1
                if k >= 0:
                    self.tip.hide()
                    if self.tool == DELETE:
                        self._hl_labels = set()
                        self.labelsDeleteRequested.emit({k})
                    elif add:
                        self.select_labels(self.sel_labels ^ {k})
                    else:
                        self.selected, old = set(), self.selected
                        for j in old:
                            self._style(j)
                        self.select_labels({k})
                elif self.tool == DELETE:
                    if i >= 0:
                        self.hover = -1
                        self._hl = set()
                        self.tip.hide()
                        self.deleteRequested.emit(self.expand(i, single))
                elif i < 0:
                    if not add:
                        self.clear_selection()
                else:
                    if not add and self.sel_labels:
                        self.sel_labels = set()
                        self.style_labels()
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
        self.viewChanged.emit()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        self.viewChanged.emit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.viewChanged.emit()

    def contextMenuEvent(self, e):
        if not self.project or self.tool != SELECT:
            return
        i = self._pick(e.pos())
        if i >= 0 and i not in self.selected:
            self.select_ids(self.expand(i, False))
        if not self.selected:
            return
        from ..core.project import G_INNER, G_MATERIAL, G_OUTER, G_SKIP
        m = QMenu(self)
        m.addAction("Löschen (Entf)", lambda: self.deleteRequested.emit(set(self.selected)))
        ign = self.selected & self._ignored
        if ign:
            m.addAction("Doch schneiden", lambda: self.forceRequested.emit(set(ign)))
        if self.selected & self._active:
            m.addSeparator()
            for label, gid in (("Ist Materialkontur (nicht schneiden)", G_MATERIAL),
                               ("Ist Außenkontur", G_OUTER), ("Ist Innenkontur", G_INNER),
                               ("Nicht schneiden", G_SKIP)):
                m.addAction(label, lambda gid=gid: self.assignRequested.emit(gid))
            m.addAction("Automatisch erkennen lassen", lambda: self.assignRequested.emit(""))
            m.addSeparator()
            sub = m.addMenu("Anders schneiden → Bereich")
            for g in self.project.groups:
                if g.id not in (G_SKIP, G_MATERIAL):
                    sub.addAction(g.name, lambda gid=g.id: self.assignRequested.emit(gid))
            sub.addSeparator()
            sub.addAction("Neuer Bereich …", self.newGroupRequested.emit)
        m.exec(e.globalPos())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.clear_selection()
        elif e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and (self.selected or self.sel_labels):
            if self.sel_labels:
                self.labelsDeleteRequested.emit(set(self.sel_labels))
            if self.selected:
                self.deleteRequested.emit(set(self.selected))
        elif e.key() == Qt.Key_F:
            self.fit()
        elif e.key() == Qt.Key_A and e.modifiers() & Qt.ControlModifier:
            self.select_all()
        else:
            super().keyPressEvent(e)

    def leaveEvent(self, e):
        self.tip.hide()
        self.mouseMoved.emit(None)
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


# =====================================================================  Lineale
class Ruler(QWidget):
    """Lineal oben bzw. links. Nullpunkt = äußerste obere linke Ecke der sichtbaren (nicht
    gelöschten) Elemente, Werte in
    echten mm (nach Maßstab), nach rechts bzw. nach unten zunehmend."""

    SIZE = 22
    STEPS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000]

    def __init__(self, view: DrawingView, horizontal: bool):
        super().__init__()
        self.view = view
        self.h = horizontal
        self.mouse = None
        if horizontal:
            self.setFixedHeight(self.SIZE)
        else:
            self.setFixedWidth(self.SIZE)
        view.viewChanged.connect(self.update)
        view.mouseMoved.connect(self._mouse)

    def _mouse(self, p):
        self.mouse = p
        self.update()

    def paintEvent(self, e):
        qp = QPainter(self)
        c = theme.c
        qp.fillRect(self.rect(), QColor(c["alt"]))
        qp.setPen(QColor(c["border"]))
        if self.h:
            qp.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        else:
            qp.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        p = self.view.project
        ext = p.view_extents() if p else None
        if not ext:
            return
        f = p.scale_factor
        vp_off = self.view.viewport().mapTo(self.view, QPoint(0, 0))
        s = abs(self.view.transform().m11())            # Pixel je Zeichnungseinheit
        if s <= 0:
            return
        px_per_mm = s / f
        step = next((st for st in self.STEPS if st * px_per_mm >= 60), self.STEPS[-1])
        minor = step / 5
        x0, y0 = ext[0], ext[3]                         # oben links
        origin = self.view.mapFromScene(QPointF(x0, y0))
        o = (origin.x() if self.h else origin.y()) + (vp_off.x() if self.h else vp_off.y())
        length = self.width() if self.h else self.height()
        first = math.floor((0 - o) / px_per_mm / minor) * minor
        last = (length - o) / px_per_mm
        font = QFont(self.font())
        font.setPointSizeF(7.5)
        qp.setFont(font)
        n = 0
        v = first
        dec = 0 if step >= 1 else (1 if step >= 0.1 else 2)
        while v <= last + minor and n < 2000:
            pos = o + v * px_per_mm
            major = abs(v / step - round(v / step)) < 1e-6
            tick = 9 if major else 4
            qp.setPen(QColor(c["muted"] if major else c["border"]))
            if self.h:
                qp.drawLine(QPointF(pos, self.SIZE - tick), QPointF(pos, self.SIZE - 1))
                if major:
                    qp.setPen(QColor(c["muted"]))
                    qp.drawText(QPointF(pos + 2, 9), de(abs(v) if abs(v) < 1e-9 else v, dec))
            else:
                qp.drawLine(QPointF(self.SIZE - tick, pos), QPointF(self.SIZE - 1, pos))
                if major:
                    qp.save()
                    qp.setPen(QColor(c["muted"]))
                    qp.translate(9, pos - 2)
                    qp.rotate(-90)
                    qp.drawText(QPointF(0, 0), de(abs(v) if abs(v) < 1e-9 else v, dec))
                    qp.restore()
            v += minor
            n += 1
        # Nullpunkt und Mausposition
        qp.setPen(QPen(QColor(c["accent"]), 1))
        if 0 <= o <= length:
            if self.h:
                qp.drawLine(QPointF(o, 0), QPointF(o, self.SIZE))
            else:
                qp.drawLine(QPointF(0, o), QPointF(self.SIZE, o))
        if self.mouse is not None:
            mp = self.view.mapFromScene(self.mouse)
            m = (mp.x() + vp_off.x()) if self.h else (mp.y() + vp_off.y())
            qp.setPen(QPen(QColor(c["sel"]), 1))
            if self.h:
                qp.drawLine(QPointF(m, 0), QPointF(m, self.SIZE))
            else:
                qp.drawLine(QPointF(0, m), QPointF(self.SIZE, m))


class CanvasArea(QWidget):
    """Zeichenfläche mit Linealen oben/links und Koordinatenanzeige in der Ecke."""

    def __init__(self, view: DrawingView):
        super().__init__()
        from PySide6.QtWidgets import QGridLayout
        self.view = view
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(0)
        self.corner = QLabel()
        self.corner.setFixedSize(Ruler.SIZE, Ruler.SIZE)
        self.corner.setToolTip("Nullpunkt = obere linke Ecke der Zeichnung")
        self.top = Ruler(view, True)
        self.left = Ruler(view, False)
        g.addWidget(self.corner, 0, 0)
        g.addWidget(self.top, 0, 1)
        g.addWidget(self.left, 1, 0)
        g.addWidget(view, 1, 1)
        view.mouseMoved.connect(self._coords)
        self.apply_theme()

    def apply_theme(self):
        c = theme.c
        self.corner.setStyleSheet(f"background:{c['alt']}; border-right:1px solid {c['border']};"
                                  f"border-bottom:1px solid {c['border']};")
        self.top.update()
        self.left.update()

    def _coords(self, sp):
        p = self.view.project
        ext = p.view_extents() if p else None
        if sp is None or not ext:
            self.view.coords = None
            return
        f = p.scale_factor
        self.view.coords = ((sp.x() - ext[0]) * f, (ext[3] - sp.y()) * f)
