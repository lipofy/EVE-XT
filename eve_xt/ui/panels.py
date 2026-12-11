"""Seitenleiste: zwei Bereiche – „Messen“ und „Kalkulation“."""
from __future__ import annotations

import os
import re
from typing import List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSizePolicy,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QToolButton,
                               QVBoxLayout, QWidget)

from ..core.calc import CalcResult
from ..core.nesting import NestResult
from ..core.params import CutParam, Settings
from ..core.project import G_INNER, G_OUTER, G_SKIP, CutGroup, Project
from ..core.scale import STANDARD_SCALES, scale_label
from ..core.shapes import contour_label, identical_groups, segment_info
from .theme import theme
from .widgets import apply_tips, dspin, fmt, fmt_time, ispin


# =====================================================================  Bausteine
def scroll(inner: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QScrollArea.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    sa.setWidget(inner)
    return sa


class Card(QFrame):
    def __init__(self, title: str = ""):
        super().__init__()
        self.setObjectName("card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 10, 14, 12)
        self.lay.setSpacing(6)
        if title:
            t = QLabel(title)
            t.setObjectName("cardTitle")
            self.lay.addWidget(t)

    def add(self, w):
        if isinstance(w, QWidget):
            self.lay.addWidget(w)
        else:
            self.lay.addLayout(w)
        return w


class Section(QWidget):
    """Aufklappbarer Bereich für selten benötigte Einstellungen."""

    def __init__(self, title: str, expanded: bool = False):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.btn = QToolButton()
        self.btn.setObjectName("section")
        self.btn.setText(title.replace("&", "&&"))
        self.btn.setCheckable(True)
        self.btn.setChecked(expanded)
        self.btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        self.btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(4, 0, 4, 8)
        self.body.setVisible(expanded)
        lay.addWidget(self.btn)
        lay.addWidget(self.body)
        self.btn.toggled.connect(self._toggle)

    def _toggle(self, on):
        self.body.setVisible(on)
        self.btn.setArrowType(Qt.DownArrow if on else Qt.RightArrow)

    def add(self, w):
        if isinstance(w, QWidget):
            self.body_lay.addWidget(w)
        else:
            self.body_lay.addLayout(w)
        return w


def muted(text: str = "") -> QLabel:
    l = QLabel(text)
    l.setObjectName("muted")
    l.setWordWrap(True)
    return l


def big(text: str = "") -> QLabel:
    l = QLabel(text)
    l.setObjectName("big")
    l.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return l


def ro_item(text: str, right: bool = False) -> QTableWidgetItem:
    it = QTableWidgetItem(text)
    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
    if right:
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    return it


def compact_table(cols: List[str]) -> QTableWidget:
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.setWordWrap(False)
    t.horizontalHeader().setHighlightSections(False)
    return t


# =====================================================================  Messen
class MeasurePanel(QWidget):
    selectContours = Signal(object)    # Liste Konturindizes
    deleteSelection = Signal()
    selectAll = Signal()
    scaleChanged = Signal()
    calibrateRequested = Signal()
    optionsChanged = Signal()

    HINT = "Elemente anklicken – mit Shift mehrere. Die Längen werden addiert."

    def __init__(self):
        super().__init__()
        self.project: Optional[Project] = None
        self._busy = False
        self._groups = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        c = Card("Schnittlänge gesamt")
        self.total = c.add(big("–"))
        self.total_sub = c.add(muted("Zeichnung laden, um zu messen."))
        self.small_btn = c.add(QPushButton())
        self.small_btn.setToolTip("Sehr kleine Konturen (unter 3 mm) markieren – oft Beschriftung als "
                                  "Kurven. Danach mit Entf löschen.")
        self.small_btn.setVisible(False)
        self.small_btn.clicked.connect(lambda: self.selectContours.emit(self._small))
        self._small = []
        lay.addWidget(c)

        c = Card("Markiert")
        self.sel = c.add(big("–"))
        self.sel_sub = c.add(muted(self.HINT))
        self.sel_sub.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row = QHBoxLayout()
        self.all_btn = QPushButton("Alles markieren")
        self.all_btn.clicked.connect(self.selectAll)
        self.del_btn = QPushButton("Markierte löschen")
        self.del_btn.clicked.connect(self.deleteSelection)
        row.addWidget(self.all_btn)
        row.addWidget(self.del_btn)
        c.add(row)
        lay.addWidget(c)

        c = Card("Gleiche Elemente")
        self.same = compact_table(["Anz.", "Element", "je mm", "gesamt mm"])
        hh = self.same.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.same.setMinimumHeight(170)
        self.same.itemSelectionChanged.connect(self._same_clicked)
        c.add(self.same)
        c.add(muted("Zeile anklicken = diese Elemente in der Zeichnung markieren."))
        lay.addWidget(c, 1)

        c = Card("Maßstab")
        row = QHBoxLayout()
        self.scale_combo = QComboBox()
        for label, f in STANDARD_SCALES:
            self.scale_combo.addItem(label, f)
        self.scale_combo.addItem("anderer …", None)
        self.factor = dspin(1.0, 1e-6, 1e6, 6, 0.1)
        self.factor.setToolTip("Faktor = echte Länge ÷ Länge in der Datei")
        self.factor.setVisible(False)
        row.addWidget(self.scale_combo, 1)
        row.addWidget(self.factor, 1)
        c.add(row)
        self.scale_state = c.add(QLabel())
        self.scale_state.setWordWrap(True)
        row = QHBoxLayout()
        self.confirm_btn = QPushButton("Stimmt so")
        self.confirm_btn.setObjectName("primary")
        self.calib_btn = QPushButton("Kalibrieren …")
        self.calib_btn.setToolTip("Ein Element mit bekanntem Maß markieren und das echte Maß eingeben")
        row.addWidget(self.confirm_btn)
        row.addWidget(self.calib_btn)
        c.add(row)
        self.hint_btn = c.add(QPushButton())
        lay.addWidget(c)

        self.sec_draw = Section("Zeichnung, Layer & Hinweise")
        self.file_lbl = self.sec_draw.add(muted())
        self.ign = self.sec_draw.add(QCheckBox("Strich-/Mittellinien und ausgeblendete Layer ignorieren"))
        self.ign.setChecked(True)
        self.dups = self.sec_draw.add(QCheckBox("Doppelte Linien automatisch entfernen"))
        self.dups.setChecked(True)
        self.txt = self.sec_draw.add(QCheckBox("Beschriftung automatisch erkennen (nicht schneiden)"))
        self.txt.setToolTip("Kleine Zeichen, die wie Schrift in einer Zeile stehen (z.B. „12mm“ als "
                            "Kurven), werden nicht geschnitten. Rechtsklick → „Doch schneiden“.")
        self.txt.setChecked(True)
        self.sec_draw.add(muted("Layer (Haken = zählt mit):"))
        self.layers = self.sec_draw.add(QListWidget())
        self.layers.setMaximumHeight(120)
        self.warn = self.sec_draw.add(muted())
        lay.addWidget(self.sec_draw)
        apply_tips(self)

        self.scale_combo.currentIndexChanged.connect(self._combo)
        self.factor.valueChanged.connect(self._factor)
        self.confirm_btn.clicked.connect(self._confirm)
        self.calib_btn.clicked.connect(self.calibrateRequested)
        self.hint_btn.clicked.connect(self._apply_hint)
        self.ign.toggled.connect(self._opts)
        self.dups.toggled.connect(self._opts)
        self.txt.toggled.connect(self._opts)
        self.layers.itemChanged.connect(self._layer)
        self.set_project(None)

    # ---------------------------------------------------------------- Projekt
    def set_project(self, p: Optional[Project]):
        self.project = p
        self._busy = True
        self.layers.clear()
        for w in (self.scale_combo, self.confirm_btn, self.calib_btn, self.all_btn, self.sec_draw):
            w.setEnabled(p is not None)
        self.hint_btn.setVisible(False)
        if p:
            d = p.drawing
            self.file_lbl.setText(f"{os.path.basename(d.path)} · {d.fmt} · Einheit {d.unit_name} · "
                                  f"{len(d.segments)} Elemente")
            for name in d.layers:
                it = QListWidgetItem(name)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if p.layer_enabled.get(name, True) else Qt.Unchecked)
                self.layers.addItem(it)
            self.ign.setChecked(p.ignore_construction)
            self.dups.setChecked(p.remove_duplicates)
            self.txt.setChecked(p.detect_text)
            hints = [h for h in d.scale_hints if abs(h.factor - p.scale_factor) > 1e-9]
            if hints:
                h = hints[0]
                self.hint_btn.setText(f"Vorschlag: {scale_label(h.factor)} übernehmen")
                self.hint_btn.setToolTip(h.reason)
                self.hint_btn.setProperty("factor", h.factor)
                self.hint_btn.setVisible(True)
        self._busy = False
        if p:
            self._show_factor(p.scale_factor)
        self.refresh()
        self.show_selection(set())

    def _show_factor(self, f: float):
        self._busy = True
        self.factor.setValue(f)
        idx = self.scale_combo.count() - 1
        for i in range(self.scale_combo.count() - 1):
            if abs(self.scale_combo.itemData(i) - f) / f < 1e-9:
                idx = i
        self.scale_combo.setCurrentIndex(idx)
        self.factor.setVisible(idx == self.scale_combo.count() - 1)
        self._busy = False

    def _combo(self, i):
        f = self.scale_combo.itemData(i)
        self.factor.setVisible(f is None)
        if self._busy or f is None or not self.project:
            return
        self.set_scale(f)

    def _factor(self, v):
        if not self._busy and self.project:
            self.set_scale(v)

    def set_scale(self, f: float):
        self.project.scale_factor = f
        self.project.scale_confirmed = True
        self._show_factor(f)
        self.scaleChanged.emit()

    def _confirm(self):
        if self.project:
            self.project.scale_confirmed = True
            self.scaleChanged.emit()

    def _apply_hint(self):
        f = self.hint_btn.property("factor")
        if f and self.project:
            self.hint_btn.setVisible(False)
            self.set_scale(float(f))

    def _opts(self):
        if self._busy or not self.project:
            return
        self.project.ignore_construction = self.ign.isChecked()
        self.project.remove_duplicates = self.dups.isChecked()
        self.project.detect_text = self.txt.isChecked()
        self.optionsChanged.emit()

    def _layer(self, it):
        if self._busy or not self.project:
            return
        self.project.layer_enabled[it.text()] = it.checkState() == Qt.Checked
        self.optionsChanged.emit()

    # ---------------------------------------------------------------- Anzeige
    def refresh(self):
        p = self.project
        c = theme.c
        if not p:
            self.total.setText("–")
            self.total_sub.setText("Zeichnung laden, um zu messen.")
            self.scale_state.setText("")
            self.confirm_btn.setVisible(False)
            self.same.setRowCount(0)
            self.warn.setText("")
            return
        stats = [s for s in p.stats() if s.group.cut]
        total = sum(s.length for s in stats)
        pierces = sum(s.pierces for s in stats)
        ext = p.extents()
        dims = f"{fmt(ext[2] - ext[0], 3)} × {fmt(ext[3] - ext[1], 3)} mm" if ext else "–"
        self.total.setText(f"{fmt(total, 3)} mm")
        self._small = p.small_contours()
        self.small_btn.setText(f"{len(self._small)} Kleinteile/Text (< 3 mm) markieren")
        self.small_btn.setVisible(len(self._small) >= 4)
        n_closed = sum(1 for k in p.contours if k.closed)
        self.total_sub.setText(f"{n_closed} geschlossene Konturen · {pierces} Einstiche\nAußenmaß {dims}")
        if p.scale_confirmed:
            self.scale_state.setText(f"<span style='color:{c['ok']}'>✓ Maßstab {scale_label(p.scale_factor)}"
                                     f" bestätigt</span>")
        else:
            self.scale_state.setText(f"<span style='color:{c['err']}'><b>Bitte prüfen:</b> Ist das Teil "
                                     f"wirklich {dims} groß?</span>")
        self.confirm_btn.setVisible(not p.scale_confirmed)
        self._busy = True
        self.same.clearSelection()
        groups = identical_groups(p.drawing.segments, p.contours, p.scale_factor)
        self._groups = groups
        self.same.setRowCount(len(groups))
        for r, g in enumerate(groups):
            self.same.setItem(r, 0, ro_item(f"{g.count}×", True))
            it = ro_item(g.label)
            it.setToolTip(g.label)
            self.same.setItem(r, 1, it)
            self.same.setItem(r, 2, ro_item(fmt(g.length_each, 3), True))
            self.same.setItem(r, 3, ro_item(fmt(g.length_total, 3), True))
        self._busy = False
        w = p.warnings()
        self.warn.setText("<br>".join("⚠ " + x for x in w) if w else "✓ Keine Auffälligkeiten")

    def _same_clicked(self):
        if self._busy:
            return
        rows = {i.row() for i in self.same.selectedIndexes()}
        ids = []
        for r in sorted(rows):
            if r < len(self._groups):
                ids += self._groups[r].contour_ids
        if ids:
            self.selectContours.emit(ids)

    def show_selection(self, ids, n_labels: int = 0):
        p = self.project
        if p and not ids and n_labels:
            self.sel.setText(f"{n_labels} Beschriftung" + ("en" if n_labels > 1 else ""))
            self.sel_sub.setText("Text aus der Datei – wird nicht geschnitten. Entf oder „Markierte löschen“ "
                                 "entfernt sie aus der Ansicht.")
            self.del_btn.setEnabled(True)
            return
        if not p or not ids:
            self.sel.setText("–")
            self.sel_sub.setText(self.HINT)
            self.del_btn.setEnabled(False)
            return
        self.del_btn.setEnabled(True)
        L = p.length_of(ids)
        ign = set(ids) & set(p.ignored)
        if ign and ign == set(ids):
            self.sel.setText(f"{fmt(L, 3)} mm")
            why = sorted({p.ignore_reason(i) for i in ids})
            self.sel_sub.setText(f"{len(ids)} Elemente: {', '.join(why)} – werden nicht geschnitten. "
                                 "Rechtsklick → „Doch schneiden“ oder Entf = löschen.")
            return
        contours = {p.seg_contour[i] for i in ids if i in p.seg_contour}
        self.sel.setText(f"{fmt(L, 3)} mm")
        if len(ids) == 1:
            sub = segment_info(p.drawing.segments[next(iter(ids))], p.scale_factor)
        elif len(contours) == 1:
            cc = p.contours[next(iter(contours))]
            sub = f"{contour_label(p.drawing.segments, cc, p.scale_factor)}\n{len(ids)} Elemente"
        else:
            labels = {contour_label(p.drawing.segments, p.contours[ci], p.scale_factor) for ci in contours}
            if len(labels) == 1 and contours:
                sub = f"{len(contours)}× {labels.pop()}"
            else:
                sub = f"{len(contours)} Konturen · {len(ids)} Elemente"
            loose = len([i for i in ids if i not in p.seg_contour])
            if loose:
                sub += f" · {loose} lose Elemente"
        self.sel_sub.setText(sub)


# =====================================================================  Nesting-Vorschau
class NestPreview(QWidget):
    """Kleine Plattenvorschau; Klick öffnet die große Ansicht. Mit zoom=True: Mausrad zoomt, Ziehen verschiebt."""
    clicked = Signal()

    def __init__(self, zoom: bool = False, limit: int = 5000):
        super().__init__()
        self.res: Optional[NestResult] = None
        self.plate = (300.0, 200.0)
        self.margin = 5.0
        self.zoomable, self.limit = zoom, limit
        self.z, self.off, self._drag = 1.0, QPointF(0, 0), None
        self.setMinimumHeight(130)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        if not zoom:
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip("Klicken für große Ansicht und Export")

    def set_result(self, res, plate, margin):
        self.res, self.plate, self.margin = res, plate, margin
        self.update()

    def mousePressEvent(self, e):
        if self.zoomable:
            self._drag = e.position()
        elif e.button() == Qt.LeftButton:
            self.clicked.emit()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.off += e.position() - self._drag
            self._drag = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        if self.zoomable:
            self.z, self.off = 1.0, QPointF(0, 0)
            self.update()

    def wheelEvent(self, e):
        if not self.zoomable:
            return super().wheelEvent(e)
        f = 1.25 if e.angleDelta().y() > 0 else 0.8
        nz = min(200.0, max(1.0, self.z * f))
        f = nz / self.z
        c = QPointF(self.width() / 2, self.height() / 2)
        self.off = (self.off + c - e.position()) * f + e.position() - c   # Punkt unter der Maus bleibt
        self.z = nz
        self.update()

    def paintEvent(self, e):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        W, H = self.plate
        if W <= 0 or H <= 0:
            return
        c = theme.c
        r = self.rect().adjusted(4, 4, -4, -4)
        s = min(r.width() / W, r.height() / H) * self.z
        qp.translate(r.x() + (r.width() - W * s) / 2 + self.off.x(),
                     r.y() + (r.height() - H * s) / 2 + H * s + self.off.y())
        qp.scale(s, -s)
        qp.setPen(QPen(QColor(c["border"]), 0))
        qp.setBrush(QColor(c["alt"]))
        qp.drawRect(QRectF(0, 0, W, H))
        if not self.res or not self.res.count or self.res.shape is None:
            return
        acc = QColor(c["accent"])
        qp.setPen(QPen(acc, 0))
        acc.setAlpha(70)
        qp.setBrush(acc)
        drawn = 0
        for shape, positions in [(self.res.shape, self.res.positions)] + list(self.res.extra):
            path = QPainterPath()
            for g in getattr(shape, "geoms", [shape]):
                if g.geom_type == "Polygon":
                    for ring in [g.exterior] + list(g.interiors):
                        path.addPolygon(QPolygonF([QPointF(x, y) for x, y in ring.coords]))
                        path.closeSubpath()
            for x, y in positions[:max(0, self.limit - drawn)]:
                qp.save()
                qp.translate(self.margin + x, self.margin + y)
                qp.drawPath(path)
                qp.restore()
            drawn += len(positions)


class NestDialog(QDialog):
    """Große Ansicht der Plattenbelegung mit Export (DXF, CAD, PDF, EPS, PS)."""

    def __init__(self, parent, res, plate, margin, last_dir=""):
        super().__init__(parent)
        self.res, self.plate, self.margin, self.last_dir = res, plate, margin, last_dir
        self.setWindowTitle(f"Plattenbelegung {fmt(plate[0], 3)} × {fmt(plate[1], 3)} mm")
        self.resize(1100, 780)
        lay = QVBoxLayout(self)
        info = QLabel(res.describe() + "\nMausrad: zoomen · Ziehen: verschieben · Doppelklick: alles zeigen")
        info.setWordWrap(True)
        lay.addWidget(info)
        view = NestPreview(zoom=True, limit=10 ** 9)
        view.set_result(res, plate, margin)
        lay.addWidget(view, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        exp = QPushButton("Exportieren …")
        exp.clicked.connect(self.export)
        close = QPushButton("Schließen")
        close.clicked.connect(self.accept)
        row.addWidget(exp)
        row.addWidget(close)
        lay.addLayout(row)

    def export(self):
        from ..core.nest_export import EXPORT_FILTER, export
        start = os.path.join(self.last_dir, f"Belegung_{self.plate[0]:g}x{self.plate[1]:g}.dxf")
        fn, flt = QFileDialog.getSaveFileName(self, "Plattenbelegung exportieren", start, EXPORT_FILTER)
        if not fn:
            return
        if not os.path.splitext(fn)[1]:
            fn += "." + re.search(r"\*\.(\w+)", flt).group(1)
        try:
            n = export(fn, self.res, self.plate, self.margin)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Export", f"Export fehlgeschlagen:\n{e}")
            return
        QMessageBox.information(self, "Export", f"{n} Teile exportiert:\n{fn}")


# =====================================================================  Kalkulation
class CalcPanel(QWidget):
    changed = Signal()          # neu rechnen
    nestChanged = Signal()      # Nesting neu
    groupsChanged = Signal()

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.params: List[CutParam] = []
        self.project: Optional[Project] = None
        self.nest_count = 0
        self.material_size = None
        self._busy = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)
        self._adv = settings.ui_mode == "erweitert"
        self._has = False
        self._hint_ok = False
        self.adv: List[QWidget] = []          # nur in „Erweitert“ sichtbar

        # Einfach / Erweitert
        mrow = QHBoxLayout()
        mrow.setSpacing(4)
        self.mode_group = QButtonGroup(self)
        for i, (text, tip) in enumerate((
                ("Einfach", "Nur das Nötigste für eine schnelle Kalkulation: Material, Platte, Preis."),
                ("Erweitert", "Alle Einstellungen: Zeiten, Stundensätze, Schnittbereiche, Abstände, "
                              "PDF-Kopfdaten und Rechenweg."))):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setObjectName("segment")
            b.setToolTip(tip)
            self.mode_group.addButton(b, i)
            mrow.addWidget(b)
        self.mode_group.button(1 if self._adv else 0).setChecked(True)
        self.mode_group.idClicked.connect(lambda i: self.set_advanced(i == 1))
        lay.addLayout(mrow)

        # Material
        c = Card("Material")
        g = QGridLayout()
        self.material = QComboBox()
        self.thickness = QComboBox()
        self.variant = QComboBox()
        g.addWidget(self.material, 0, 0, 1, 2)
        g.addWidget(self.thickness, 1, 0)
        g.addWidget(self.variant, 1, 1)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 2)
        c.add(g)
        self.param_info = c.add(muted())
        lay.addWidget(c)

        # Ohne Zeichnung
        self.manual = Card("Ohne Zeichnung rechnen")
        f = QFormLayout()
        self.man_len = dspin(0, 0, 1e9, 3, 1, "mm")
        self.man_pierces = dspin(0, 0, 1e6, 0, 1)
        f.addRow("Schnittlänge je Stück", self.man_len)
        f.addRow("Einstiche je Stück", self.man_pierces)
        self.manual.add(f)
        lay.addWidget(self.manual)

        # Platte
        c = Card("Platte")
        self.plate = c.add(QComboBox())
        row = QHBoxLayout()
        row.addWidget(QLabel("Stück pro Platte"))
        self.ppp = ispin(54, 0, 10**7)
        self.ppp.setMinimumWidth(90)
        self.auto = QCheckBox("automatisch")
        row.addStretch(1)
        row.addWidget(self.ppp)
        row.addWidget(self.auto)
        c.add(row)
        self.nest_info = c.add(muted())
        self.nest_hint = c.add(QLabel())
        self.nest_hint.setWordWrap(True)
        self.nest_hint.setVisible(False)
        self.nest_hint.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.nest_hint.linkActivated.connect(self._take_hint)
        self.preview = c.add(NestPreview())
        self.preview.clicked.connect(self._open_nest)
        lay.addWidget(c)

        # Preis
        c = Card("Preis & Zeiten")
        f = QFormLayout()
        self.ek = dspin(10.0, 0, 1e7, 2, 1, "€")
        self.factor = dspin(settings.factor, 0, 100, 3, 0.05)
        self.factor.setToolTip("VK Material = EK × Faktor (1,30 = 30 % Aufschlag)")
        self.takt = dspin(settings.takt_per_plate, 0, 1e6, 3, 10, "s")
        self.takt.setToolTip("Zeit je Platte: Rohplatte einlegen und nach dem Schneiden "
                             "samt aller geschnittenen Teile herausnehmen.")
        self.post_piece = dspin(settings.post_per_piece, 0, 1e6, 3, 1, "s")
        self.post_par = QCheckBox("parallel zum Schneiden")
        self.post_par.setChecked(settings.post_parallel)
        self.post_par.setToolTip("Die Teile einer Platte werden nachbearbeitet, während die nächste "
                                 "Platte geschnitten wird.\nBerechnet wird nur die Zeit, die länger "
                                 "dauert als das Lasern.")
        self.qty = ispin(0, 0, 10**9, "Stück")
        self.qty.setSpecialValueText("keine Angabe")
        self.qty.setToolTip("Optional: Wie viele Stück bestellt der Kunde? Dann stehen unten zusätzlich "
                            "der Auftragspreis gesamt und die Anzahl benötigter Platten.")
        f.addRow("Einkauf je Platte", self.ek)
        f.addRow("Faktor Material", self.factor)
        f.addRow("Bestellmenge (optional)", self.qty)
        c.add(f)
        tw = QWidget()
        f = QFormLayout(tw)
        f.setContentsMargins(0, 0, 0, 0)
        f.addRow("Taktzeit je Platte", self.takt)
        f.addRow("Nachbearb. je Stück", self.post_piece)
        f.addRow("", self.post_par)
        self.adv.append(c.add(tw))
        self.time_info = c.add(muted())
        self.adv.append(self.time_info)
        lay.addWidget(c)

        # Erweitert
        s = Section("Laser & Stundensätze")
        f = QFormLayout()
        self.speed = dspin(0, 0, 1e6, 0, 10, "mm/min")
        self.speed_note = muted()
        self.pierce = dspin(settings.pierce_time, 0, 600, 3, 0.1, "s")
        self.pierce_note = muted()
        self.gas_rate = dspin(settings.gas_rate_default, 0, 10000, 2, 1, "€/h")
        self.r_cut = dspin(settings.rate_cut, 0, 10000, 2, 5, "€/h")
        self.r_takt = dspin(settings.rate_takt, 0, 10000, 2, 5, "€/h")
        self.r_post = dspin(settings.rate_post, 0, 10000, 2, 5, "€/h")
        self.fixed = dspin(0, 0, 1e7, 2, 5, "€")
        self.full = QCheckBox("Angebrochene Platte voll berechnen")
        self.rounding = QComboBox()
        self.rounding.addItem("wie Excel (aufrunden je Schritt)", "excel")
        self.rounding.addItem("exakt (erst am Ende runden)", "exakt")
        self.rounding.setCurrentIndex(0 if settings.rounding == "excel" else 1)
        f.addRow("Vorschub", self.speed)
        f.addRow("", self.speed_note)
        f.addRow("Einstechzeit je Einstich", self.pierce)
        f.addRow("", self.pierce_note)
        f.addRow("Gaskosten", self.gas_rate)
        f.addRow("Stundensatz Laser", self.r_cut)
        f.addRow("Stundensatz Ein-/Auslegen", self.r_takt)
        f.addRow("Stundensatz Nachbearbeitung", self.r_post)
        f.addRow("Fixkosten je Auftrag", self.fixed)
        f.addRow("", self.full)
        f.addRow("Rundung", self.rounding)
        s.add(f)
        self.adv.append(s)
        lay.addWidget(s)

        s = Section("Schnittbereiche (unterschiedlich schneiden)")
        s.add(muted("Außen- und Innenkonturen werden automatisch erkannt. Weitere Bereiche: in der "
                    "Zeichnung markieren → Rechtsklick → „Anders schneiden“."))
        self.gtable = compact_table(["", "Bereich", "Länge mm", "Einst."])
        hh = self.gtable.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.gtable.setSelectionMode(QTableWidget.SingleSelection)
        self.gtable.setEditTriggers(QTableWidget.DoubleClicked)
        self.gtable.setMaximumHeight(150)
        s.add(self.gtable)
        f = QFormLayout()
        self.g_param = QComboBox()
        self.g_param.setMinimumContentsLength(20)
        self.g_param.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.g_speed = dspin(0, 0, 1e6, 0, 10, "mm/min")
        self.g_speed.setSpecialValueText("wie Parameter")
        self.g_cut = QCheckBox("wird geschnitten")
        self.g_del = QPushButton("Bereich löschen")
        f.addRow("Parameter", self.g_param)
        f.addRow("Vorschub", self.g_speed)
        r = QHBoxLayout()
        r.addWidget(self.g_cut)
        r.addStretch(1)
        r.addWidget(self.g_del)
        f.addRow("", r)
        s.add(f)
        self.sec_groups = s
        self.adv.append(s)
        lay.addWidget(s)

        s = Section("Platte: Rand & Abstände")
        f = QFormLayout()
        self.margin = dspin(settings.margin, 0, 1000, 3, 0.5, "mm")
        self.gap = dspin(settings.gap, 0, 1000, 3, 0.5, "mm")
        self.rot = QCheckBox("90° drehen erlaubt")
        self.rot.setChecked(settings.allow_rotation)
        self.stag = QCheckBox("versetzte Reihen erlaubt")
        self.stag.setChecked(settings.allow_stagger)
        self.parts = ispin(1, 1, 100000)
        self.parts.setToolTip("Wird erkannt: jede freistehende Kontur ist ein eigenes Teil. Gleiche Teile "
                              "werden einzeln angeordnet, verschiedene eng zu einem Satz gepackt.")
        self.parts.setReadOnly(True)
        f.addRow("Rand zur Plattenkante", self.margin)
        f.addRow("Abstand zwischen Teilen", self.gap)
        f.addRow("", self.rot)
        f.addRow("", self.stag)
        f.addRow("Teile in der Zeichnung", self.parts)
        s.add(f)
        self.sec_plate = s
        self.adv.append(s)
        lay.addWidget(s)

        s = Section("Kopfdaten für das PDF")
        f = QFormLayout()
        self.h_customer, self.h_drawing, self.h_custfile, self.h_supplier, self.h_notes = (
            QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit())
        for lab, w in (("Kunde", self.h_customer), ("Zeichnungsnummer", self.h_drawing),
                       ("Dateiname Kunde", self.h_custfile), ("Lieferant", self.h_supplier),
                       ("Besonderes", self.h_notes)):
            f.addRow(lab, w)
        s.add(f)
        self.adv.append(s)
        lay.addWidget(s)

        s = Section("Rechenweg (wie in der Excel)")
        self.res_table = compact_table(["", ""])
        self.res_table.horizontalHeader().setVisible(False)
        self.res_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.res_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.res_table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        s.add(self.res_table)
        self.adv.append(s)
        lay.addWidget(s)
        lay.addStretch(1)
        self._apply_mode()
        apply_tips(self)

        # Signale
        self.material.currentIndexChanged.connect(self._material_changed)
        self.thickness.currentIndexChanged.connect(self._thickness_changed)
        self.variant.currentIndexChanged.connect(self._variant_changed)
        for w in (self.speed, self.gas_rate, self.pierce, self.man_len, self.man_pierces, self.ek,
                  self.factor, self.fixed, self.takt, self.post_piece, self.r_cut, self.r_takt,
                  self.r_post):
            w.valueChanged.connect(self._ch)
        self.qty.valueChanged.connect(self._ch)
        self.full.toggled.connect(self._ch)
        self.post_par.toggled.connect(self._ch)
        self.rounding.currentIndexChanged.connect(self._ch)
        self.speed.valueChanged.connect(self._notes)
        self.pierce.valueChanged.connect(self._notes)
        self.ppp.valueChanged.connect(self._ch)
        self.auto.toggled.connect(self._auto)
        for w in (self.margin, self.gap):
            w.valueChanged.connect(self._nest)
        for w in (self.rot, self.stag):
            w.toggled.connect(self._nest)
        self.parts.valueChanged.connect(self._nest)
        self.plate.currentIndexChanged.connect(self._nest)
        self.gtable.itemSelectionChanged.connect(self._g_row)
        self.gtable.itemChanged.connect(self._g_name)
        self.g_param.currentIndexChanged.connect(self._g_param)
        self.g_speed.valueChanged.connect(self._g_speed)
        self.g_cut.toggled.connect(self._g_cut)
        self.g_del.clicked.connect(self._g_delete)
        self.reload_plates()
        self.set_has_drawing(False)

    # ---------------------------------------------------------------- Einstellungen
    def apply_settings(self, old: Settings, new: Settings):
        """Neue Standardwerte aus den Einstellungen übernehmen.

        Felder, die in dieser Kalkulation von Hand geändert wurden (Wert ≠ alter Standard),
        bleiben unverändert. Die Einstechzeit aus der Schneidparameter-Liste hat Vorrang.
        """
        self.settings = new
        prm = self.current_param()
        pairs = [
            (self.takt, old.takt_per_plate, new.takt_per_plate),
            (self.post_piece, old.post_per_piece, new.post_per_piece),
            (self.r_cut, old.rate_cut, new.rate_cut),
            (self.r_takt, old.rate_takt, new.rate_takt),
            (self.r_post, old.rate_post, new.rate_post),
            (self.factor, old.factor, new.factor),
            (self.margin, old.margin, new.margin),
            (self.gap, old.gap, new.gap),
        ]
        if not (prm and prm.pierce_time):
            pairs.append((self.pierce, old.pierce_time, new.pierce_time))
        gas = prm.gas if prm else ""
        pairs.append((self.gas_rate, old.gas_rate(gas), new.gas_rate(gas)))
        self._busy = True
        for w, o, n in pairs:
            if abs(w.value() - o) < 1e-9:
                w.setValue(n)
        if self.post_par.isChecked() == old.post_parallel:
            self.post_par.setChecked(new.post_parallel)
        if self.rot.isChecked() == old.allow_rotation:
            self.rot.setChecked(new.allow_rotation)
        if self.stag.isChecked() == old.allow_stagger:
            self.stag.setChecked(new.allow_stagger)
        if self.rounding.currentData() == old.rounding:
            self.rounding.setCurrentIndex(max(self.rounding.findData(new.rounding), 0))
        self._busy = False
        self.reload_plates()
        self._notes()
        self.nestChanged.emit()

    # ---------------------------------------------------------------- Platte
    def reload_plates(self):
        self._busy = True
        cur = self.plate.currentData() or self.settings.default_plate
        self.plate.clear()
        for pf in self.settings.plate_formats:
            dims = f"{fmt(pf.width, 3)} × {fmt(pf.height, 3)} mm"
            plain = re.sub(r"[\s×xX*]+", "x", pf.name.strip()).replace(".", "")
            same = plain == f"{pf.width:g}x{pf.height:g}".replace(".", ",")
            self.plate.addItem(dims if same else f"{pf.name}  ({dims})", pf.name)
        i = self.plate.findData(cur)
        self.plate.setCurrentIndex(max(i, 0))
        self._busy = False

    def plate_name(self) -> str:
        return self.plate.currentData() or ""

    def plate_size(self):
        if self.plate_name() == "__mat__" and self.material_size:
            return self.material_size
        pf = self.settings.plate(self.plate_name())
        return (pf.width, pf.height) if pf else (0.0, 0.0)

    def set_material_plate(self, size):
        """Materialkontur in der Zeichnung -> passendes Plattenformat wählen bzw. anbieten."""
        if size == self.material_size:
            return
        self.material_size = size
        self._busy = True
        i = self.plate.findData("__mat__")
        if i >= 0:
            self.plate.removeItem(i)
        if size:
            w, h = size
            match = next((pf for pf in self.settings.plate_formats
                          if (abs(pf.width - w) <= 0.5 and abs(pf.height - h) <= 0.5)
                          or (abs(pf.width - h) <= 0.5 and abs(pf.height - w) <= 0.5)), None)
            if match:
                self.plate.setCurrentIndex(max(self.plate.findData(match.name), 0))
            else:
                self.plate.addItem(f"Materialkontur aus Zeichnung ({fmt(w, 3)} × {fmt(h, 3)} mm)", "__mat__")
                self.plate.setCurrentIndex(self.plate.count() - 1)
        self._busy = False
        self.nestChanged.emit()

    def _nest(self, *_):
        if not self._busy:
            self.nestChanged.emit()

    def _auto(self, on):
        self.ppp.setEnabled(not on)
        if on:
            self._busy = True
            self.ppp.setValue(self.nest_count)
            self._busy = False
        if not self._busy:
            self.nestChanged.emit()

    def _open_nest(self):
        res = self.preview.res
        if not res or not res.count:
            return
        w = self.window()
        d = w._last_dir() if hasattr(w, "_last_dir") else ""
        NestDialog(self.window(), res, self.preview.plate, self.preview.margin, d).exec()

    def set_nest(self, res: Optional[NestResult]):
        self._hint_ok = False
        self.nest_hint.setVisible(False)
        self.nest_count = res.pieces if res else 0
        if res is None:
            self.nest_info.setText("Kein geschlossener Umriss – Stück pro Platte bitte selbst eintragen.")
        else:
            self.nest_info.setText(res.describe())
        self.preview.setToolTip((res.describe() + "\n\n" if res else "") +
                                "Klicken für große Ansicht und Export")
        if self.auto.isChecked():
            self._busy = True
            self.ppp.setValue(self.nest_count)
            self._busy = False
        self.preview.set_result(res, self.plate_size(), self.margin.value())

    def set_parts(self, n: int):
        if self.parts.value() != n:
            self._busy = True
            self.parts.setValue(n)
            self._busy = False

    def show_gap_options(self, opts, gap: float, count: int):
        """Abstand dynamisch: Stückzahl je Abstand, anklickbar. opts = [(Abstand, Stück), …]."""
        if not opts or len(opts) < 2 and abs(opts[0][0] - gap) < 1e-9:
            self._hint_ok = False
            self.nest_hint.setVisible(False)
            return
        parts = []
        for g, n in opts:
            label = f"{fmt(g, 3)} mm → {n} Stück"
            if abs(g - gap) < 1e-9 or (n == count and g > gap and
                                       not any(abs(o[0] - gap) < 1e-9 for o in opts)):
                parts.append(f"<b>{label}</b>")
            else:
                parts.append(f"<a href='{g}'>{label}</a>")
        better = [n for g, n in opts if g < gap and n > count]
        head = "Mehr Stück mit kleinerem Abstand:" if better else "Abstand zwischen den Teilen:"
        self.nest_hint.setText(head + "<br>" + " · ".join(parts))
        self.nest_hint.setToolTip("Klick auf einen Abstand übernimmt ihn. Kleinerer Abstand = mehr Teile, "
                                  "aber schmalere Stege (Wärme, Verzug, Stabilität beachten).")
        self._hint_ok = True
        self.nest_hint.setVisible(self._adv)

    def _take_hint(self, link=None):
        try:
            self.gap.setValue(float(link))
        except (TypeError, ValueError):
            pass

    def pieces_per_plate(self) -> int:
        return self.ppp.value()

    def set_advanced(self, on: bool):
        self._adv = on
        self.settings.ui_mode = "erweitert" if on else "einfach"
        try:
            from ..core.params import save_settings
            save_settings(self.settings)
        except OSError:
            pass
        self._apply_mode()

    def _apply_mode(self):
        for w in self.adv:
            w.setVisible(self._adv)
        self.sec_groups.setVisible(self._adv and self._has)
        self.nest_info.setVisible(self._adv and self._has)
        self.nest_hint.setVisible(self._adv and self._hint_ok)

    def set_has_drawing(self, has: bool):
        self._has = has
        self.manual.setVisible(not has)
        self._apply_mode()
        self.preview.setVisible(has)
        self.auto.setVisible(has)
        if not has:
            self._busy = True
            self.auto.setChecked(False)
            self.ppp.setEnabled(True)
            self._busy = False
        elif not self.auto.isChecked():
            self._busy = True
            self.auto.setChecked(True)
            self.ppp.setEnabled(False)
            self._busy = False

    # ---------------------------------------------------------------- Parameter
    def set_params(self, params: List[CutParam]):
        self.params = sorted(params, key=lambda p: (p.material.lower(), p.thickness, p.speed or 0))
        cur = self.material.currentText()
        self._busy = True
        self.material.clear()
        self.material.addItems(sorted({p.material for p in params}, key=str.lower))
        i = self.material.findText(cur) if cur else self.material.findText("Edelstahl V2A")
        self.material.setCurrentIndex(max(i, 0))
        self._busy = False
        self._material_changed()
        self.rebuild_groups()

    def _material_changed(self, *_):
        if self._busy:
            return
        mat = self.material.currentText()
        cur = self.thickness.currentData()
        self._busy = True
        self.thickness.clear()
        for t in sorted({p.thickness for p in self.params if p.material == mat}):
            self.thickness.addItem(f"{fmt(t, 3)} mm", t)
        i = self.thickness.findData(cur) if cur is not None else -1
        if i < 0:
            i = self.thickness.findData(1.0)
        self.thickness.setCurrentIndex(max(i, 0))
        self._busy = False
        self._thickness_changed()

    def _thickness_changed(self, *_):
        if self._busy:
            return
        mat, t = self.material.currentText(), self.thickness.currentData()
        self._busy = True
        self.variant.clear()
        for p in self.params:
            if p.material == mat and p.thickness == t:
                pr = f" · {fmt(p.pressure, 0)} bar" if p.pressure not in (None, "") else ""
                self.variant.addItem(f"{p.gas or '–'}{pr}" + (f" · {p.comment}" if p.comment else ""), p.id)
        self.variant.setVisible(self.variant.count() > 1)
        self._busy = False
        self._variant_changed()

    def current_param(self) -> Optional[CutParam]:
        pid = self.variant.currentData()
        return next((p for p in self.params if p.id == pid), None)

    def select_param(self, pid: str):
        p = next((x for x in self.params if x.id == pid), None)
        if not p:
            return
        self.material.setCurrentText(p.material)
        i = self.thickness.findData(p.thickness)
        if i >= 0:
            self.thickness.setCurrentIndex(i)
        i = self.variant.findData(pid)
        if i >= 0:
            self.variant.setCurrentIndex(i)

    def _variant_changed(self, *_):
        if self._busy:
            return
        p = self.current_param()
        self._busy = True
        if p:
            self.speed.setValue(p.speed or 0)
            self.gas_rate.setValue(self.settings.gas_rate(p.gas))
            self.pierce.setValue(p.pierce_time if p.pierce_time else self.settings.pierce_time)
        self._busy = False
        self._notes()
        self.changed.emit()

    def _notes(self, *_):
        p = self.current_param()
        c = theme.c
        v = self.speed.value()
        if p is None:
            self.param_info.setText("Keine Schneidparameter vorhanden – bitte unter "
                                    "„Schneidparameter“ anlegen.")
            self.speed_note.setText("")
            self.pierce_note.setText("")
            return
        pr = f" · {fmt(p.pressure, 1)} bar" if p.pressure not in (None, "") else ""
        if not p.speed:
            note = f"<span style='color:{c['err']}'>kein Vorschub in der Liste!</span>"
        elif abs(p.speed - v) > 1e-9:
            note = f"<span style='color:{c['warn']}'>von Hand geändert (Liste: {fmt(p.speed, 0)})</span>"
        else:
            note = "aus der Parameterliste"
        self.speed_note.setText(note)
        if p.pierce_time:
            self.pierce_note.setText(f"aus der Parameterliste ({fmt(p.pierce_time, 3)} s)")
        elif abs(self.pierce.value() - self.settings.pierce_time) > 1e-9:
            self.pierce_note.setText(f"<span style='color:{c['warn']}'>von Hand geändert "
                                     f"(Einstellungen: {fmt(self.settings.pierce_time, 3)} s)</span>")
        else:
            self.pierce_note.setText("aus den Einstellungen")
        self.param_info.setText(f"Vorschub {fmt(v, 0)} mm/min · {p.gas or '–'}{pr} · "
                                f"Einstechen {fmt(self.pierce.value(), 3)} s<br>{note}")

    def _ch(self, *_):
        if not self._busy:
            self.changed.emit()

    # ---------------------------------------------------------------- Schnittbereiche
    def set_project(self, p: Optional[Project]):
        self.project = p
        self.set_has_drawing(p is not None)
        self.rebuild_groups()

    def rebuild_groups(self):
        p = self.project
        self._busy = True
        sel = self.current_group()
        self.gtable.setRowCount(0)
        if not p:
            self._busy = False
            return
        stats = {s.group.id: s for s in p.stats()}
        self.gtable.setRowCount(len(p.groups))
        for r, g in enumerate(p.groups):
            cb = QToolButton()
            cb.setToolTip("Farbe ändern")
            cb.setStyleSheet(f"background:{theme.group_color(g.color).name()}; border:1px solid {theme.c['border']};"
                             "border-radius:4px; min-width:16px;")
            cb.clicked.connect(lambda _=False, gg=g: self._pick_color(gg))
            self.gtable.setCellWidget(r, 0, cb)
            it = QTableWidgetItem(g.name)
            it.setData(Qt.UserRole, g.id)
            self.gtable.setItem(r, 1, it)
            st = stats.get(g.id)
            self.gtable.setItem(r, 2, ro_item(fmt(st.length, 3) if st else "0,000", True))
            self.gtable.setItem(r, 3, ro_item(str(st.pierces) if st else "0", True))
        row = next((i for i, g in enumerate(p.groups) if sel and g.id == sel.id), 0)
        self.gtable.selectRow(row)
        self._busy = False
        self._g_row()

    def update_group_stats(self):
        p = self.project
        if not p or self.gtable.rowCount() != len(p.groups):
            self.rebuild_groups()
            return
        stats = {s.group.id: s for s in p.stats()}
        self._busy = True
        for r, g in enumerate(p.groups):
            st = stats.get(g.id)
            self.gtable.item(r, 2).setText(fmt(st.length, 3) if st else "0,000")
            self.gtable.item(r, 3).setText(str(st.pierces) if st else "0")
        self._busy = False

    def current_group(self) -> Optional[CutGroup]:
        if not self.project:
            return None
        r = self.gtable.currentRow()
        it = self.gtable.item(r, 1) if r >= 0 else None
        return self.project.group(it.data(Qt.UserRole)) if it else None

    def _g_row(self):
        if self._busy:
            return
        g = self.current_group()
        for w in (self.g_param, self.g_speed, self.g_cut, self.g_del):
            w.setEnabled(g is not None)
        if not g:
            return
        self._busy = True
        self.g_param.clear()
        self.g_param.addItem("wie Material oben", None)
        for prm in self.params:
            self.g_param.addItem(f"{prm.material} {fmt(prm.thickness, 3)} mm · {prm.label()}", prm.id)
        i = self.g_param.findData(g.param_id) if g.param_id else 0
        self.g_param.setCurrentIndex(max(i, 0))
        self.g_speed.setValue(g.speed_override or 0)
        self.g_cut.setChecked(g.cut)
        self.g_param.setEnabled(g.cut)
        self.g_speed.setEnabled(g.cut)
        self.g_del.setEnabled(g.id not in (G_OUTER, G_INNER, G_SKIP))
        self._busy = False

    def _g_name(self, it):
        if self._busy or it.column() != 1 or not self.project:
            return
        g = self.project.group(it.data(Qt.UserRole))
        if g and it.text().strip():
            g.name = it.text().strip()
            self.groupsChanged.emit()

    def _g_param(self, *_):
        g = self.current_group()
        if not self._busy and g:
            g.param_id = self.g_param.currentData()
            self.groupsChanged.emit()

    def _g_speed(self, v):
        g = self.current_group()
        if not self._busy and g:
            g.speed_override = v or None
            self.groupsChanged.emit()

    def _g_cut(self, on):
        g = self.current_group()
        if not self._busy and g:
            g.cut = on
            self._g_row()
            self.groupsChanged.emit()

    def _g_delete(self):
        g = self.current_group()
        if not g or not self.project:
            return
        for k, v in list(self.project.assignment.items()):
            if v == g.id:
                del self.project.assignment[k]
        self.project.groups.remove(g)
        self.rebuild_groups()
        self.groupsChanged.emit()

    def _pick_color(self, g: CutGroup):
        col = QColorDialog.getColor(QColor(g.color), self, "Farbe wählen")
        if col.isValid():
            g.color = col.name()
            self.rebuild_groups()
            self.groupsChanged.emit()

    # ---------------------------------------------------------------- Ergebnis
    def show_result(self, r: CalcResult, ppp: int):
        if r.post_parallel > 0:
            post = (f"{fmt_time(r.post_time)}  (gesamt {fmt(r.post_total, 0)} s, davon "
                    f"{fmt(r.post_parallel, 3)} s während des Schneidens)")
        else:
            post = fmt_time(r.post_time)
        self.time_info.setText(f"Laser {fmt(r.laser_time / 60, 3)} min · Ein-/Auslegen "
                               f"{fmt(r.takt_time / 60, 3)} min · Nachbearbeitung berechnet "
                               f"{fmt(r.post_time / 60, 3)} min (pro Platte)")
        rows = [
            ("Stück pro Platte", f"{ppp}"),
            ("Schnittlänge pro Platte", f"{fmt(r.perimeter_plate, 3)} mm"),
            ("Schneidzeit", fmt_time(r.cut_time)),
            ("Einstechzeit", fmt_time(r.pierce_time)),
            ("Ein- und Auslegen", fmt_time(r.takt_time)),
            ("Nachbearbeitung", post),
            ("Preis Laser", f"{fmt(r.price_cut)} €"),
            ("Preis Ein-/Auslegen", f"{fmt(r.price_takt)} €"),
            ("Preis Nachbearbeitung", f"{fmt(r.price_post)} €"),
            ("VK Material", f"{fmt(r.vk_material)} €"),
            ("Gas", f"{fmt(r.gas)} €"),
            ("GESAMT pro Platte", f"{fmt(r.total_plate)} €"),
            ("Preis pro Stück", f"{fmt(r.price_piece, 4)} €"),
        ]
        if len(r.groups) > 1:
            for g in r.groups:
                rows.append((f"  davon {g.name}", f"{fmt(g.length_plate, 3)} mm · {fmt(g.cut_time, 3)} s"))
        self.res_table.setRowCount(len(rows))
        for i, (a, b) in enumerate(rows):
            self.res_table.setItem(i, 0, ro_item(a))
            it = ro_item(b, True)
            it.setToolTip(b)
            self.res_table.setItem(i, 1, it)
        self.res_table.resizeRowsToContents()
        self.res_table.setFixedHeight(sum(self.res_table.rowHeight(i) for i in range(len(rows))) + 4)

    # ---------------------------------------------------------------- Speichern
    def state(self) -> dict:
        return dict(
            header=dict(customer=self.h_customer.text(), drawing=self.h_drawing.text(),
                        custfile=self.h_custfile.text(), supplier=self.h_supplier.text(),
                        notes=self.h_notes.text()),
            param_id=self.variant.currentData(), speed=self.speed.value(),
            gas_rate=self.gas_rate.value(), pierce=self.pierce.value(),
            man_len=self.man_len.value(), man_pierces=self.man_pierces.value(),
            ek=self.ek.value(), factor=self.factor.value(), qty=self.qty.value(),
            full=self.full.isChecked(), fixed=self.fixed.value(),
            takt=self.takt.value(), post_piece=self.post_piece.value(),
            post_parallel=self.post_par.isChecked(), r_cut=self.r_cut.value(),
            r_takt=self.r_takt.value(), r_post=self.r_post.value(),
            rounding=self.rounding.currentData(),
            plate=dict(name=self.plate_name(), margin=self.margin.value(), gap=self.gap.value(),
                       rot=self.rot.isChecked(), stag=self.stag.isChecked(), parts=self.parts.value(),
                       auto=self.auto.isChecked(), ppp=self.ppp.value()))

    def apply_state(self, s: dict):
        h = s.get("header", {})
        for key, w in (("customer", self.h_customer), ("drawing", self.h_drawing),
                       ("custfile", self.h_custfile), ("supplier", self.h_supplier),
                       ("notes", self.h_notes)):
            w.setText(h.get(key, ""))
        if s.get("param_id"):
            self.select_param(s["param_id"])
        pl = s.get("plate", {})
        self._busy = True
        for key, w in (("speed", self.speed), ("gas_rate", self.gas_rate), ("pierce", self.pierce),
                       ("man_len", self.man_len), ("man_pierces", self.man_pierces), ("ek", self.ek),
                       ("factor", self.factor), ("fixed", self.fixed), ("takt", self.takt),
                       ("post_piece", self.post_piece), ("r_cut", self.r_cut),
                       ("r_takt", self.r_takt), ("r_post", self.r_post)):
            if key in s:
                w.setValue(s[key])
        self.post_par.setChecked(bool(s.get("post_parallel", self.settings.post_parallel)))
        self.qty.setValue(int(s.get("qty", 0)))
        self.full.setChecked(bool(s.get("full", False)))
        i = self.rounding.findData(s.get("rounding", "excel"))
        self.rounding.setCurrentIndex(max(i, 0))
        i = self.plate.findData(pl.get("name", ""))
        if i >= 0:
            self.plate.setCurrentIndex(i)
        self.margin.setValue(pl.get("margin", self.margin.value()))
        self.gap.setValue(pl.get("gap", self.gap.value()))
        self.rot.setChecked(pl.get("rot", True))
        self.stag.setChecked(pl.get("stag", True))
        self.parts.setValue(pl.get("parts", 1))
        auto = pl.get("auto", self.project is not None) and self.project is not None
        self.auto.setChecked(auto)
        self.ppp.setEnabled(not auto)
        if not auto:
            self.ppp.setValue(pl.get("ppp", 1))
        self._busy = False
        self._notes()
        self.nestChanged.emit()


