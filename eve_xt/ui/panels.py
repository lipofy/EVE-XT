"""Seitenpanels: Zeichnung, Gruppen, Platte/Nesting, Kalkulation."""
from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QScrollArea,
                               QSizePolicy, QTableWidget, QTableWidgetItem, QToolButton,
                               QVBoxLayout, QWidget)

from ..core.calc import CalcResult
from ..core.geometry import Segment
from ..core.nesting import NestResult
from ..core.params import CutParam, Settings
from ..core.project import GROUP_COLORS, CutGroup, Project
from ..core.scale import STANDARD_SCALES, scale_label
from .widgets import Title, badge, dspin, fmt, fmt_time, hline, ispin


def _scroll(inner: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QScrollArea.NoFrame)
    sa.setWidget(inner)
    return sa


# =====================================================================
class DrawingPanel(QWidget):
    optionsChanged = Signal()
    scaleChanged = Signal()
    calibrateRequested = Signal()

    def __init__(self):
        super().__init__()
        self.project: Optional[Project] = None
        self._busy = False
        lay = QVBoxLayout(self)
        self.file_lbl = QLabel("Keine Datei geladen")
        self.file_lbl.setWordWrap(True)
        lay.addWidget(self.file_lbl)

        lay.addWidget(Title("Maßstab"))
        row = QHBoxLayout()
        self.scale_combo = QComboBox()
        for label, f in STANDARD_SCALES:
            self.scale_combo.addItem(label, f)
        self.scale_combo.addItem("Benutzerdefiniert", None)
        row.addWidget(self.scale_combo)
        self.factor = dspin(1.0, 1e-6, 1e6, 6, 0.1)
        self.factor.setToolTip("Faktor = reale Länge / Länge in der Zeichnung")
        row.addWidget(QLabel("Faktor"))
        row.addWidget(self.factor)
        lay.addLayout(row)
        self.scale_state = QLabel()
        lay.addWidget(self.scale_state)
        row = QHBoxLayout()
        self.confirm_btn = QPushButton("Maßstab bestätigen")
        self.calib_btn = QPushButton("Kalibrieren …")
        self.calib_btn.setToolTip("Element mit bekanntem Maß anklicken, dann Sollmaß eingeben")
        row.addWidget(self.confirm_btn)
        row.addWidget(self.calib_btn)
        lay.addLayout(row)
        self.hints = QListWidget()
        self.hints.setMaximumHeight(70)
        self.hints.setToolTip("Doppelklick übernimmt den Vorschlag")
        lay.addWidget(self.hints)

        lay.addWidget(Title("Abmessungen"))
        self.dims = QLabel("–")
        self.dims.setStyleSheet("font-size:13pt; font-weight:600;")
        lay.addWidget(self.dims)
        self.totals = QLabel("")
        self.totals.setWordWrap(True)
        lay.addWidget(self.totals)

        lay.addWidget(Title("Filter"))
        self.ign_constr = QCheckBox("Strich-/Mittellinien & ausgeblendete Layer ignorieren")
        self.ign_constr.setChecked(True)
        self.rm_dups = QCheckBox("Doppelte Linien automatisch entfernen")
        self.rm_dups.setChecked(True)
        lay.addWidget(self.ign_constr)
        lay.addWidget(self.rm_dups)
        lay.addWidget(QLabel("Layer (Häkchen = wird geschnitten):"))
        self.layers = QListWidget()
        self.layers.setMinimumHeight(90)
        lay.addWidget(self.layers, 1)

        lay.addWidget(Title("Hinweise"))
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setTextFormat(Qt.RichText)
        lay.addWidget(self.warn)

        self.scale_combo.currentIndexChanged.connect(self._combo_changed)
        self.factor.valueChanged.connect(self._factor_changed)
        self.confirm_btn.clicked.connect(self._confirm)
        self.calib_btn.clicked.connect(self.calibrateRequested)
        self.hints.itemDoubleClicked.connect(self._apply_hint)
        self.ign_constr.toggled.connect(self._opts)
        self.rm_dups.toggled.connect(self._opts)
        self.layers.itemChanged.connect(self._layer_changed)
        self.setEnabled(False)

    def set_project(self, p: Optional[Project]):
        self.project = p
        self._busy = True
        self.setEnabled(p is not None)
        self.layers.clear()
        self.hints.clear()
        if p:
            d = p.drawing
            import os
            self.file_lbl.setText(f"<b>{os.path.basename(d.path)}</b><br>Format: {d.fmt} · "
                                  f"Einheit: {d.unit_name} · {len(d.segments)} Elemente")
            for name in d.layers:
                it = QListWidgetItem(name)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if p.layer_enabled.get(name, True) else Qt.Unchecked)
                self.layers.addItem(it)
            for h in d.scale_hints:
                it = QListWidgetItem(f"→ {scale_label(h.factor)} übernehmen ({h.reason})")
                it.setData(Qt.UserRole, h.factor)
                self.hints.addItem(it)
            if not d.scale_hints:
                self.hints.addItem("Keine Maßstabsangabe in der Datei gefunden.")
            self.ign_constr.setChecked(p.ignore_construction)
            self.rm_dups.setChecked(p.remove_duplicates)
            self._show_factor(p.scale_factor)
        else:
            self.file_lbl.setText("Keine Datei geladen")
        self._busy = False
        self.refresh()

    def _show_factor(self, f: float):
        self._busy = True
        self.factor.setValue(f)
        idx = self.scale_combo.count() - 1
        for i in range(self.scale_combo.count() - 1):
            if abs(self.scale_combo.itemData(i) - f) / f < 1e-9:
                idx = i
        self.scale_combo.setCurrentIndex(idx)
        self._busy = False

    def _combo_changed(self, i):
        f = self.scale_combo.itemData(i)
        if self._busy or f is None or not self.project:
            return
        self._set_scale(f)

    def _factor_changed(self, v):
        if self._busy or not self.project:
            return
        self._set_scale(v)

    def _set_scale(self, f: float, confirmed: bool = True):
        self.project.scale_factor = f
        self.project.scale_confirmed = confirmed
        self._show_factor(f)
        self.scaleChanged.emit()

    def _confirm(self):
        if self.project:
            self.project.scale_confirmed = True
            self.scaleChanged.emit()

    def _apply_hint(self, it):
        f = it.data(Qt.UserRole)
        if f and self.project:
            self._set_scale(float(f))

    def apply_calibration(self, f: float):
        self._set_scale(f)

    def _opts(self):
        if self._busy or not self.project:
            return
        self.project.ignore_construction = self.ign_constr.isChecked()
        self.project.remove_duplicates = self.rm_dups.isChecked()
        self.optionsChanged.emit()

    def _layer_changed(self, it):
        if self._busy or not self.project:
            return
        self.project.layer_enabled[it.text()] = it.checkState() == Qt.Checked
        self.optionsChanged.emit()

    def refresh(self):
        p = self.project
        if not p:
            self.dims.setText("–")
            self.totals.setText("")
            self.warn.setText("")
            self.scale_state.setText("")
            return
        ok = p.scale_confirmed
        self.scale_state.setText(
            badge(f"✓ Maßstab {scale_label(p.scale_factor)} bestätigt", True) if ok else
            badge(f"⚠ Maßstab {scale_label(p.scale_factor)} NICHT bestätigt", False))
        self.confirm_btn.setVisible(not ok)
        ext = p.extents()
        if ext:
            self.dims.setText(f"{fmt(ext[2] - ext[0], 3)} × {fmt(ext[3] - ext[1], 3)} mm")
        else:
            self.dims.setText("keine aktiven Elemente")
        stats = [st for st in p.stats() if st.group.cut]
        total = sum(st.length for st in stats)
        pierces = sum(st.pierces for st in stats)
        closed = sum(1 for c in p.contours if c.closed)
        self.totals.setText(f"Schnittlänge gesamt: <b>{fmt(total, 3)} mm</b><br>"
                            f"Konturen: {len(p.contours)} ({closed} geschlossen) · "
                            f"Einstiche: {pierces}")
        w = p.warnings()
        self.warn.setText("<br>".join(("⚠ " + x) for x in w) if w else "✓ Keine Auffälligkeiten")


