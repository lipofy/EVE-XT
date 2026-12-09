"""Dialoge: Einstellungen, Schneidparameter, Kalibrierung."""
from __future__ import annotations

import os
from typing import List, Optional

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QMessageBox, QPushButton, QTabWidget, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ..core import params as P
from ..core.scale import scale_label, snap_to_standard
from .theme import theme
from .widgets import buttons, dspin, fmt


# =====================================================================
class SettingsDialog(QDialog):
    def __init__(self, settings: P.Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Einstellungen")
        self.resize(640, 560)
        self.s = settings
        tabs = QTabWidget()

        # Preise & Zeiten
        w = QWidget()
        f = QFormLayout(w)
        self.rate_cut = dspin(settings.rate_cut, 0, 10000, 2, 5, "€/h")
        self.rate_takt = dspin(settings.rate_takt, 0, 10000, 2, 5, "€/h")
        self.rate_post = dspin(settings.rate_post, 0, 10000, 2, 5, "€/h")
        self.gas_default = dspin(settings.gas_rate_default, 0, 10000, 2, 1, "€/h")
        self.gas_n2 = dspin(settings.gas_rates.get("N2", 0) or 0, 0, 10000, 2, 1, "€/h")
        self.gas_o2 = dspin(settings.gas_rates.get("O2", 0) or 0, 0, 10000, 2, 1, "€/h")
        self.gas_air = dspin(settings.gas_rates.get("Luft", 0) or 0, 0, 10000, 2, 1, "€/h")
        for g in (self.gas_n2, self.gas_o2, self.gas_air):
            g.setSpecialValueText("= Standard")
        self.pierce = dspin(settings.pierce_time, 0, 600, 2, 0.1, "s")
        self.takt = dspin(settings.takt_per_plate, 0, 1e6, 0, 10, "s")
        self.takt.setToolTip("Rohplatte einlegen und nach dem Schneiden samt aller Teile herausnehmen")
        self.post_piece = dspin(settings.post_per_piece, 0, 1e6, 2, 1, "s")
        self.post_par = QCheckBox("Nachbearbeitung läuft während des Schneidens "
                                  "(nur die Zeit darüber hinaus berechnen)")
        self.post_par.setChecked(settings.post_parallel)
        self.factor = dspin(settings.factor, 0, 100, 2, 0.05)
        self.rounding = QComboBox()
        self.rounding.addItem("wie Excel (aufrunden je Schritt)", "excel")
        self.rounding.addItem("exakt (erst am Ende runden)", "exakt")
        self.rounding.setCurrentIndex(0 if settings.rounding == "excel" else 1)
        f.addRow("Stundensatz Laser", self.rate_cut)
        f.addRow("Stundensatz Ein-/Auslegen", self.rate_takt)
        f.addRow("Stundensatz Nachbearbeitung", self.rate_post)
        f.addRow(QLabel("<b>Gaskosten je Stunde Laserzeit</b>"))
        f.addRow("Standard (alle Gase)", self.gas_default)
        f.addRow("Stickstoff N2", self.gas_n2)
        f.addRow("Sauerstoff O2", self.gas_o2)
        f.addRow("Druckluft", self.gas_air)
        f.addRow(QLabel("<b>Vorgaben</b> (werden sofort in die offene Kalkulation übernommen, "
                        "außer von Hand geänderte Werte)"))
        f.addRow("Einstechzeit je Einstich", self.pierce)
        f.addRow("Ein- und Auslegen (Taktzeit) je Platte", self.takt)
        f.addRow("Nachbearbeitung je Stück", self.post_piece)
        f.addRow("", self.post_par)
        f.addRow("Faktor Material", self.factor)
        f.addRow("Rundung", self.rounding)
        self.theme_box = QComboBox()
        for label, key in (("wie Windows", "system"), ("Hell", "light"), ("Dunkel", "dark")):
            self.theme_box.addItem(label, key)
        self.theme_box.setCurrentIndex(max(self.theme_box.findData(settings.theme), 0))
        f.addRow("Darstellung", self.theme_box)
        tabs.addTab(w, "Preise && Zeiten")

        # Platten
        w = QWidget()
        v = QVBoxLayout(w)
        self.plates = QTableWidget(0, 3)
        self.plates.setHorizontalHeaderLabels(["Name", "Breite X [mm]", "Höhe Y [mm]"])
        self.plates.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for pf in settings.plate_formats:
            self._add_plate_row(pf.name, pf.width, pf.height)
        v.addWidget(self.plates)
        row = QHBoxLayout()
        b1 = QPushButton("Format hinzufügen")
        b1.clicked.connect(lambda: self._add_plate_row("Neu", 1000, 500))
        b2 = QPushButton("Markiertes löschen")
        b2.clicked.connect(lambda: self.plates.removeRow(self.plates.currentRow()))
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        v.addLayout(row)
        f2 = QFormLayout()
        self.default_plate = QLineEdit(settings.default_plate)
        self.margin = dspin(settings.margin, 0, 1000, 1, 0.5, "mm")
        self.gap = dspin(settings.gap, 0, 1000, 1, 0.5, "mm")
        f2.addRow("Standardformat (Name)", self.default_plate)
        f2.addRow("Rand zur Plattenkante", self.margin)
        f2.addRow("Abstand zwischen Teilen", self.gap)
        v.addLayout(f2)
        tabs.addTab(w, "Plattenformate")

        # Dateien
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel(
            "Excel-Schneidparameterlisten namens „Schneidparameter*.xlsx/.xls“ im Programm- oder "
            "Datenordner werden automatisch geladen. Weitere Excel-Dateien:"))
        self.excel = QListWidget()
        self.excel.addItems(settings.extra_excel_files)
        v.addWidget(self.excel)
        row = QHBoxLayout()
        b1 = QPushButton("Excel-Datei hinzufügen …")
        b1.clicked.connect(self._add_excel)
        b2 = QPushButton("Entfernen")
        b2.clicked.connect(lambda: self.excel.takeItem(self.excel.currentRow()))
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        v.addLayout(row)
        self.snap = dspin(settings.snap_tol, 0.0001, 5, 4, 0.005, "mm")
        f3 = QFormLayout()
        f3.addRow("Fangtoleranz Konturen", self.snap)
        v.addLayout(f3)
        dd = P.data_dir()
        lbl = QLabel(f"Datenordner: <a href='{QUrl.fromLocalFile(dd).toString()}'>{dd}</a>")
        lbl.setOpenExternalLinks(True)
        lbl.setWordWrap(True)
        v.addWidget(lbl)
        v.addStretch(1)
        tabs.addTab(w, "Dateien && Genauigkeit")

        bb = buttons(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(bb)

    def _add_plate_row(self, name, w, h):
        r = self.plates.rowCount()
        self.plates.insertRow(r)
        self.plates.setItem(r, 0, QTableWidgetItem(str(name)))
        self.plates.setItem(r, 1, QTableWidgetItem(fmt(w, 1)))
        self.plates.setItem(r, 2, QTableWidgetItem(fmt(h, 1)))

    def _add_excel(self):
        f, _ = QFileDialog.getOpenFileName(self, "Excel-Schneidparameter", "",
                                           "Excel (*.xlsx *.xlsm *.xls)")
        if f:
            self.excel.addItem(f)

    def _save(self):
        s = self.s
        plates = []
        for r in range(self.plates.rowCount()):
            try:
                name = self.plates.item(r, 0).text().strip()
                w = float(self.plates.item(r, 1).text().replace(".", "").replace(",", "."))
                h = float(self.plates.item(r, 2).text().replace(".", "").replace(",", "."))
            except (AttributeError, ValueError):
                QMessageBox.warning(self, "Plattenformate", f"Zeile {r + 1}: Maße ungültig.")
                return
            if name and w > 0 and h > 0:
                plates.append(P.PlateFormat(name, w, h))
        if not plates:
            QMessageBox.warning(self, "Plattenformate", "Mindestens ein Format anlegen.")
            return
        s.plate_formats = plates
        s.default_plate = self.default_plate.text().strip() or plates[0].name
        s.margin, s.gap = self.margin.value(), self.gap.value()
        s.rate_cut, s.rate_takt, s.rate_post = (self.rate_cut.value(), self.rate_takt.value(),
                                                self.rate_post.value())
        s.gas_rate_default = self.gas_default.value()
        s.gas_rates = {k: w.value() for k, w in (("N2", self.gas_n2), ("O2", self.gas_o2),
                                                  ("Luft", self.gas_air)) if w.value() > 0}
        s.pierce_time = self.pierce.value()
        s.takt_per_plate = self.takt.value()
        s.post_per_piece = self.post_piece.value()
        s.post_parallel = self.post_par.isChecked()
        s.theme = self.theme_box.currentData()
        s.factor = self.factor.value()
        s.rounding = self.rounding.currentData()
        s.snap_tol = self.snap.value()
        s.extra_excel_files = [self.excel.item(i).text() for i in range(self.excel.count())]
        P.save_settings(s)
        self.accept()


# =====================================================================
COLS = ["Material", "Stärke [mm]", "Vorschub [mm/min]", "Gas", "Druck [bar]",
        "Einstechzeit [s]", "Kommentar", "Quelle"]


class ParamsDialog(QDialog):
    def __init__(self, settings: P.Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Schneidparameter")
        self.resize(980, 620)
        self.settings = settings
        self.params: List[P.CutParam] = []
        lay = QVBoxLayout(self)
        info = QLabel("Programm-Parameter sind hier bearbeitbar. Parameter aus Excel-Listen "
                      "(ausgegraut) werden in der Excel gepflegt. Je Material + Stärke sind mehrere Einträge "
                      "möglich (z.B. anderes Gas) – sie erscheinen in der Kalkulation zur Auswahl.")
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtern (z.B. „V2A“ oder „Alu“) …")
        self.filter.textChanged.connect(self._apply_filter)
        row.addWidget(self.filter)
        lay.addLayout(row)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        self.table.setSortingEnabled(False)
        lay.addWidget(self.table, 1)
        self.err = QLabel("")
        self.err.setStyleSheet(f"color:{theme.c['err']}")
        self.err.setWordWrap(True)
        lay.addWidget(self.err)
        row = QHBoxLayout()
        for text, fn in (("Neuer Parameter", self._new), ("Markierte löschen", self._delete),
                         ("Excel-Zeilen ins Programm übernehmen", self._adopt),
                         ("Als Excel exportieren …", self._export),
                         ("Datenordner öffnen", self._open_dir)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        bb = buttons(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._load()

    def _load(self):
        self.params, errors = P.load_all_params(self.settings)
        self.err.setText("<br>".join(errors))
        self._fill()

    def _fill(self):
        self.table.setRowCount(0)
        for p in self.params:
            self._append(p)
        self._apply_filter()

    def _append(self, p: P.CutParam):
        r = self.table.rowCount()
        self.table.insertRow(r)
        vals = [p.material, fmt(p.thickness, 3).rstrip("0").rstrip(","),
                "" if p.speed is None else fmt(p.speed, 0), p.gas,
                "" if p.pressure is None else fmt(p.pressure, 1),
                "" if p.pierce_time is None else fmt(p.pierce_time, 2), p.comment, p.source]
        editable = p.source == "Programm"
        for c, v in enumerate(vals):
            it = QTableWidgetItem(str(v))
            if c == 0:
                it.setData(Qt.UserRole, p.id)
            if not editable or c == 7:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setBackground(QColor(theme.c["alt"]))
                it.setForeground(QColor(theme.c["muted"]))
            if c == 2 and not p.speed:
                it.setBackground(QColor(theme.c["err_bg"]))
            self.table.setItem(r, c, it)

    def _apply_filter(self):
        t = self.filter.text().lower().strip()
        for r in range(self.table.rowCount()):
            m = self.table.item(r, 0).text().lower()
            self.table.setRowHidden(r, bool(t) and t not in m)

    def _new(self):
        self.filter.clear()
        p = P.CutParam("Neues Material", 1.0, 1000.0, "N2", 18.0)
        self.params.append(p)
        self._append(p)
        self.table.scrollToBottom()
        self.table.editItem(self.table.item(self.table.rowCount() - 1, 0))

    def _rows_selected(self):
        return sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)

    def _delete(self):
        for r in self._rows_selected():
            pid = self.table.item(r, 0).data(Qt.UserRole)
            p = next((x for x in self.params if x.id == pid), None)
            if p and p.source == "Programm":
                self.table.removeRow(r)
                self.params.remove(p)

    def _adopt(self):
        for r in self._rows_selected():
            pid = self.table.item(r, 0).data(Qt.UserRole)
            p = next((x for x in self.params if x.id == pid), None)
            if p and p.source != "Programm":
                self.params.append(P.CutParam(p.material, p.thickness, p.speed, p.gas,
                                              p.pressure, p.comment, p.pierce_time))
        self._sync()
        self._fill()

    @staticmethod
    def _num(s: str) -> Optional[float]:
        s = (s or "").strip().replace(" ", "")
        if not s:
            return None
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        return float(s)

    def _sync(self) -> bool:
        by_id = {p.id: p for p in self.params}
        for r in range(self.table.rowCount()):
            pid = self.table.item(r, 0).data(Qt.UserRole)
            p = by_id.get(pid)
            if not p or p.source != "Programm":
                continue
            try:
                p.material = self.table.item(r, 0).text().strip()
                p.thickness = self._num(self.table.item(r, 1).text()) or 0.0
                p.speed = self._num(self.table.item(r, 2).text())
                p.gas = P.normalize_gas(self.table.item(r, 3).text())
                p.pressure = self._num(self.table.item(r, 4).text())
                p.pierce_time = self._num(self.table.item(r, 5).text())
                p.comment = self.table.item(r, 6).text()
            except ValueError:
                QMessageBox.warning(self, "Schneidparameter", f"Zeile {r + 1}: Zahl ungültig.")
                return False
        return True

    def _export(self):
        if not self._sync():
            return
        f, _ = QFileDialog.getSaveFileName(self, "Excel exportieren",
                                           os.path.join(P.data_dir(), "Schneidparameter.xlsx"),
                                           "Excel (*.xlsx)")
        if f:
            P.write_excel_template(f, [p for p in self.params if p.source == "Programm"])
            QMessageBox.information(self, "Export", "Gespeichert. Hinweis: Eine Datei namens "
                                    "„Schneidparameter*.xlsx“ im Datenordner wird beim nächsten Start "
                                    "zusätzlich geladen (Einträge erscheinen dann doppelt).")

    def _open_dir(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(P.data_dir()))

    def _save(self):
        if not self._sync():
            return
        P.save_program_params(self.params)
        self.accept()


# =====================================================================
class CalibrateDialog(QDialog):
    """Bekanntes Maß eingeben -> Maßstabsfaktor. Bei einem Kreis direkt den Durchmesser."""

    def __init__(self, raw_length: float, parent=None, diameter: Optional[float] = None):
        super().__init__(parent)
        self.setWindowTitle("Maßstab kalibrieren")
        self.raw = diameter if diameter else raw_length
        self.factor: Optional[float] = None
        what = "Durchmesser" if diameter else "Länge"
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"Markierter {what} in der Datei: <b>{fmt(self.raw, 4)} mm</b>"))
        f = QFormLayout()
        self.real = dspin(self.raw, 1e-6, 1e9, 4, 1, "mm")
        f.addRow(f"Richtiger {what} laut Zeichnung", self.real)
        lay.addLayout(f)
        self.info = QLabel()
        lay.addWidget(self.info)
        tip = QLabel("Tipp: Am einfachsten einen Kreis mit bekanntem Durchmesser markieren "
                     "oder mit Alt+Klick eine einzelne bemaßte Linie.")
        tip.setWordWrap(True)
        tip.setObjectName("muted")
        lay.addWidget(tip)
        bb = buttons(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.real.valueChanged.connect(self._upd)
        self._upd()
        self.real.selectAll()

    def _f(self) -> float:
        return self.real.value() / self.raw

    def _upd(self, *_):
        f = self._f()
        snap = snap_to_standard(f)
        t = f"Maßstab {scale_label(f)} (Faktor {fmt(f, 6)})"
        if snap and abs(snap[1] - f) > 1e-12:
            t += f"<br>Nahe am Normmaßstab <b>{snap[0]}</b> – wird darauf gerundet."
        self.info.setText(t)

    def _ok(self):
        f = self._f()
        snap = snap_to_standard(f)
        self.factor = snap[1] if snap else f
        self.accept()
