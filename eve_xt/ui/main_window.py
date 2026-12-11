"""Hauptfenster: Werkzeugpalette links, Zeichnung in der Mitte, Messen/Kalkulation rechts."""
from __future__ import annotations

import json
import os
import threading
import uuid
from typing import List, Optional

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
                               QLabel, QMainWindow, QMenu, QMessageBox, QPushButton, QSizePolicy, QSplitter,
                               QToolBar, QToolButton, QVBoxLayout, QWidget)

from .. import __version__
from ..core import params as P
from ..core.calc import CalcInput, GroupInput, calculate
from ..core.importers import FILE_FILTER, load_drawing
from ..core.nesting import gap_options, nest_parts
from ..core.project import (G_INNER, G_MATERIAL, G_OUTER, G_SKIP, GROUP_COLORS, CutGroup,
                            Project)
from ..core.scale import scale_label
from .canvas import DELETE, PAN, SELECT, CanvasArea, DrawingView
from .dialogs import CalibrateDialog, ParamsDialog, SettingsDialog
from .icons import icon
from .logo import logo_pixmap
from .panels import SidePanel
from .report import export_pdf
from .theme import theme
from .widgets import fmt

APP = "Schneiden-Kalkulation"
EXT = ".grue"
PROJECT_FILTER = f"Schneiden-Kalkulation (*{EXT})"

HELP = """<h3>Schnelles Messen</h3>
<ol>
<li><b>Datei hineinziehen</b> (DXF, CAD, PDF, AI, SVG, EPS, PS) oder Strg+O.</li>
<li>Rechts steht sofort die <b>Schnittlänge gesamt</b> und die Liste <b>gleicher Elemente</b>
(z.B. „12× Kreis Ø 5,000“). Zeile anklicken = diese Elemente werden markiert.</li>
<li><b>Markieren</b> (V): Element anklicken – mit <b>Shift</b> weitere dazu. Die Längen der markierten
Elemente werden addiert. Beim Überfahren mit der Maus stehen Länge, Ø und Radius direkt am Mauszeiger.
<b>Entf</b> löscht die Markierten. Alt+Klick = nur ein Einzelelement statt der ganzen Kontur.</li>
<li><b>Löschen</b> (E, Papierkorb): Der Mauszeiger wird zum Quadrat – was man anklickt, ist sofort weg.
Mit gedrückter Maustaste darüberwischen = alles Überfahrene weg. Alt = nur ein Einzelelement.</li>
<li><b>Rechtsklick</b> auf markierte Elemente: Ist Materialkontur / Außenkontur / Innenkontur,
Nicht schneiden, „Doch schneiden“ für ausgeblendete Flächen und Schrift.</li>
<li><b>Rückgängig</b> und <b>Wiederholen</b>: Schaltflächen oben (oder Strg+Z / Strg+Y).</li>
</ol>
<p><b>Ansicht:</b> Mausrad = Zoom · Mausrad gedrückt halten und ziehen = verschieben ·
F = alles zeigen. Lineale oben/links: Nullpunkt = obere linke Ecke der Zeichnung, Werte in mm.</p>
<p><b>Materialkontur:</b> Ein Rahmen, der genau einem Plattenformat entspricht, wird automatisch als
Material erkannt und nicht geschnitten. Sonst: Rahmen markieren → Rechtsklick → „Ist Materialkontur“ –
dann wird er auch als Plattenmaß verwendet.</p>
<h3>Kalkulation</h3>
<p>Oben rechts auf <b>Kalkulation</b> umschalten: Material und Stärke wählen (Vorschub, Gas, Druck kommen
aus der Parameterliste), Platte wählen – Stück pro Platte wird automatisch berechnet – EK und Faktor
eintragen. Unten steht der Preis pro Stück. Strg+P = PDF-Kalkulationsblatt.</p>
<p><b>Ein- und Auslegen (Taktzeit)</b> = Zeit je Platte: Rohplatte einlegen und nach dem Schneiden samt
aller Teile herausnehmen.<br>
<b>Nachbearbeitung</b> läuft während des Schneidens der nächsten Platte – berechnet wird nur die Zeit,
die länger dauert als das Lasern (abschaltbar).<br>
<b>Einstechzeit</b> = Einstiche × Zeit je Einstich (jede geschlossene Kontur = 1 Einstich).</p>"""


class _Worker:
    """Ein Hintergrund-Thread für Rechnungen. Ein neuer Auftrag ersetzt einen noch nicht
    begonnenen – so rechnet nie Veraltetes, und die Oberfläche bleibt bedienbar."""

    def __init__(self):
        self._cv = threading.Condition()
        self._job = None
        threading.Thread(target=self._loop, daemon=True).start()

    def submit(self, fn):
        with self._cv:
            self._job = fn
            self._cv.notify()

    def _loop(self):
        while True:
            with self._cv:
                while self._job is None:
                    self._cv.wait()
                fn, self._job = self._job, None
            try:
                fn()
            except Exception:
                pass