# =====================================================================
class GroupsPanel(QWidget):
    assign = Signal(str)
    newGroupFromSelection = Signal()
    resetAuto = Signal()
    groupsChanged = Signal()

    def __init__(self):
        super().__init__()
        self.project: Optional[Project] = None
        self.params: List[CutParam] = []
        self._busy = False
        lay = QVBoxLayout(self)
        lay.addWidget(Title("Auswahl"))
        self.sel = QLabel("Nichts ausgewählt.\nKlick = Kontur · Alt+Klick = Einzelelement · "
                          "Shift = hinzufügen · Rahmen ziehen · Strg+A = alles")
        self.sel.setWordWrap(True)
        self.sel.setTextFormat(Qt.RichText)
        self.sel.setMinimumHeight(70)
        lay.addWidget(self.sel)
        row = QHBoxLayout()
        self.target = QComboBox()
        b = QPushButton("Zuweisen")
        b.clicked.connect(lambda: self.assign.emit(self.target.currentData()))
        row.addWidget(QLabel("Auswahl →"))
        row.addWidget(self.target, 1)
        row.addWidget(b)
        lay.addLayout(row)
        row = QHBoxLayout()
        nb = QPushButton("Neue Gruppe aus Auswahl")
        nb.clicked.connect(self.newGroupFromSelection)
        rb = QPushButton("Automatisch (Innen/Außen)")
        rb.setToolTip("Alle manuellen Zuweisungen verwerfen")
        rb.clicked.connect(self.resetAuto)
        row.addWidget(nb)
        row.addWidget(rb)
        lay.addLayout(row)

        lay.addWidget(Title("Schnittgruppen"))
        hint = QLabel("Jede Gruppe kann eigene Schneidparameter haben (z.B. Außenkontur "
                      "langsamer, anderes Material). „wie Hauptmaterial“ = Auswahl im Reiter Kalkulation.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#616161")
        lay.addWidget(hint)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["", "Name (Doppelklick = umbenennen)", "Länge [mm]", "Einstiche"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.itemChanged.connect(self._name_edited)
        self.table.itemSelectionChanged.connect(self._row_selected)
        lay.addWidget(self.table, 1)

        self.detail = QGroupBox("Parameter der markierten Gruppe")
        f = QFormLayout(self.detail)
        self.d_param = QComboBox()
        self.d_param.setMinimumContentsLength(30)
        self.d_param.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.d_speed = dspin(0, 0, 1e6, 0, 10, "mm/min")
        self.d_speed.setSpecialValueText("aus Parameter")
        self.d_cut = QCheckBox("wird geschnitten")
        self.d_del = QPushButton("Gruppe löschen")
        f.addRow("Schneidparameter", self.d_param)
        f.addRow("Vorschub manuell", self.d_speed)
        r = QHBoxLayout()
        r.addWidget(self.d_cut)
        r.addStretch(1)
        r.addWidget(self.d_del)
        f.addRow("", r)
        lay.addWidget(self.detail)
        self.d_param.currentIndexChanged.connect(self._d_param)
        self.d_speed.valueChanged.connect(self._d_speed)
        self.d_cut.toggled.connect(self._d_cut)
        self.d_del.clicked.connect(self._d_delete)
        self.setEnabled(False)

    def set_params(self, params: List[CutParam]):
        self.params = sorted(params, key=lambda p: (p.material.lower(), p.thickness, p.speed or 0))
        self.rebuild()

    def set_project(self, p: Optional[Project]):
        self.project = p
        self.setEnabled(p is not None)
        self.rebuild()

    def rebuild(self):
        self._busy = True
        sel = self.current_group()
        self.table.setRowCount(0)
        self.target.clear()
        p = self.project
        if not p:
            self.detail.setEnabled(False)
            self._busy = False
            return
        for g in p.groups:
            self.target.addItem(g.name, g.id)
        stats = {s.group.id: s for s in p.stats()}
        self.table.setRowCount(len(p.groups))
        for r, g in enumerate(p.groups):
            cb = QToolButton()
            cb.setStyleSheet(f"background:{g.color}; border:1px solid #555; min-width:18px;")
            cb.setToolTip("Farbe ändern")
            cb.clicked.connect(lambda _=False, gg=g: self._pick_color(gg))
            self.table.setCellWidget(r, 0, cb)
            it = QTableWidgetItem(g.name + ("" if g.cut else "  (nicht schneiden)"))
            it.setData(Qt.UserRole, g.id)
            self.table.setItem(r, 1, it)
            st = stats.get(g.id)
            for c, val in ((2, fmt(st.length, 3) if st else "0"), (3, str(st.pierces) if st else "0")):
                ti = QTableWidgetItem(val)
                ti.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                ti.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, c, ti)
        row = next((i for i, g in enumerate(p.groups) if sel and g.id == sel.id), 0)
        self.table.selectRow(row)
        self._busy = False
        self._row_selected()

    def current_group(self) -> Optional[CutGroup]:
        if not self.project:
            return None
        r = self.table.currentRow()
        if r < 0 or r >= len(self.project.groups):
            return None
        it = self.table.item(r, 1)
        return self.project.group(it.data(Qt.UserRole)) if it else None

    def _row_selected(self):
        if self._busy:
            return
        g = self.current_group()
        self.detail.setEnabled(g is not None)
        if not g:
            return
        self._busy = True
        self.detail.setTitle(f"Parameter der Gruppe „{g.name}“")
        self.d_param.clear()
        self.d_param.addItem("wie Hauptmaterial (Reiter Kalkulation)", None)
        for prm in self.params:
            self.d_param.addItem(f"{prm.material} {fmt(prm.thickness, 2)} mm – {prm.label()}", prm.id)
        i = self.d_param.findData(g.param_id) if g.param_id else 0
        self.d_param.setCurrentIndex(max(i, 0))
        self.d_speed.setValue(g.speed_override or 0)
        self.d_cut.setChecked(g.cut)
        self.d_param.setEnabled(g.cut)
        self.d_speed.setEnabled(g.cut)
        from ..core.project import G_INNER, G_OUTER, G_SKIP
        self.d_del.setEnabled(g.id not in (G_OUTER, G_INNER, G_SKIP))
        self._busy = False

    def _d_param(self, *_):
        g = self.current_group()
        if self._busy or not g:
            return
        g.param_id = self.d_param.currentData()
        self.groupsChanged.emit()

    def _d_speed(self, v):
        g = self.current_group()
        if self._busy or not g:
            return
        g.speed_override = v or None
        self.groupsChanged.emit()

    def _d_cut(self, on):
        g = self.current_group()
        if self._busy or not g:
            return
        g.cut = on
        self.rebuild()
        self.groupsChanged.emit()

    def _d_delete(self):
        g = self.current_group()
        if not g or not self.project:
            return
        for k, v in list(self.project.assignment.items()):
            if v == g.id:
                del self.project.assignment[k]
        self.project.groups.remove(g)
        self.rebuild()
        self.groupsChanged.emit()

    def update_stats(self):
        p = self.project
        if not p or self.table.rowCount() != len(p.groups):
            self.rebuild()
            return
        self._busy = True
        stats = {s.group.id: s for s in p.stats()}
        for r, g in enumerate(p.groups):
            st = stats.get(g.id)
            self.table.item(r, 2).setText(fmt(st.length, 3) if st else "0")
            self.table.item(r, 3).setText(str(st.pierces) if st else "0")
        self._busy = False

    def _pick_color(self, g: CutGroup):
        c = QColorDialog.getColor(QColor(g.color), self, "Gruppenfarbe")
        if c.isValid():
            g.color = c.name()
            self.rebuild()
            self.groupsChanged.emit()

    def _name_edited(self, it: QTableWidgetItem):
        if self._busy or it.column() != 1 or not self.project:
            return
        g = self.project.group(it.data(Qt.UserRole))
        name = it.text().replace("(nicht schneiden)", "").strip()
        if g and name:
            g.name = name
            i = self.target.findData(g.id)
            if i >= 0:
                self.target.setItemText(i, g.name)
            self.groupsChanged.emit()

    def show_selection(self, p: Optional[Project], ids, segs: List[Segment]):
        if not p or not ids:
            self.sel.setText("Nichts ausgewählt.<br>Klick = Kontur · Alt+Klick = Einzelelement · "
                             "Shift = hinzufügen/entfernen · Rahmen ziehen · Strg+A = alles · "
                             "Rechtsklick = Gruppe zuweisen")
            return
        L = p.length_of(ids)
        contours = {p.seg_contour.get(i) for i in ids if p.seg_contour.get(i) is not None}
        txt = (f"<span style='font-size:15pt;font-weight:700'>{fmt(L, 3)} mm</span><br>"
               f"{len(ids)} Element(e) · {len(contours)} Kontur(en) · {len(contours)} Einstich(e)")
        if len(ids) == 1:
            i = next(iter(ids))
            s = segs[i]
            txt += f"<br>{s.describe()} · Layer „{s.layer}“"
        elif len(contours) == 1:
            c = p.contours[next(iter(contours))]
            txt += f"<br>Kontur {'geschlossen' if c.closed else 'OFFEN'} ({c.kind})"
        self.sel.setText(txt)


