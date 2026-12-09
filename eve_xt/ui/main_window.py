"""Hauptfenster."""
from __future__ import annotations

import json
import os
import uuid
from typing import Optional

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QDockWidget, QFileDialog, QInputDialog, QLabel,
                               QMainWindow, QMessageBox, QTabWidget, QToolBar, QVBoxLayout,
                               QWidget)

from .. import __version__
from ..core import params as P
from ..core.calc import CalcInput, GroupInput, calculate
from ..core.importers import FILE_FILTER, load_drawing
from ..core.nesting import nest
from ..core.project import GROUP_COLORS, CutGroup, Project
from ..core.scale import scale_label
from .canvas import DrawingView
from .dialogs import CalibrateDialog, ParamsDialog, SettingsDialog
from .panels import CalcPanel, DrawingPanel, GroupsPanel, PlatePanel, _scroll
from .report import export_pdf
from .widgets import fmt

PROJECT_FILTER = "Schneiden-Kalkulation (*.skalk)"

HELP = """<h3>Bedienung</h3>
<ol>
<li><b>Datei laden:</b> DXF, PDF, AI oder EPS in das Fenster ziehen oder Strg+O.</li>
<li><b>Prüfen:</b> Links Maßstab und Außenmaß kontrollieren. Bei PDF/AI/EPS den Maßstab
bestätigen oder <i>Kalibrieren</i> (Element mit bekanntem Maß anklicken → Sollmaß eingeben).</li>
<li><b>Auswählen &amp; Gruppieren:</b> Klick = ganze Kontur, Alt+Klick = Einzelelement,
Shift+Klick = hinzufügen/entfernen, Rahmen ziehen = alles darin, Strg+A = alles, Esc = nichts.
Rechtsklick = Auswahl einer Schnittgruppe zuweisen. Innen-/Außenkonturen werden automatisch erkannt.</li>
<li><b>Platte:</b> Format wählen – Stück pro Platte wird automatisch berechnet (Raster oder versetzt).</li>
<li><b>Kalkulation:</b> Material/Stärke wählen – Vorschub, Gas und Druck kommen aus der Parameterliste.
EK, Faktor, Zeiten eintragen → Preis pro Platte und Stück. Strg+P = PDF-Kalkulationsblatt.</li>
</ol>
<p><b>Ansicht:</b> Mausrad = Zoom, mittlere Maustaste ziehen = verschieben, F = alles zeigen.</p>
<h3>Begriffe</h3>
<p><b>Umfang pro Platte</b> = Gesamtlänge aller Schneidlinien aller Teile einer Platte.<br>
<b>Einstechzeit</b> = Einstiche × Zeit je Einstich (jede Kontur = 1 Einstich).<br>
<b>Taktzeit</b> = Handhabung (Platte einlegen, Teile entnehmen …), mit eigenem Stundensatz.<br>
<b>VK Material</b> = Verkaufspreis Material = EK × Faktor.</p>"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = P.load_settings()
        self.params, self.param_errors = P.load_all_params(self.settings)
        self.project: Optional[Project] = None
        self.result = None
        self.project_file: Optional[str] = None
        self.setWindowTitle(f"Schneiden-Kalkulation {__version__}")
        self.resize(1500, 920)

        self.view = DrawingView()
        self.setCentralWidget(self.view)

        self.dpanel = DrawingPanel()
        dock = QDockWidget("Zeichnung", self)
        dock.setObjectName("dock_drawing")
        dock.setWidget(_scroll(self.dpanel))
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        dock.setMinimumWidth(320)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

        self.gpanel = GroupsPanel()
        self.ppanel = PlatePanel(self.settings)
        self.cpanel = CalcPanel(self.settings)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.gpanel, "1 · Auswahl && Gruppen")
        self.tabs.addTab(_scroll(self.ppanel), "2 · Platte")
        self.tabs.addTab(self.cpanel, "3 · Kalkulation")
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.tabs, 1)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setStyleSheet("background:#263238; color:white; padding:10px; font-size:11pt;")
        self.summary.setWordWrap(True)
        rl.addWidget(self.summary)
        dock = QDockWidget("Kalkulation", self)
        dock.setObjectName("dock_calc")
        dock.setWidget(right)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        dock.setMinimumWidth(470)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)

        self.status = QLabel("Bereit.")
        self.statusBar().addWidget(self.status, 1)

        self._build_actions()
        self.nest_timer = QTimer(self)
        self.nest_timer.setSingleShot(True)
        self.nest_timer.setInterval(250)
        self.nest_timer.timeout.connect(self._run_nest)

        # Signale
        self.view.fileDropped.connect(self.open_path)
        self.view.selectionChanged.connect(self._selection_changed)
        self.view.hoverChanged.connect(self._hover)
        self.view.assignRequested.connect(self._assign)
        self.dpanel.optionsChanged.connect(self._reanalyze)
        self.dpanel.scaleChanged.connect(self._scale_changed)
        self.dpanel.calibrateRequested.connect(self._calibrate)
        self.gpanel.assign.connect(self._assign)
        self.gpanel.newGroupFromSelection.connect(self._new_group)
        self.gpanel.resetAuto.connect(self._reset_groups)
        self.gpanel.groupsChanged.connect(self._groups_changed)
        self.ppanel.changed.connect(self.nest_timer.start)
        self.ppanel.pppChanged.connect(self.recalc)
        self.cpanel.changed.connect(self.recalc)

        self.cpanel.set_params(self.params)
        self.gpanel.set_params(self.params)
        self.cpanel.set_has_drawing(False)
        self.ppanel.auto.setChecked(False)
        self.ppanel.ppp.setValue(54)
        self.recalc()
        qs = QSettings("Schneiden-Kalkulation", "Schneiden-Kalkulation")
        if qs.value("state"):
            self.restoreState(qs.value("state"))
        if self.param_errors:
            QTimer.singleShot(300, lambda: QMessageBox.warning(
                self, "Schneidparameter", "\n".join(self.param_errors)))

    # ------------------------------------------------------------ Aktionen
    def _build_actions(self):
        tb = QToolBar("Werkzeuge")
        tb.setObjectName("toolbar")
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)

        def act(text, slot, key=None, tip=None):
            a = QAction(text, self)
            if key:
                a.setShortcut(QKeySequence(key))
            if tip:
                a.setToolTip(tip)
            a.triggered.connect(slot)
            tb.addAction(a)
            return a

        act("Datei öffnen", self.open_dialog, "Ctrl+O", "DXF, PDF, AI, EPS öffnen (Strg+O)")
        act("Kalkulation laden", self.load_project, "Ctrl+L")
        act("Kalkulation speichern", self.save_project, "Ctrl+S")
        act("PDF-Kalkulationsblatt", self.export_report, "Ctrl+P")
        tb.addSeparator()
        act("Alles zeigen", self.view.fit, None, "Taste F")
        act("Alles auswählen", self.view.select_all)
        act("Kalibrieren", self._calibrate)
        tb.addSeparator()
        act("Schneidparameter", self.edit_params)
        act("Einstellungen", self.edit_settings)
        act("Hilfe", lambda: QMessageBox.information(self, "Hilfe", HELP), "F1")

    # ------------------------------------------------------------ Laden
    def open_dialog(self):
        f, _ = QFileDialog.getOpenFileName(self, "Vektordatei öffnen", self._last_dir(), FILE_FILTER)
        if f:
            self.open_path(f)

    def _last_dir(self) -> str:
        return QSettings("Schneiden-Kalkulation", "Schneiden-Kalkulation").value("last_dir", os.path.expanduser("~"))

    def open_path(self, path: str, project_state: Optional[dict] = None) -> bool:
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            d = load_drawing(path)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Datei kann nicht geöffnet werden", str(exc))
            return False
        try:
            p = Project(d, snap_tol=self.settings.snap_tol)
            if project_state:
                p.apply_dict(project_state)
            elif d.scale_hints and not d.scale_reliable:
                pass  # Vorschläge werden angezeigt, Übernahme durch den Nutzer
            self.project = p
            self.project_file = None if project_state is None else self.project_file
            QSettings("Schneiden-Kalkulation", "Schneiden-Kalkulation").setValue("last_dir", os.path.dirname(path))
            self.view.set_project(p)
            self.dpanel.set_project(p)
            self.gpanel.set_project(p)
            self.cpanel.set_has_drawing(True)
            if not project_state:
                self.ppanel.auto.setChecked(True)
                if not self.cpanel.h_custfile.text():
                    self.cpanel.h_custfile.setText(os.path.basename(path))
            self.setWindowTitle(f"{os.path.basename(path)} – Schneiden-Kalkulation")
            self._run_nest()
            self.tabs.setCurrentIndex(0)
            self.status.setText(f"Geladen: {path}")
        finally:
            QApplication.restoreOverrideCursor()
        return True

    # ------------------------------------------------------------ Änderungen
    def _reanalyze(self):
        if not self.project:
            return
        self.project.analyze()
        self.view.selected &= set(self.project.active)
        self.view.refresh_styles()
        self.dpanel.refresh()
        self.gpanel.update_stats()
        self._selection_changed()
        self.nest_timer.start()

    def _scale_changed(self):
        self.dpanel.refresh()
        self.gpanel.update_stats()
        self._selection_changed()
        self.nest_timer.start()

    def _groups_changed(self):
        self.view.refresh_styles()
        self.gpanel.update_stats()
        self.dpanel.refresh()
        self.nest_timer.start()

    def _assign(self, gid: str):
        if not self.project or not self.view.selected or not gid:
            return
        self.project.assign(self.view.selected, gid)
        g = self.project.group(gid)
        self.status.setText(f"{len(self.view.selected)} Element(e) → „{g.name}“")
        self._groups_changed()

    def _new_group(self):
        if not self.project:
            return
        n = len(self.project.groups)
        name, ok = QInputDialog.getText(self, "Neue Schnittgruppe", "Name:", text=f"Gruppe {n - 2}")
        if not ok or not name.strip():
            return
        g = CutGroup(uuid.uuid4().hex[:8], name.strip(), GROUP_COLORS[(n - 3) % len(GROUP_COLORS)])
        self.project.groups.append(g)
        self.gpanel.rebuild()
        if self.view.selected:
            self.project.assign(self.view.selected, g.id)
        self._groups_changed()

    def _reset_groups(self):
        if self.project:
            self.project.reset_assignment()
            self._groups_changed()

    def _selection_changed(self):
        p = self.project
        ids = self.view.selected
        self.gpanel.show_selection(p, ids, p.drawing.segments if p else [])

    def _hover(self, i: int):
        p = self.project
        if not p or i < 0:
            self.status.setText("")
            return
        s = p.drawing.segments[i]
        g = p.group(p.group_of(i))
        self.status.setText(f"{s.describe()} · Länge {fmt(s.length() * p.scale_factor, 4)} mm · "
                            f"Layer „{s.layer}“ · Gruppe „{g.name if g else '–'}“")

    def _calibrate(self):
        p = self.project
        if not p:
            return
        if not self.view.selected:
            QMessageBox.information(self, "Kalibrieren",
                                    "Bitte zuerst ein Element mit bekanntem Maß anklicken "
                                    "(z.B. einen Kreis oder mit Alt+Klick eine bemaßte Linie).")
            return
        raw = sum(p.drawing.segments[i].length() for i in self.view.selected)
        dlg = CalibrateDialog(raw, self)
        if dlg.exec() and dlg.factor:
            self.dpanel.apply_calibration(dlg.factor)
            self.status.setText(f"Maßstab kalibriert: {scale_label(dlg.factor)} (Faktor {fmt(dlg.factor, 6)})")

    # ------------------------------------------------------------ Nesting & Kalkulation
    def _run_nest(self):
        p = self.project
        if not p:
            return
        outline = p.outline()
        if outline is None:
            self.ppanel.set_nest(None)
            self.recalc()
            return
        outline = outline.simplify(0.01, preserve_topology=True)
        w, h = self.ppanel.plate_size()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = nest(outline, w, h, self.ppanel.margin.value(), self.ppanel.gap.value(),
                       rotations=(0.0, 90.0) if self.ppanel.rot.isChecked() else (0.0,),
                       offsets=(0.5, 0.25, 0.333333, 0.75) if self.ppanel.stag.isChecked() else ())
        finally:
            QApplication.restoreOverrideCursor()
        self.ppanel.set_nest(res)
        self.recalc()

    def _param(self, pid):
        return next((x for x in self.params if x.id == pid), None)

    def _group_inputs(self):
        c = self.cpanel
        p = self.project
        main_param = c.current_param()
        main = dict(speed=c.speed.value(), gas=main_param.gas if main_param else "",
                    gas_rate=c.gas_rate.value(), pierce=c.pierce.value(),
                    label=(f"{main_param.material} {fmt(main_param.thickness, 2)} mm · "
                           f"{fmt(c.speed.value(), 0)} mm/min · {main_param.gas}") if main_param else "–")
        if not p:
            return [GroupInput("Manuell", c.man_len.value(), c.man_pierces.value(), main["speed"],
                               main["gas"], main["gas_rate"], main["pierce"])], [
                dict(name="Manuell", param=main["label"], length=c.man_len.value(),
                     pierces=c.man_pierces.value())]
        parts = max(self.ppanel.parts.value(), 1)
        gins, info = [], []
        for st in p.stats():
            g = st.group
            if not g.cut or st.length <= 0:
                continue
            prm = self._param(g.param_id) if g.param_id else None
            if prm:
                speed, gas = prm.speed or 0, prm.gas
                rate = self.settings.gas_rate(gas)
                pierce = prm.pierce_time or c.pierce.value()
                label = f"{prm.material} {fmt(prm.thickness, 2)} mm · {fmt(speed, 0)} mm/min · {gas}"
            else:
                speed, gas, rate, pierce, label = (main["speed"], main["gas"], main["gas_rate"],
                                                   main["pierce"], main["label"])
            if g.speed_override:
                speed = g.speed_override
                label += f" (Vorschub manuell {fmt(speed, 0)})"
            gins.append(GroupInput(g.name, st.length / parts, st.pierces / parts, speed, gas, rate, pierce))
            info.append(dict(name=g.name, param=label, length=st.length / parts, pierces=st.pierces / parts))
        return gins, info

    def _calc_input(self):
        c = self.cpanel
        groups, info = self._group_inputs()
        inp = CalcInput(
            ek_plate=c.ek.value(), factor=c.factor.value(),
            pieces_per_plate=self.ppanel.pieces_per_plate(), groups=groups,
            takt_per_piece=c.takt_piece.value(), takt_per_plate=c.takt_plate.value(),
            post_per_piece=c.post_piece.value(), rate_cut=c.r_cut.value(),
            rate_takt=c.r_takt.value(), rate_post=c.r_post.value(), quantity=c.qty.value(),
            charge_full_plates=c.full.isChecked(), fixed_costs=c.fixed.value(),
            rounding=c.rounding.currentData())
        return inp, info

    def recalc(self):
        inp, _ = self._calc_input()
        r = calculate(inp)
        if self.project and not self.project.scale_confirmed:
            r.problems.insert(0, "Maßstab nicht bestätigt – Längen ggf. falsch!")
        self.result = r
        self.cpanel.show_result(r, inp.pieces_per_plate)
        warn = ""
        if r.problems:
            warn = f"<br><span style='color:#ff8a80'>⚠ {r.problems[0]}</span>"
        job = ""
        if r.plates:
            job = (f"<br>Auftrag {inp.quantity} Stk.: <b>{fmt(r.job_total)} €</b> "
                   f"({fmt(r.job_piece, 4)} €/Stk., {r.plates} Platten)")
        self.summary.setText(
            f"Pro Platte: <b>{fmt(r.total_plate)} €</b> &nbsp;·&nbsp; Pro Stück: "
            f"<b style='font-size:14pt'>{fmt(r.price_piece, 4)} €</b>"
            f"<br><span style='color:#b0bec5'>{inp.pieces_per_plate} Stk./Platte · "
            f"Laserzeit {fmt(r.laser_time / 60, 1)} min/Platte</span>{job}{warn}")

    # ------------------------------------------------------------ Dialoge
    def edit_settings(self):
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.ppanel.reload_plates()
            if self.project:
                self.project.snap_tol = self.settings.snap_tol
                self._reanalyze()
            self.nest_timer.start()

    def edit_params(self):
        dlg = ParamsDialog(self.settings, self)
        if dlg.exec():
            self.params, errs = P.load_all_params(self.settings)
            self.cpanel.set_params(self.params)
            self.gpanel.set_params(self.params)
            self.recalc()

    # ------------------------------------------------------------ Speichern / Bericht
    def _state(self) -> dict:
        pp = self.ppanel
        return dict(
            version=1, app=__version__,
            drawing_path=self.project.drawing.path if self.project else None,
            project=self.project.to_dict() if self.project else None,
            calc=self.cpanel.state(),
            plate=dict(name=pp.plate.currentText(), margin=pp.margin.value(), gap=pp.gap.value(),
                       rot=pp.rot.isChecked(), stag=pp.stag.isChecked(), parts=pp.parts.value(),
                       auto=pp.auto.isChecked(), ppp=pp.ppp.value()),
            result=dict(total_plate=self.result.total_plate, price_piece=self.result.price_piece,
                        job_total=self.result.job_total) if self.result else None,
            settings_snapshot=dict(rate_cut=self.settings.rate_cut, rate_takt=self.settings.rate_takt,
                                   rate_post=self.settings.rate_post,
                                   gas_rate_default=self.settings.gas_rate_default,
                                   gas_rates=self.settings.gas_rates),
        )

    def save_project(self):
        start = self.project_file or (os.path.splitext(self.project.drawing.path)[0] + ".skalk"
                                      if self.project else os.path.join(self._last_dir(), "Kalkulation.skalk"))
        f, _ = QFileDialog.getSaveFileName(self, "Kalkulation speichern", start, PROJECT_FILTER)
        if not f:
            return
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(self._state(), fh, ensure_ascii=False, indent=1)
        self.project_file = f
        self.status.setText(f"Gespeichert: {f}")

    def load_project(self):
        f, _ = QFileDialog.getOpenFileName(self, "Kalkulation laden", self._last_dir(), PROJECT_FILTER)
        if not f:
            return
        with open(f, encoding="utf-8") as fh:
            st = json.load(fh)
        self.project_file = f
        dp = st.get("drawing_path")
        if dp and not os.path.exists(dp):
            alt = os.path.join(os.path.dirname(f), os.path.basename(dp))
            if os.path.exists(alt):
                dp = alt
            else:
                QMessageBox.information(self, "Zeichnung fehlt",
                                        f"Die Zeichnung wurde nicht gefunden:\n{dp}\nBitte neu auswählen.")
                dp, _ = QFileDialog.getOpenFileName(self, "Zeichnung suchen", os.path.dirname(f), FILE_FILTER)
        pl = st.get("plate", {})
        pp = self.ppanel
        pp._busy = True
        i = pp.plate.findText(pl.get("name", ""))
        if i >= 0:
            pp.plate.setCurrentIndex(i)
        pp.margin.setValue(pl.get("margin", pp.margin.value()))
        pp.gap.setValue(pl.get("gap", pp.gap.value()))
        pp.rot.setChecked(pl.get("rot", True))
        pp.stag.setChecked(pl.get("stag", True))
        pp.parts.setValue(pl.get("parts", 1))
        pp._busy = False
        pp._update_size()
        if dp:
            self.open_path(dp, st.get("project") or {})
        self.cpanel.apply_state(st.get("calc", {}))
        pp.auto.setChecked(pl.get("auto", True))
        if not pl.get("auto", True):
            pp.ppp.setValue(pl.get("ppp", 1))
        self.recalc()
        old = (st.get("result") or {}).get("total_plate")
        if old is not None and self.result and abs(old - self.result.total_plate) > 0.005:
            QMessageBox.information(self, "Hinweis",
                                    f"Gespeicherter Plattenpreis: {fmt(old)} €\n"
                                    f"Neu berechnet: {fmt(self.result.total_plate)} €\n\n"
                                    "Abweichung durch geänderte Parameter/Preise seit dem Speichern.")
        self.status.setText(f"Geladen: {f}")

    def export_report(self):
        if not self.result:
            return
        base = (os.path.splitext(self.project.drawing.path)[0] if self.project
                else os.path.join(self._last_dir(), "Kalkulation"))
        f, _ = QFileDialog.getSaveFileName(self, "PDF speichern", base + "_Kalkulation.pdf", "PDF (*.pdf)")
        if not f:
            return
        c = self.cpanel
        inp, groups = self._calc_input()
        prm = c.current_param()
        ext = self.project.extents() if self.project else None
        w, h = self.ppanel.plate_size()
        header = {
            "Kunde": c.h_customer.text(), "Zeichnungsnummer": c.h_drawing.text(),
            "Dateiname Kunde": c.h_custfile.text(),
            "Material": f"{prm.material} {fmt(prm.thickness, 2)} mm" if prm else "",
            "Material-Lieferant": c.h_supplier.text(),
            "Teilemaße": f"{fmt(ext[2] - ext[0], 2)} × {fmt(ext[3] - ext[1], 2)} mm" if ext else "",
            "Plattenmaße": f"{fmt(w, 0)} × {fmt(h, 0)} mm ({self.ppanel.plate.currentText()})",
            "Maßstab": (f"{scale_label(self.project.scale_factor)}"
                        f"{'' if self.project.scale_confirmed else ' (NICHT bestätigt!)'}") if self.project else "",
            "Besonderes": c.h_notes.text(),
        }
        info = dict(ek=inp.ek_plate, factor=inp.factor, r_cut=inp.rate_cut, r_takt=inp.rate_takt,
                    r_post=inp.rate_post, gas_rate=c.gas_rate.value(), qty=inp.quantity,
                    speed_text=f"{fmt(c.speed.value(), 0)} mm/min (Hauptmaterial)",
                    rounding=c.rounding.currentText())
        warnings = (self.project.warnings() if self.project else []) + self.result.problems
        try:
            export_pdf(f, header=header, info=info, result=self.result, ppp=inp.pieces_per_plate,
                       groups=groups, warnings=warnings, view=self.view)
        except Exception as exc:
            QMessageBox.critical(self, "PDF", f"PDF konnte nicht erstellt werden:\n{exc}")
            return
        self.status.setText(f"PDF gespeichert: {f}")

    def closeEvent(self, e):
        QSettings("Schneiden-Kalkulation", "Schneiden-Kalkulation").setValue("state", self.saveState())
        super().closeEvent(e)