# =====================================================================  Ergebnisleiste
class ResultBar(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("result")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        t = QLabel("Preis pro Stück")
        t.setObjectName("resMuted")
        self.piece = QLabel("–")
        self.piece.setObjectName("resBig")
        self.plate = QLabel("")
        self.plate.setObjectName("resMid")
        self.sub = QLabel("")
        self.sub.setObjectName("resMuted")
        self.sub.setWordWrap(True)
        for w in (t, self.piece, self.plate, self.sub):
            w.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(w)

    def set_result(self, r: CalcResult, ppp: int, qty: int):
        if r.problems and not r.total_plate:
            self.piece.setText("–")
            self.plate.setText("")
            self.sub.setText("⚠ " + r.problems[0])
            return
        self.piece.setText(f"{fmt(r.price_piece, 2)} €")
        self.piece.setToolTip(f"genau: {fmt(r.price_piece, 4)} €")
        self.plate.setText(f"{fmt(r.total_plate)} € pro Platte · {ppp} Stück")
        lines = []
        if r.plates:
            lines.append(f"Auftrag {qty} Stück: <b>{fmt(r.job_total)} €</b> ({r.plates} Platten)")
        if r.problems:
            lines.append("⚠ " + r.problems[0])
        self.sub.setText("<br>".join(lines))
        self.sub.setVisible(bool(lines))


# =====================================================================  Seitenleiste
class SidePanel(QWidget):
    pageChanged = Signal(int)

    def __init__(self, settings: Settings):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        seg = QHBoxLayout()
        seg.setContentsMargins(10, 10, 10, 0)
        seg.setSpacing(4)
        self.b_measure = QPushButton("Messen")
        self.b_calc = QPushButton("Kalkulation")
        self.group = QButtonGroup(self)
        for i, b in enumerate((self.b_measure, self.b_calc)):
            b.setCheckable(True)
            b.setObjectName("segment")
            b.setMinimumHeight(32)
            self.group.addButton(b, i)
            seg.addWidget(b)
        self.b_measure.setChecked(True)
        lay.addLayout(seg)
        self.measure = MeasurePanel()
        self.calc = CalcPanel(settings)
        self.stack = QStackedWidget()
        self.stack.addWidget(scroll(self.measure))
        self.stack.addWidget(scroll(self.calc))
        lay.addWidget(self.stack, 1)
        self.result = ResultBar()
        self.result_wrap = QWidget()
        wrap = QHBoxLayout(self.result_wrap)
        wrap.setContentsMargins(10, 6, 10, 10)
        wrap.addWidget(self.result)
        lay.addWidget(self.result_wrap)
        self.result_wrap.setVisible(False)
        self.group.idClicked.connect(self.set_page)

    def set_page(self, i: int):
        self.group.button(i).setChecked(True)
        self.stack.setCurrentIndex(i)
        self.result_wrap.setVisible(i == 1)
        self.pageChanged.emit(i)

    def page(self) -> int:
        return self.stack.currentIndex()