# =====================================================================
class NestPreview(QWidget):
    def __init__(self):
        super().__init__()
        self.res: Optional[NestResult] = None
        self.plate = (300.0, 200.0)
        self.margin = 5.0
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_result(self, res: Optional[NestResult], plate, margin):
        self.res, self.plate, self.margin = res, plate, margin
        self.update()

    def paintEvent(self, e):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        W, H = self.plate
        if W <= 0 or H <= 0:
            return
        r = self.rect().adjusted(8, 8, -8, -8)
        s = min(r.width() / W, r.height() / H)
        ox = r.x() + (r.width() - W * s) / 2
        oy = r.y() + (r.height() - H * s) / 2
        qp.translate(ox, oy + H * s)
        qp.scale(s, -s)
        pen = QPen(QColor("#455a64"), 0)
        qp.setPen(pen)
        qp.setBrush(QColor("#eceff1"))
        qp.drawRect(QRectF(0, 0, W, H))
        qp.setPen(QPen(QColor("#90a4ae"), 0, Qt.DashLine))
        qp.setBrush(Qt.NoBrush)
        qp.drawRect(QRectF(self.margin, self.margin, W - 2 * self.margin, H - 2 * self.margin))
        if not self.res or not self.res.count or self.res.shape is None:
            return
        path = QPainterPath()
        geoms = getattr(self.res.shape, "geoms", [self.res.shape])
        for g in geoms:
            if g.geom_type != "Polygon":
                continue
            path.addPolygon(QPolygonF([QPointF(x, y) for x, y in g.exterior.coords]))
            path.closeSubpath()
        qp.setPen(QPen(QColor("#1565c0"), 0))
        qp.setBrush(QColor(21, 101, 192, 60))
        for x, y in self.res.positions[:5000]:
            qp.save()
            qp.translate(self.margin + x, self.margin + y)
            qp.drawPath(path)
            qp.restore()