class MainWindow(QMainWindow):
    _hintReady = Signal(int, object, float)
    _nestReady = Signal(int, object, object)
    def __init__(self):
        super().__init__()
        self.settings = P.load_settings()
        self.params, self.param_errors = P.load_all_params(self.settings)
        self.project: Optional[Project] = None
        self.result = None
        self.project_file: Optional[str] = None
        self.undo_stack: List[dict] = []
        self.redo_stack: List[dict] = []
        self.setWindowTitle(APP)
        self.resize(1500, 920)
        self.setAcceptDrops(True)

        # Mitte: Hinweisleiste + Zeichnung
        self.view = DrawingView()
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(12, 6, 8, 6)
        self.banner_text = QLabel()
        self.banner_text.setWordWrap(True)
        self.banner_ok = QPushButton("Maßstab stimmt")
        self.banner_ok.setObjectName("primary")
        self.banner_cal = QPushButton("Kalibrieren …")
        bl.addWidget(self.banner_text, 1)
        bl.addWidget(self.banner_ok)
        bl.addWidget(self.banner_cal)
        self.banner.setVisible(False)
        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self.banner)
        self.canvas = CanvasArea(self.view)
        cl.addWidget(self.canvas, 1)

        self.side = SidePanel(self.settings)
        self.side.setMinimumWidth(360)
        self.measure = self.side.measure
        self.calc = self.side.calc
        split = QSplitter(Qt.Horizontal)
        split.addWidget(center)
        split.addWidget(self.side)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        split.setSizes([1060, 430])
        split.setChildrenCollapsible(False)
        self.split = split
        self.setCentralWidget(split)

        self.status = QLabel("Bereit.")
        self.statusBar().addWidget(self.status, 1)
        self.coords = QLabel("")
        self.coords.setMinimumWidth(190)
        self.statusBar().addPermanentWidget(self.coords)

        self._build_toolbars()
        self.nest_timer = QTimer(self)
        self.nest_timer.setSingleShot(True)
        self.nest_timer.setInterval(250)
        self.nest_timer.timeout.connect(self._run_nest)

        # Signale
        self._hint_gen = 0
        self._worker = _Worker()
        self._nest_cache: dict = {}
        self._hint_cache: dict = {}
        self._hintReady.connect(self._show_hint)
        self._nestReady.connect(self._nest_done)
        self._restoring = False
        self._calc_base: dict = {}
        self.calc_timer = QTimer(self)               # Eingaben in der Kalkulation fürs Rückgängig
        self.calc_timer.setSingleShot(True)
        self.calc_timer.setInterval(800)
        self.calc_timer.timeout.connect(self._flush_calc)
        v = self.view
        v.fileDropped.connect(self.open_path)
        v.selectionChanged.connect(self._selection_changed)
        v.hoverChanged.connect(self._hover)
        v.deleteRequested.connect(self.delete_ids)
        v.labelsDeleteRequested.connect(lambda ks: self.delete_ids(set(), ks))
        v.assignRequested.connect(self._assign)
        v.newGroupRequested.connect(self._new_group)
        v.forceRequested.connect(self._force)
        v.mouseMoved.connect(self._mouse_coords)
        m = self.measure
        m.selectContours.connect(self._select_contours)
        m.selectAll.connect(v.select_all)
        m.deleteSelection.connect(lambda: self.delete_ids(set(v.selected), set(v.sel_labels)))
        m.scaleChanged.connect(self._scale_changed)
        m.calibrateRequested.connect(self._calibrate)
        m.optionsChanged.connect(self._options_changed)
        c = self.calc
        c.changed.connect(self.recalc)
        c.nestChanged.connect(self.nest_timer.start)
        c.changed.connect(self._calc_edited)
        c.nestChanged.connect(self._calc_edited)
        c.groupsChanged.connect(self._groups_changed)
        self.banner_ok.clicked.connect(self._confirm_scale)
        self.banner_cal.clicked.connect(self._calibrate)
        theme.changed.connect(self._theme_changed)

        c.set_params(self.params)
        c.set_project(None)
        self.recalc()
        qs = QSettings(APP, APP)
        if qs.value("geometry"):
            self.restoreGeometry(qs.value("geometry"))
        if qs.value("split"):
            self.split.restoreState(qs.value("split"))
        self._theme_changed()
        self._calc_base = self.calc.state()
        self._update_undo()
        if self.param_errors:
            QTimer.singleShot(300, lambda: QMessageBox.warning(
                self, "Schneidparameter", "\n".join(self.param_errors)))

    # ------------------------------------------------------------ Werkzeuge
    def _build_toolbars(self):
        # oben: Datei & Programm
        top = QToolBar("Datei")
        top.setObjectName("top")
        top.setMovable(False)
        top.setIconSize(QSize(20, 20))
        top.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(Qt.TopToolBarArea, top)
        self.icon_actions = []
        self.logo = QLabel()                         # dezent oben links, aus dem Datenordner
        self.logo.setContentsMargins(6, 0, 12, 0)
        self.logo.setToolTip("Logo ändern: Darstellung → Logo wählen …")
        top.addWidget(self.logo)

        def act(bar, ico, text, slot, key=None, tip=None, checkable=False):
            a = QAction(text, self)
            if key:
                a.setShortcut(QKeySequence(key))
                a.setShortcutContext(Qt.WindowShortcut)
            a.setToolTip(f"{tip or text}" + (f"  ({QKeySequence(key).toString(QKeySequence.NativeText)})"
                                              if key else ""))
            a.setCheckable(checkable)
            if slot:
                a.triggered.connect(slot)
            bar.addAction(a)
            self.icon_actions.append((a, ico))
            return a

        act(top, "open", "Öffnen", self.open_dialog, "Ctrl+O", "Zeichnung öffnen")
        act(top, "save", "Speichern", self.save_project, "Ctrl+S", "Kalkulation speichern")
        act(top, "load", "Laden", self.load_project, "Ctrl+L", "Kalkulation laden")
        act(top, "pdf", "PDF", self.export_report, "Ctrl+P", "PDF-Kalkulationsblatt erstellen")
        top.addSeparator()
        self.t_undo = act(top, "undo", "Rückgängig", self.undo, None, "Rückgängig (Strg+Z)")
        self.t_redo = act(top, "redo", "Wiederholen", self.redo, None, "Wiederholen (Strg+Y)")
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        top.addWidget(spacer)
        self.theme_btn = QToolButton()
        self.theme_btn.setText("Darstellung")
        self.theme_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.theme_btn.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self.theme_btn)
        self.theme_group = QActionGroup(self)
        for label, key in (("wie Windows", "system"), ("Hell", "light"), ("Dunkel", "dark")):
            a = menu.addAction(label)
            a.setCheckable(True)
            a.setData(key)
            a.setChecked(self.settings.theme == key)
            self.theme_group.addAction(a)
            a.triggered.connect(lambda _=False, k=key: self.set_theme(k))
        menu.addSeparator()
        menu.addAction("Logo wählen …").triggered.connect(self.choose_logo)
        self.logo_remove = menu.addAction("Logo entfernen")
        self.logo_remove.triggered.connect(self.remove_logo)
        self.theme_btn.setMenu(menu)
        top.addWidget(self.theme_btn)
        act(top, "params", "Schneidparameter", self.edit_params)
        act(top, "settings", "Einstellungen", self.edit_settings)
        act(top, "help", "Hilfe", self.show_help, "F1")

        # links: Werkzeugpalette
        pal = QToolBar("Werkzeuge")
        pal.setObjectName("palette")
        pal.setMovable(False)
        pal.setOrientation(Qt.Vertical)
        pal.setIconSize(QSize(26, 26))
        pal.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.addToolBar(Qt.LeftToolBarArea, pal)
        self.tools = QActionGroup(self)
        self.a_select = act(pal, "select", "Markieren", lambda: self.set_tool(SELECT), "V",
                            "Markieren – Klick, Shift+Klick für mehrere, Entf löscht", True)
        self.a_delete = act(pal, "delete", "Löschen", lambda: self.set_tool(DELETE), "E",
                            "Löschen – angeklickte Elemente sind weg", True)
        self.a_pan = act(pal, "pan", "Verschieben", lambda: self.set_tool(PAN), "H",
                         "Verschieben (geht auch immer mit gedrücktem Mausrad)", True)
        for a in (self.a_select, self.a_delete, self.a_pan):
            self.tools.addAction(a)
        self.a_select.setChecked(True)
        pal.addSeparator()
        self.a_undo = act(pal, "undo", "Rückgängig", self.undo, "Ctrl+Z")
        self.a_redo = act(pal, "redo", "Wiederholen", self.redo, "Ctrl+Y")
        redo2 = QAction(self)
        redo2.setShortcut(QKeySequence("Ctrl+Shift+Z"))
        redo2.triggered.connect(self.redo)
        self.addAction(redo2)
        pal.addSeparator()
        act(pal, "fit", "Alles zeigen", self.view.fit, "F")
        sel_all = QAction(self)
        sel_all.setShortcut(QKeySequence("Ctrl+A"))
        sel_all.triggered.connect(self.view.select_all)
        self.addAction(sel_all)

    def set_tool(self, tool: str):
        self.view.set_tool(tool)
        {SELECT: self.a_select, DELETE: self.a_delete, PAN: self.a_pan}[tool].setChecked(True)
        self.status.setText({SELECT: "Markieren: Klick = Kontur · Shift+Klick = mehrere · Alt+Klick = "
                                     "Einzelelement · Rahmen ziehen · Entf = löschen",
                             DELETE: "Löschen (Radiergummi): Klick = sofort weg · gedrückt halten und "
                                     "darüberwischen = alles Überfahrene weg · Alt = nur Einzelelement",
                             PAN: "Verschieben: ziehen mit linker Maustaste · Mausrad = Zoom"}[tool])
        self.view.setFocus()

    # ------------------------------------------------------------ Theme
    def set_theme(self, mode: str):
        self.settings.theme = mode
        try:
            P.save_settings(self.settings)
        except OSError:
            pass
        theme.apply(QApplication.instance(), mode)

    def choose_logo(self):
        """PNG auswählen; wird als „logo.png“ in den Datenordner kopiert (bleibt lokal)."""
        fn, _ = QFileDialog.getOpenFileName(self, "Logo wählen", "", "Bilder (*.png *.jpg *.jpeg *.bmp)")
        if not fn:
            return
        from PySide6.QtGui import QImage
        img = QImage(fn)
        if img.isNull():
            QMessageBox.warning(self, "Logo", "Die Datei konnte nicht als Bild gelesen werden.")
            return
        target = os.path.join(P.data_dir(), "logo.png")
        if not img.save(target, "PNG"):
            QMessageBox.warning(self, "Logo", f"Konnte nicht speichern:\n{target}")
            return
        self._theme_changed()

    def remove_logo(self):
        from .logo import logo_path
        p = logo_path()
        if p:
            try:
                os.remove(p)
            except OSError as e:
                QMessageBox.warning(self, "Logo", f"Konnte nicht entfernen:\n{e}")
        self._theme_changed()

    def _theme_changed(self):
        pm = logo_pixmap(26, theme.c["window"], theme.c["text"])
        self.logo.setVisible(pm is not None)
        if hasattr(self, "logo_remove"):
            self.logo_remove.setEnabled(pm is not None)
        if pm is not None:
            self.logo.setPixmap(pm)
        col = theme.c["text"]
        for a, ico in self.icon_actions:
            a.setIcon(icon(ico, col))
        self.theme_btn.setIcon(icon("theme", col))
        for a in self.theme_group.actions():
            a.setChecked(a.data() == theme.mode)
        self.view.apply_theme()
        self.canvas.apply_theme()
        self.measure.refresh()
        self.calc.rebuild_groups()
        self.calc._notes()
        self.calc.preview.update()
        if self.result:
            self.side.result.set_result(self.result, self.calc.pieces_per_plate(), self.calc.qty.value())

    def show_help(self):
        m = QMessageBox(QMessageBox.NoIcon, "Hilfe", HELP, QMessageBox.NoButton, self)
        m.addButton("Schließen", QMessageBox.AcceptRole)
        m.exec()

    # ------------------------------------------------------------ Laden
    def open_dialog(self):
        f, _ = QFileDialog.getOpenFileName(self, "Zeichnung öffnen", self._last_dir(), FILE_FILTER)
        if f:
            self.open_path(f)

    def _last_dir(self) -> str:
        return QSettings(APP, APP).value("last_dir", os.path.expanduser("~"))

    def dragEnterEvent(self, e):
        self.view.dragEnterEvent(e)

    def dropEvent(self, e):
        self.view.dropEvent(e)

    def open_path(self, path: str, project_state: Optional[dict] = None) -> bool:
        if path.lower().endswith(EXT):
            return self.load_project(path)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            d = load_drawing(path)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Datei kann nicht geöffnet werden", str(exc))
            return False
        try:
            p = Project(d, snap_tol=self.settings.snap_tol)
            p.plate_sizes = [(pf.width, pf.height) for pf in self.settings.plate_formats]
            p.analyze()
            if project_state:
                p.apply_dict(project_state)
                p.analyze()
            self.project = p
            if project_state is None:
                self.project_file = None
            self.undo_stack.clear()
            self.redo_stack.clear()
            self._update_undo()
            QSettings(APP, APP).setValue("last_dir", os.path.dirname(path))
            self.view.set_project(p)
            self.measure.set_project(p)
            self.calc.set_project(p)
            if not project_state and not self.calc.h_custfile.text():
                self.calc.h_custfile.setText(os.path.basename(path))
            self.setWindowTitle(f"{os.path.basename(path)} – {APP}")
            self._update_banner()
            self._material_plate()
            self._run_nest(sync=True)
            self._calc_base = self.calc.state()
            self.set_tool(SELECT)
            self.status.setText(f"Geladen: {path}")
        finally:
            QApplication.restoreOverrideCursor()
        return True

    # ------------------------------------------------------------ Rückgängig / Wiederholen
    # Rückgängig gilt für alles: Zeichnung (Löschen, Zuordnungen) und Kalkulation (Eingaben,
    # Platte, Abstände …). Eingaben in der Kalkulation werden nach kurzer Pause als ein Schritt
    # gemerkt.
    @staticmethod
    def _calc_key(st: dict) -> str:
        st = json.loads(json.dumps(st, default=str))
        if st.get("plate", {}).get("auto"):
            st["plate"].pop("ppp", None)            # ergibt sich aus der Anordnung
        return json.dumps(st, sort_keys=True, default=str)

    def _snapshot(self) -> dict:
        snap = dict(calc=self._calc_base)
        p = self.project
        if p:
            snap.update(deleted=set(p.deleted), deleted_labels=set(p.deleted_labels), forced=set(p.forced), assignment=dict(p.assignment),
                        groups=[CutGroup(**vars(g)) for g in p.groups])
        return snap

    def _calc_edited(self, *_):
        if not self._restoring:
            self.calc_timer.start()

    def _flush_calc(self):
        """Offene Änderung in der Kalkulation als Rückgängig-Schritt ablegen."""
        if self._restoring:
            return
        self.calc_timer.stop()
        cur = self.calc.state()
        if self._calc_key(cur) != self._calc_key(self._calc_base):
            self.undo_stack.append(self._snapshot())     # enthält noch den alten Stand
            del self.undo_stack[:-200]
            self.redo_stack.clear()
            self._calc_base = cur
            self._update_undo()

    def _push_undo(self):
        self._flush_calc()
        self.undo_stack.append(self._snapshot())
        del self.undo_stack[:-200]
        self.redo_stack.clear()
        self._update_undo()

    def _restore(self, snap: dict):
        self._restoring = True
        try:
            p = self.project
            if p and "deleted" in snap:
                p.deleted = set(snap["deleted"])
                p.deleted_labels = set(snap.get("deleted_labels", ()))
                self.view.sel_labels = set()
                p.forced = set(snap.get("forced", ()))
                p.assignment = dict(snap["assignment"])
                p.groups = snap["groups"]
                self.view.selected = set()
                self._reanalyze()
                self.calc.rebuild_groups()
            cs = snap.get("calc")
            if cs and self._calc_key(cs) != self._calc_key(self.calc.state()):
                self.calc.apply_state(cs)
                self.recalc()
            self._calc_base = self.calc.state()
        finally:
            self.calc_timer.stop()
            self._restoring = False

    def undo(self):
        self._flush_calc()
        if not self.undo_stack:
            return
        self.redo_stack.append(self._snapshot())
        self._restore(self.undo_stack.pop())
        self._update_undo()
        self.status.setText("Rückgängig gemacht.")

    def redo(self):
        self._flush_calc()
        if not self.redo_stack:
            return
        self.undo_stack.append(self._snapshot())
        self._restore(self.redo_stack.pop())
        self._update_undo()
        self.status.setText("Wiederhergestellt.")

    def _update_undo(self):
        for a in (self.a_undo, self.t_undo):
            a.setEnabled(bool(self.undo_stack))
        for a in (self.a_redo, self.t_redo):
            a.setEnabled(bool(self.redo_stack))

    def delete_ids(self, ids, labels=()):
        p = self.project
        if not p:
            return
        ids = set(ids or ()) - p.deleted
        labels = set(labels or ()) - p.deleted_labels
        if not ids and not labels:
            return
        self._push_undo()
        msg = []
        if ids:
            L = p.length_of(ids)
            p.deleted |= ids
            self.view.selected -= ids
            msg.append(f"{len(ids)} Element(e) gelöscht ({fmt(L, 3)} mm)")
        if labels:
            p.deleted_labels |= labels
            self.view.sel_labels -= labels
            msg.append(f"{len(labels)} Beschriftung(en) entfernt")
        self._reanalyze()
        self.status.setText(" · ".join(msg) + " – Strg+Z macht es rückgängig.")

    # ------------------------------------------------------------ Änderungen
    def _reanalyze(self):
        if not self.project:
            return
        self.project.analyze()
        self.view.selected &= set(self.project.active) | set(self.project.ignored)
        self.view.refresh_styles()
        self.measure.refresh()
        self.calc.update_group_stats()
        self._selection_changed()
        self._material_plate()
        self.canvas.top.update()
        self.canvas.left.update()
        self.nest_timer.start()

    def _options_changed(self):
        self._reanalyze()

    def _scale_changed(self):
        self.measure.refresh()
        self.calc.update_group_stats()
        self._selection_changed()
        self._update_banner()
        self.nest_timer.start()

    def _confirm_scale(self):
        if self.project:
            self.project.scale_confirmed = True
            self._scale_changed()

    def _update_banner(self):
        p = self.project
        if not p or p.scale_confirmed:
            self.banner.setVisible(False)
            return
        ext = p.extents()
        dims = f"{fmt(ext[2] - ext[0], 3)} × {fmt(ext[3] - ext[1], 3)} mm" if ext else "–"
        self.banner_text.setText(f"<b>Maßstab prüfen:</b> Bei dieser Datei ist die Größe nicht sicher. "
                                 f"Ist das Teil wirklich <b>{dims}</b> groß?")
        self.banner.setVisible(True)

    def _groups_changed(self):
        self.view.refresh_styles()
        self.calc.update_group_stats()
        self.measure.refresh()
        self.nest_timer.start()

    def _assign(self, gid: str):
        p = self.project
        sel = set(self.view.selected) & set(p.active) if p else set()
        if not p or not sel:
            return
        self._push_undo()
        if not gid:
            for i in sel:
                p.assignment.pop(i, None)
            self.status.setText("Automatische Erkennung wiederhergestellt.")
        else:
            p.assign(sel, gid)
            g = p.group(gid)
            self.status.setText(f"{len(sel)} Element(e) → „{g.name}“")
        p.assign_roles()
        self._groups_changed()
        self._material_plate()
        if gid and gid not in (G_OUTER, G_INNER, G_SKIP, G_MATERIAL):
            self.side.set_page(1)
            self.calc.set_advanced(True)
            self.calc.mode_group.button(1).setChecked(True)
            self.calc.sec_groups.btn.setChecked(True)

    def _force(self, ids):
        p = self.project
        if not p or not ids:
            return
        self._push_undo()
        p.forced |= set(ids)
        self._reanalyze()
        self.status.setText(f"{len(ids)} ausgeblendete(s) Element(e) werden jetzt geschnitten – "
                            "Strg+Z macht es rückgängig.")

    def _mouse_coords(self, sp):
        p = self.project
        ext = p.view_extents() if p else None
        if sp is None or not ext:
            self.coords.setText("")
            return
        f = p.scale_factor
        self.coords.setText(f"X {fmt((sp.x() - ext[0]) * f, 3)}   Y {fmt((ext[3] - sp.y()) * f, 3)} mm")

    def _material_plate(self):
        p = self.project
        self.calc.set_material_plate(p.material_size if p else None)

    def _new_group(self):
        if not self.project:
            return
        n = len(self.project.groups)
        dlg = QInputDialog(self)
        dlg.setWindowTitle("Neuer Schnittbereich")
        dlg.setLabelText("Name des Bereichs (z.B. „Gravur“ oder „Innen langsam“):")
        dlg.setTextValue(f"Bereich {n - 2}")
        dlg.setOkButtonText("Anlegen")
        dlg.setCancelButtonText("Abbrechen")
        if not dlg.exec() or not dlg.textValue().strip():
            return
        self._push_undo()
        g = CutGroup(uuid.uuid4().hex[:8], dlg.textValue().strip(), GROUP_COLORS[(n - 3) % len(GROUP_COLORS)])
        self.project.groups.append(g)
        if self.view.selected:
            self.project.assign(self.view.selected, g.id)
        self.calc.rebuild_groups()
        self._groups_changed()
        self.side.set_page(1)
        self.calc.set_advanced(True)
        self.calc.mode_group.button(1).setChecked(True)
        self.calc.sec_groups.btn.setChecked(True)

    def _select_contours(self, cids):
        p = self.project
        if not p:
            return
        ids = set()
        for ci in cids:
            if 0 <= ci < len(p.contours):
                ids |= set(p.contours[ci].segment_ids)
        self.view.select_ids(ids)

    def _selection_changed(self):
        self.measure.show_selection(self.view.selected, len(self.view.sel_labels))

    def _hover(self, i: int):
        p = self.project
        if not p or i < 0:
            return
        s = p.drawing.segments[i]
        g = p.group(p.group_of(i))
        self.status.setText(f"Layer „{s.layer}“ · Bereich „{g.name if g else '–'}“")

    def _calibrate(self):
        p = self.project
        if not p:
            return
        sel = self.view.selected
        if not sel:
            m = QMessageBox(QMessageBox.Information, "Kalibrieren",
                            "Bitte zuerst ein Element mit bekanntem Maß markieren – am einfachsten "
                            "einen Kreis, oder mit Alt+Klick eine einzelne bemaßte Linie.",
                            QMessageBox.NoButton, self)
            m.addButton("OK", QMessageBox.AcceptRole)
            m.exec()
            return
        raw = sum(p.drawing.segments[i].length() for i in sel)
        diameter = None
        if len(sel) == 1:
            s = p.drawing.segments[next(iter(sel))]
            if getattr(s, "is_circle", False):
                diameter = 2 * s.radius
        dlg = CalibrateDialog(raw, self, diameter)
        if dlg.exec() and dlg.factor:
            self.measure.set_scale(dlg.factor)
            self.status.setText(f"Maßstab kalibriert: {scale_label(dlg.factor)} (Faktor {fmt(dlg.factor, 6)})")

    # ------------------------------------------------------------ Nesting & Kalkulation
    def _run_nest(self, sync: bool = False):
        """Anordnung auf der Platte. Läuft im Hintergrund (Ergebnisse werden gemerkt), damit
        die Oberfläche nie wartet; sync=True nur beim Öffnen/Laden."""
        p = self.project
        c = self.calc
        self._hint_gen += 1
        if not p:
            self.recalc()
            return
        c.set_parts(p.parts_in_drawing)
        parts = [g.simplify(0.01, preserve_topology=True) for g in p.parts()]
        if not parts:
            c.set_nest(None)
            self.recalc()
            return
        pw, ph = c.plate_size()
        margin, gap = c.margin.value(), c.gap.value()
        kw = dict(rotations=(0.0, 90.0) if c.rot.isChecked() else (0.0,),
                  offsets=(0.5, 0.25, 1 / 3, 2 / 3, 0.75) if c.stag.isChecked() else ())
        key = (tuple(g.wkb for g in parts), round(pw, 6), round(ph, 6), round(margin, 6), round(gap, 6),
               c.rot.isChecked(), c.stag.isChecked())
        job = dict(key=key, parts=parts, pw=pw, ph=ph, margin=margin, gap=gap, kw=kw)
        gen = self._hint_gen
        if key in self._nest_cache:
            self._nest_done(gen, job, self._nest_cache[key])
        elif sync:
            self._nest_done(gen, job, nest_parts(parts, pw, ph, margin, gap, **kw))
        else:
            c.nest_info.setText("Anordnung wird berechnet …")
            self._worker.submit(lambda: self._nestReady.emit(
                gen, job, nest_parts(parts, pw, ph, margin, gap, **kw)))

    def _nest_done(self, gen, job, res):
        cache = self._nest_cache
        cache[job["key"]] = res
        while len(cache) > 40:
            cache.pop(next(iter(cache)))
        if gen != self._hint_gen:
            return                                   # inzwischen geändert
        self.calc.set_nest(res)
        self.recalc()
        # Abstand dynamisch: Stückzahlen für andere Abstände im Hintergrund ausrechnen und zur
        # Auswahl anbieten (auch die größeren, damit man zurückwechseln kann)
        if not res.count:
            return
        top = max(job["gap"], self.settings.gap, 1.0)
        gaps = [k * 0.5 for k in range(2, int(round(top * 2)) + 1)]
        gaps.append(job["gap"])
        hkey = (job["key"][0], job["key"][1], job["key"][2], job["key"][3], job["key"][5],
                job["key"][6], tuple(sorted(set(gaps))))
        if hkey in self._hint_cache:
            self.calc.show_gap_options(self._hint_cache[hkey], job["gap"], res.pieces)
            return
        def work():
            try:
                opts = gap_options(job["parts"], job["pw"], job["ph"], job["margin"], gaps,
                                   stop=lambda: gen != self._hint_gen, **job["kw"])
            except InterruptedError:
                return
            except Exception:
                opts = []
            self._hint_cache[hkey] = opts
            while len(self._hint_cache) > 40:
                self._hint_cache.pop(next(iter(self._hint_cache)))
            self._hintReady.emit(gen, opts, job["gap"])
        self._worker.submit(work)

    def _show_hint(self, gen, opts, gap):
        if gen == self._hint_gen:
            self.calc.show_gap_options(opts, gap, self.calc.nest_count)

    def _param(self, pid):
        return next((x for x in self.params if x.id == pid), None)

    def _group_inputs(self):
        c = self.calc
        p = self.project
        main_param = c.current_param()
        main = dict(speed=c.speed.value(), gas=main_param.gas if main_param else "",
                    gas_rate=c.gas_rate.value(), pierce=c.pierce.value(),
                    label=(f"{main_param.material} {fmt(main_param.thickness, 3)} mm · "
                           f"{fmt(c.speed.value(), 0)} mm/min · {main_param.gas}") if main_param else "–")
        if not p:
            return [GroupInput("Manuell", c.man_len.value(), c.man_pierces.value(), main["speed"],
                               main["gas"], main["gas_rate"], main["pierce"])], [
                dict(name="Manuell", param=main["label"], length=c.man_len.value(),
                     pierces=c.man_pierces.value())]
        parts = max(c.parts.value(), 1)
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
                label = f"{prm.material} {fmt(prm.thickness, 3)} mm · {fmt(speed, 0)} mm/min · {gas}"
            else:
                speed, gas, rate, pierce, label = (main["speed"], main["gas"], main["gas_rate"],
                                                   main["pierce"], main["label"])
            if g.speed_override:
                speed = g.speed_override
                label += f" (Vorschub von Hand {fmt(speed, 0)})"
            gins.append(GroupInput(g.name, st.length / parts, st.pierces / parts, speed, gas, rate, pierce))
            info.append(dict(name=g.name, param=label, length=st.length / parts, pierces=st.pierces / parts))
        return gins, info

    def _calc_input(self):
        c = self.calc
        groups, info = self._group_inputs()
        inp = CalcInput(
            ek_plate=c.ek.value(), factor=c.factor.value(),
            pieces_per_plate=c.pieces_per_plate(), groups=groups,
            takt_per_plate=c.takt.value(), post_per_piece=c.post_piece.value(),
            post_parallel=c.post_par.isChecked(), rate_cut=c.r_cut.value(),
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
        self.calc.show_result(r, inp.pieces_per_plate)
        self.side.result.set_result(r, inp.pieces_per_plate, inp.quantity)

    # ------------------------------------------------------------ Dialoge
    def edit_settings(self):
        old = P.Settings(**{k: v for k, v in vars(self.settings).items()})
        old.gas_rates = dict(self.settings.gas_rates)
        old.plate_formats = list(self.settings.plate_formats)
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.calc.apply_settings(old, self.settings)
            if self.settings.theme != old.theme or self.settings.font_pt != old.font_pt:
                theme.apply(QApplication.instance(), self.settings.theme, self.settings.font_pt)
            if self.project:
                self.project.plate_sizes = [(pf.width, pf.height) for pf in self.settings.plate_formats]
            if self.project:
                self.project.snap_tol = self.settings.snap_tol
                self._reanalyze()
            self.recalc()
            self.status.setText("Einstellungen gespeichert und in die Kalkulation übernommen.")

    def edit_params(self):
        dlg = ParamsDialog(self.settings, self)
        if dlg.exec():
            self.params, errs = P.load_all_params(self.settings)
            self.calc.set_params(self.params)
            self.recalc()

    # ------------------------------------------------------------ Speichern / Bericht
    def _state(self) -> dict:
        return dict(
            version=2, app=__version__,
            drawing_path=self.project.drawing.path if self.project else None,
            project=self.project.to_dict() if self.project else None,
            calc=self.calc.state(),
            result=dict(total_plate=self.result.total_plate, price_piece=self.result.price_piece,
                        job_total=self.result.job_total) if self.result else None,
        )

    def save_project(self):
        start = self.project_file or (os.path.splitext(self.project.drawing.path)[0] + EXT
                                      if self.project else os.path.join(self._last_dir(), "Kalkulation" + EXT))
        f, _ = QFileDialog.getSaveFileName(self, "Kalkulation speichern", start, PROJECT_FILTER)
        if not f:
            return
        if not f.lower().endswith(EXT):
            f += EXT
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(self._state(), fh, ensure_ascii=False, indent=1)
        self.project_file = f
        self.status.setText(f"Gespeichert: {f}")

    def load_project(self, f: Optional[str] = None) -> bool:
        if not f:
            f, _ = QFileDialog.getOpenFileName(self, "Kalkulation laden", self._last_dir(), PROJECT_FILTER)
        if not f:
            return False
        try:
            with open(f, encoding="utf-8") as fh:
                st = json.load(fh)
        except Exception as exc:
            QMessageBox.critical(self, "Kalkulation laden", f"Datei kann nicht gelesen werden:\n{exc}")
            return False
        self.project_file = f
        dp = st.get("drawing_path")
        if dp and not os.path.exists(dp):
            alt = os.path.join(os.path.dirname(f), os.path.basename(dp))
            if os.path.exists(alt):
                dp = alt
            else:
                m = QMessageBox(QMessageBox.Information, "Zeichnung fehlt",
                                f"Die Zeichnung wurde nicht gefunden:\n{dp}\n\nBitte neu auswählen.",
                                QMessageBox.NoButton, self)
                m.addButton("OK", QMessageBox.AcceptRole)
                m.exec()
                dp, _ = QFileDialog.getOpenFileName(self, "Zeichnung suchen", os.path.dirname(f), FILE_FILTER)
        if dp:
            self.open_path(dp, st.get("project") or {})
        self._restoring = True
        self.calc.apply_state(st.get("calc", {}))
        self._run_nest(sync=True)
        self.calc_timer.stop()
        self._restoring = False
        self._calc_base = self.calc.state()
        self.undo_stack.clear()
        self.redo_stack.clear()
        self._update_undo()
        old = (st.get("result") or {}).get("total_plate")
        if old is not None and self.result and abs(old - self.result.total_plate) > 0.005:
            m = QMessageBox(QMessageBox.Information, "Hinweis",
                            f"Gespeicherter Plattenpreis: {fmt(old)} €\n"
                            f"Neu berechnet: {fmt(self.result.total_plate)} €\n\n"
                            "Abweichung durch geänderte Parameter oder Preise seit dem Speichern.",
                            QMessageBox.NoButton, self)
            m.addButton("OK", QMessageBox.AcceptRole)
            m.exec()
        self.side.set_page(1)
        self.status.setText(f"Geladen: {f}")
        return True

    def export_report(self):
        if not self.result:
            return
        base = (os.path.splitext(self.project.drawing.path)[0] if self.project
                else os.path.join(self._last_dir(), "Kalkulation"))
        f, _ = QFileDialog.getSaveFileName(self, "PDF speichern", base + "_Kalkulation.pdf", "PDF (*.pdf)")
        if not f:
            return
        c = self.calc
        inp, groups = self._calc_input()
        prm = c.current_param()
        ext = self.project.extents() if self.project else None
        w, h = c.plate_size()
        header = {
            "Kunde": c.h_customer.text(), "Zeichnungsnummer": c.h_drawing.text(),
            "Dateiname Kunde": c.h_custfile.text(),
            "Material": f"{prm.material} {fmt(prm.thickness, 3)} mm" if prm else "",
            "Material-Lieferant": c.h_supplier.text(),
            "Teilemaße": f"{fmt(ext[2] - ext[0], 3)} × {fmt(ext[3] - ext[1], 3)} mm" if ext else "",
            "Plattenmaße": f"{fmt(w, 3)} × {fmt(h, 3)} mm",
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
        qs = QSettings(APP, APP)
        qs.setValue("geometry", self.saveGeometry())
        qs.setValue("split", self.split.saveState())
        super().closeEvent(e)