class PlatePanel(QWidget):
    changed = Signal()       # Nesting neu berechnen
    pppChanged = Signal()    # nur Stück/Platte geändert

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.nest_count = 0
        self._busy = False
        lay = QVBoxLayout(self)
        lay.addWidget(Title("Rohplatte"))
        form = QFormLayout()
        self.plate = QComboBox()
        self.size = QLabel()
        self.margin = dspin(settings.margin, 0, 1000, 1, 0.5, "mm")
        self.gap = dspin(settings.gap, 0, 1000, 1, 0.5, "mm")
        self.rot = QCheckBox("90° drehen erlaubt")
        self.rot.setChecked(settings.allow_rotation)
        self.stag = QCheckBox("Versetzte Reihen erlaubt (z.B. Ronden)")
        self.stag.setChecked(settings.allow_stagger)
        self.parts = ispin(1, 1, 100000)
        self.parts.setToolTip("Wie viele Teile enthält die Zeichnung? (Normalerweise 1)")
        form.addRow("Format", self.plate)
        form.addRow("Größe", self.size)
        form.addRow("Rand zur Plattenkante", self.margin)
        form.addRow("Abstand zwischen Teilen", self.gap)
        form.addRow("", self.rot)
        form.addRow("", self.stag)
        form.addRow("Teile in der Zeichnung", self.parts)
        lay.addLayout(form)
        lay.addWidget(hline())
        lay.addWidget(Title("Stück pro Platte"))
        self.result = QLabel("–")
        self.result.setWordWrap(True)
        lay.addWidget(self.result)
        row = QHBoxLayout()
        self.auto = QCheckBox("automatisch berechnen")
        self.auto.setChecked(True)
        self.ppp = ispin(1, 0, 10**7, "Stück")
        self.ppp.setEnabled(False)
        row.addWidget(self.auto)
        row.addWidget(self.ppp)
        lay.addLayout(row)
        self.preview = NestPreview()
        lay.addWidget(self.preview, 1)
        note = QLabel("Abschätzung (Raster/Versatz) fürs Angebot – das finale Nesting macht die "
                      "Lasersoftware. Bei Bedarf Häkchen entfernen und Wert manuell eintragen.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#757575; font-size:8pt")
        lay.addWidget(note)
        self.reload_plates()
        for w in (self.margin, self.gap):
            w.valueChanged.connect(self._ch)
        self.rot.toggled.connect(self._ch)
        self.stag.toggled.connect(self._ch)
        self.parts.valueChanged.connect(self._ch)
        self.plate.currentIndexChanged.connect(self._ch)
        self.auto.toggled.connect(self._auto_toggled)
        self.ppp.valueChanged.connect(lambda _: None if self._busy else self.pppChanged.emit())

    def reload_plates(self):
        self._busy = True
        cur = self.plate.currentText() or self.settings.default_plate
        self.plate.clear()
        for pf in self.settings.plate_formats:
            self.plate.addItem(pf.name)
        i = self.plate.findText(cur)
        self.plate.setCurrentIndex(max(i, 0))
        self._busy = False
        self._update_size()

    def plate_size(self):
        pf = self.settings.plate(self.plate.currentText())
        return (pf.width, pf.height) if pf else (0.0, 0.0)

    def _update_size(self):
        w, h = self.plate_size()
        self.size.setText(f"{fmt(w, 1)} × {fmt(h, 1)} mm")

    def _ch(self, *_):
        if self._busy:
            return
        self._update_size()
        self.changed.emit()

    def _auto_toggled(self, on):
        self.ppp.setEnabled(not on)
        if on:
            self._busy = True
            self.ppp.setValue(self.nest_count)
            self._busy = False
        self.changed.emit()

    def set_nest(self, res: Optional[NestResult]):
        self.nest_count = res.count * self.parts.value() if res else 0
        if res is None:
            self.result.setText("Kein geschlossener Umriss – Stück pro Platte bitte manuell eintragen.")
            if self.auto.isChecked():
                self.auto.setChecked(False)
        else:
            t = res.describe()
            if self.parts.value() > 1:
                t += f"<br>× {self.parts.value()} Teile je Zeichnung = <b>{self.nest_count} Stück</b>"
            self.result.setText(f"<b>{t}</b>")
        if self.auto.isChecked():
            self._busy = True
            self.ppp.setValue(self.nest_count)
            self._busy = False
        self.preview.set_result(res, self.plate_size(), self.margin.value())

    def pieces_per_plate(self) -> int:
        return self.ppp.value()


# =====================================================================
class CalcPanel(QWidget):
    changed = Signal()
    materialChanged = Signal()

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.params: List[CutParam] = []
        self._busy = False
        inner = QWidget()
        lay = QVBoxLayout(inner)

        # Kopf
        box = QGroupBox("Kopfdaten (für den Ausdruck)")
        box.setCheckable(True)
        box.setChecked(False)
        f = QFormLayout(box)
        self.h_customer = QLineEdit()
        self.h_drawing = QLineEdit()
        self.h_custfile = QLineEdit()
        self.h_supplier = QLineEdit()
        self.h_notes = QLineEdit()
        for lab, w in (("Kunde", self.h_customer), ("Zeichnungsnummer", self.h_drawing),
                       ("Dateiname Kunde", self.h_custfile), ("Material-Lieferant", self.h_supplier),
                       ("Besonderes", self.h_notes)):
            f.addRow(lab, w)
        box.toggled.connect(lambda on: [f.itemAt(i).widget().setVisible(on)
                                        for i in range(f.count()) if f.itemAt(i).widget()])
        for i in range(f.count()):
            if f.itemAt(i).widget():
                f.itemAt(i).widget().setVisible(False)
        lay.addWidget(box)

        # Material
        lay.addWidget(Title("Hauptmaterial & Schneidparameter"))
        f = QFormLayout()
        self.material = QComboBox()
        self.material.setEditable(False)
        self.thickness = QComboBox()
        self.variant = QComboBox()
        self.speed = dspin(0, 0, 1e6, 0, 10, "mm/min")
        self.speed_note = QLabel("")
        self.gas_lbl = QLabel("–")
        self.gas_rate = dspin(settings.gas_rate_default, 0, 10000, 2, 1, "€/h")
        self.pierce = dspin(settings.pierce_time, 0, 600, 2, 0.1, "s")
        f.addRow("Material", self.material)
        f.addRow("Stärke", self.thickness)
        f.addRow("Parameter", self.variant)
        r = QHBoxLayout()
        r.addWidget(self.speed)
        r.addWidget(self.speed_note)
        f.addRow("Schneidgeschwindigkeit", r)
        f.addRow("Gas / Druck", self.gas_lbl)
        f.addRow("Gaskosten", self.gas_rate)
        f.addRow("Einstechzeit je Einstich", self.pierce)
        lay.addLayout(f)

        # Ohne Zeichnung
        self.manual_box = QGroupBox("Ohne Zeichnung (manuelle Eingabe)")
        f = QFormLayout(self.manual_box)
        self.man_len = dspin(0, 0, 1e9, 3, 1, "mm")
        self.man_pierces = dspin(0, 0, 1e6, 2, 1)
        f.addRow("Schnittlänge je Stück", self.man_len)
        f.addRow("Einstiche je Stück", self.man_pierces)
        lay.addWidget(self.manual_box)

        lay.addWidget(Title("Material & Menge"))
        f = QFormLayout()
        self.ek = dspin(10.0, 0, 1e7, 2, 1, "€")
        self.factor = dspin(settings.factor, 0, 100, 2, 0.05)
        self.factor.setToolTip("1,30 = 30 % Aufschlag auf den Materialeinkauf")
        self.qty = ispin(0, 0, 10**9, "Stück")
        self.qty.setSpecialValueText("– (nur Plattenpreis)")
        self.full = QCheckBox("Angebrochene Platte voll berechnen")
        self.fixed = dspin(0, 0, 1e7, 2, 5, "€")
        f.addRow("EK Material (Platte)", self.ek)
        f.addRow("Faktor / Marge", self.factor)
        f.addRow("Stückzahl Auftrag", self.qty)
        f.addRow("", self.full)
        f.addRow("Fixkosten (Rüsten, CAM)", self.fixed)
        lay.addLayout(f)

        lay.addWidget(Title("Zeiten & Stundensätze"))
        f = QFormLayout()
        self.takt_piece = dspin(settings.takt_per_piece, 0, 1e6, 2, 1, "s")
        self.takt_piece.setToolTip("Handhabung je Teil (Teil entnehmen, ablegen, prüfen)")
        self.takt_plate = dspin(settings.takt_per_plate, 0, 1e6, 2, 10, "s")
        self.takt_plate.setToolTip("Handhabung je Platte (Platte einlegen, Nullpunkt, Restgitter raus)")
        self.post_piece = dspin(settings.post_per_piece, 0, 1e6, 2, 1, "s")
        self.r_cut = dspin(settings.rate_cut, 0, 10000, 2, 5, "€/h")
        self.r_takt = dspin(settings.rate_takt, 0, 10000, 2, 5, "€/h")
        self.r_post = dspin(settings.rate_post, 0, 10000, 2, 5, "€/h")
        self.rounding = QComboBox()
        self.rounding.addItem("Excel-kompatibel (Aufrunden je Schritt)", "excel")
        self.rounding.addItem("Exakt (erst am Ende runden)", "exakt")
        f.addRow("Taktzeit je Stück", self.takt_piece)
        f.addRow("Taktzeit je Platte", self.takt_plate)
        f.addRow("Nachbearbeitung je Stück", self.post_piece)
        f.addRow("Stundensatz Schneiden", self.r_cut)
        f.addRow("Stundensatz Taktzeit", self.r_takt)
        f.addRow("Stundensatz Nachbearbeitung", self.r_post)
        f.addRow("Rundung", self.rounding)
        lay.addLayout(f)

        lay.addWidget(Title("Ergebnis je Platte"))
        self.res_table = QTableWidget(0, 2)
        self.res_table.horizontalHeader().setVisible(False)
        self.res_table.verticalHeader().setVisible(False)
        self.res_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.res_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.res_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.res_table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lay.addWidget(self.res_table)
        self.problems = QLabel("")
        self.problems.setWordWrap(True)
        self.problems.setStyleSheet("color:#b71c1c; font-weight:600")
        lay.addWidget(self.problems)
        lay.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_scroll(inner))

        self.material.currentIndexChanged.connect(self._material_changed)
        self.thickness.currentIndexChanged.connect(self._thickness_changed)
        self.variant.currentIndexChanged.connect(self._variant_changed)
        for w in (self.speed, self.gas_rate, self.pierce, self.man_len, self.man_pierces, self.ek,
                  self.factor, self.fixed, self.takt_piece, self.takt_plate, self.post_piece,
                  self.r_cut, self.r_takt, self.r_post):
            w.valueChanged.connect(self._ch)
        self.qty.valueChanged.connect(self._ch)
        self.full.toggled.connect(self._ch)
        self.rounding.currentIndexChanged.connect(self._ch)
        self.speed.valueChanged.connect(self._speed_note)
        self.rounding.setCurrentIndex(0 if settings.rounding == "excel" else 1)

    # ------------------------------------------------------------ Parameter
    def set_params(self, params: List[CutParam]):
        self.params = params
        cur = self.material.currentText()
        self._busy = True
        self.material.clear()
        mats = sorted({p.material for p in params}, key=str.lower)
        self.material.addItems(mats)
        i = self.material.findText(cur) if cur else self.material.findText("Edelstahl V2A")
        self.material.setCurrentIndex(max(i, 0))
        self._busy = False
        self._material_changed()

    def _material_changed(self, *_):
        if self._busy:
            return
        mat = self.material.currentText()
        cur = self.thickness.currentData()
        self._busy = True
        self.thickness.clear()
        ths = sorted({p.thickness for p in self.params if p.material == mat})
        for t in ths:
            self.thickness.addItem(f"{fmt(t, 2)} mm", t)
        i = self.thickness.findData(cur) if cur is not None else -1
        if i < 0:
            i = self.thickness.findData(1.0)
        self.thickness.setCurrentIndex(max(i, 0))
        self._busy = False
        self._thickness_changed()

    def _thickness_changed(self, *_):
        if self._busy:
            return
        mat = self.material.currentText()
        t = self.thickness.currentData()
        self._busy = True
        self.variant.clear()
        for p in self.params:
            if p.material == mat and p.thickness == t:
                self.variant.addItem(p.label(), p.id)
        self._busy = False
        self._variant_changed()

    def current_param(self) -> Optional[CutParam]:
        pid = self.variant.currentData()
        for p in self.params:
            if p.id == pid:
                return p
        return None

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
            pr = f", {fmt(p.pressure, 1)} bar" if p.pressure not in (None, "") else ""
            self.gas_lbl.setText(f"{p.gas or '–'}{pr}")
            self.gas_rate.setValue(self.settings.gas_rate(p.gas))
            self.pierce.setValue(p.pierce_time if p.pierce_time else self.settings.pierce_time)
        else:
            self.gas_lbl.setText("–")
        self._busy = False
        self._speed_note()
        self.materialChanged.emit()
        self.changed.emit()

    def _speed_note(self, *_):
        p = self.current_param()
        v = self.speed.value()
        if p is None:
            self.speed_note.setText("")
        elif not p.speed:
            self.speed_note.setText("<span style='color:#b71c1c'>kein Wert in der Liste!</span>")
        elif abs((p.speed or 0) - v) > 1e-9:
            self.speed_note.setText(f"<span style='color:#e65100'>manuell (Liste: {fmt(p.speed, 0)})</span>")
        else:
            self.speed_note.setText("<span style='color:#2e7d32'>aus Liste</span>")

    def _ch(self, *_):
        if not self._busy:
            self.changed.emit()

    def set_has_drawing(self, has: bool):
        self.manual_box.setVisible(not has)

    # ------------------------------------------------------------ Ergebnis
    def show_result(self, r: CalcResult, ppp: int):
        rows = [
            ("Stück pro Platte", f"{ppp} Stück"),
            ("Umfang pro Platte (Schnittlänge)", f"{fmt(r.perimeter_plate, 2)} mm"),
            ("Schneidzeit", fmt_time(r.cut_time)),
            ("Einstechzeit", fmt_time(r.pierce_time)),
            ("Taktzeit", fmt_time(r.takt_time)),
            ("Nachbearbeitung", fmt_time(r.post_time)),
            ("", ""),
            ("Preis Schneiden", f"{fmt(r.price_cut)} €"),
            ("Preis Taktzeit", f"{fmt(r.price_takt)} €"),
            ("Preis Nachbearbeitung", f"{fmt(r.price_post)} €"),
            ("VK Material", f"{fmt(r.vk_material)} €"),
            ("Gas", f"{fmt(r.gas)} €"),
            ("GESAMT pro Platte", f"{fmt(r.total_plate)} €"),
            ("Preis pro Stück", f"{fmt(r.price_piece, 4)} €"),
        ]
        if r.plates:
            rows += [("", ""),
                     ("Auftrag: benötigte Platten", f"{r.plates} (letzte zu {fmt(r.last_plate_use * 100, 0)} % genutzt)"),
                     ("Auftrag: Gesamtpreis", f"{fmt(r.job_total)} €"),
                     ("Auftrag: Preis pro Stück", f"{fmt(r.job_piece, 4)} €")]
        if len(r.groups) > 1:
            rows.append(("", ""))
            for g in r.groups:
                rows.append((f"  davon {g.name}", f"{fmt(g.length_plate, 1)} mm · {fmt(g.cut_time, 1)} s · {g.pierces_plate:g} Einst."))
        self.res_table.setRowCount(len(rows))
        for i, (a, b) in enumerate(rows):
            ia, ib = QTableWidgetItem(a), QTableWidgetItem(b)
            ib.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if a.startswith("GESAMT") or a.startswith("Preis pro Stück") or a.startswith("Auftrag: Gesamt"):
                fnt = ia.font()
                fnt.setBold(True)
                ia.setFont(fnt)
                ib.setFont(fnt)
            self.res_table.setItem(i, 0, ia)
            self.res_table.setItem(i, 1, ib)
        self.res_table.resizeRowsToContents()
        h = sum(self.res_table.rowHeight(i) for i in range(len(rows))) + 4
        self.res_table.setFixedHeight(h)
        self.problems.setText("<br>".join("⚠ " + p for p in r.problems))

    # ------------------------------------------------------------ Speichern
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
            takt_piece=self.takt_piece.value(), takt_plate=self.takt_plate.value(),
            post_piece=self.post_piece.value(), r_cut=self.r_cut.value(),
            r_takt=self.r_takt.value(), r_post=self.r_post.value(),
            rounding=self.rounding.currentData())

    def apply_state(self, s: dict):
        h = s.get("header", {})
        self.h_customer.setText(h.get("customer", ""))
        self.h_drawing.setText(h.get("drawing", ""))
        self.h_custfile.setText(h.get("custfile", ""))
        self.h_supplier.setText(h.get("supplier", ""))
        self.h_notes.setText(h.get("notes", ""))
        if s.get("param_id"):
            self.select_param(s["param_id"])
        self._busy = True
        for key, w in (("speed", self.speed), ("gas_rate", self.gas_rate), ("pierce", self.pierce),
                       ("man_len", self.man_len), ("man_pierces", self.man_pierces), ("ek", self.ek),
                       ("factor", self.factor), ("fixed", self.fixed),
                       ("takt_piece", self.takt_piece), ("takt_plate", self.takt_plate),
                       ("post_piece", self.post_piece), ("r_cut", self.r_cut),
                       ("r_takt", self.r_takt), ("r_post", self.r_post)):
            if key in s:
                w.setValue(s[key])
        self.qty.setValue(int(s.get("qty", 0)))
        self.full.setChecked(bool(s.get("full", False)))
        i = self.rounding.findData(s.get("rounding", "excel"))
        self.rounding.setCurrentIndex(max(i, 0))
        self._busy = False
        self._speed_note()
        self.changed.emit()
