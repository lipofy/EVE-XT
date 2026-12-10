"""Programmstart."""
from __future__ import annotations

import sys


def selftest() -> int:
    """Prüft im fertigen Paket, dass alle Module und Daten vorhanden sind."""
    import os
    import traceback
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    log = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "selbsttest.log")
    try:
        import tempfile
        os.environ["EVE_XT_DATA"] = tempfile.mkdtemp()
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
        from .core.calc import CalcInput, GroupInput, calculate
        r = calculate(CalcInput(10, 1.3, 54, [GroupInput("x", 86.0, 2, 500)], takt_per_plate=540,
                                post_per_piece=10, post_parallel=False))
        assert r.total_plate == 62.43, r.total_plate
        setup_app(app)
        from .ui.main_window import MainWindow
        w = MainWindow()
        base = os.path.dirname(os.path.abspath(sys.argv[0]))
        ex = os.path.join(base, "beispiele", "ronde_d25_bohrung_2_5.dxf")
        if os.path.exists(ex):
            assert w.open_path(ex)
            assert w.calc.pieces_per_plate() > 0
            assert w.project.contours
        from .core.importers.pdf_import import load_pdf  # noqa: F401  (pdfminer-Daten)
        from .core.importers import load_drawing
        from .core.importers.eps_import import find_ghostscript
        tmpd = tempfile.mkdtemp()
        corel = os.path.join(tmpd, "corel.eps")
        with open(corel, "wb") as fh:
            fh.write(b"%!PS-Adobe-3.0 EPSF-3.0\n%%Creator: CorelDRAW\n%%EndSetup\n"
                     b"0 0 m\n72 0 L\n72 72 L\n0 72 L\n@c\nS\n")
        assert len(load_drawing(corel).segments) == 4
        gs = find_ghostscript()
        report = [f"Ghostscript: {gs or 'nicht gefunden'}"]
        if gs and os.path.basename(os.path.dirname(os.path.dirname(gs))) == "ghostscript":
            other = os.path.join(tmpd, "fremd.eps")
            with open(other, "wb") as fh:
                fh.write(b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 100 100\n"
                         b"newpath 10 10 moveto 90 10 lineto 90 90 lineto closepath stroke\nshowpage\n")
            assert load_drawing(other).segments, "Ghostscript-Umwandlung fehlgeschlagen"
            report.append("Ghostscript-Umwandlung OK")
        w.close()
        with open(log, "w", encoding="utf-8") as fh:
            fh.write("OK\n" + "\n".join(report) + "\n")
        return 0
    except Exception:
        with open(log, "w", encoding="utf-8") as fh:
            fh.write(traceback.format_exc())
        return 1


def _make_wheel_guard():
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox

    class WheelGuard(QObject):
        """Mausrad verstellt Zahlenfelder/Auswahllisten nur, wenn man hineingeklickt hat –
        sonst wird die umgebende Leiste gescrollt (schützt vor versehentlichen Preisänderungen)."""

        def eventFilter(self, obj, ev):
            if ev.type() != QEvent.Wheel:
                return False
            w = obj
            while w is not None and not isinstance(w, (QAbstractSpinBox, QComboBox)):
                w = w.parentWidget() if hasattr(w, "parentWidget") else None
            if w is None or w.hasFocus():
                return False
            p = w.parentWidget()
            while p is not None and not isinstance(p, QAbstractScrollArea):
                p = p.parentWidget()
            if p is not None:
                QApplication.sendEvent(p.verticalScrollBar(), ev)
            return True

    return WheelGuard


def _WheelGuard(parent):
    return _make_wheel_guard()(parent)


def setup_app(app) -> None:
    """Deutsch, Fusion-Stil, Hell-/Dunkelmodus."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

    QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
    app.setApplicationName("Schneiden-Kalkulation")
    app.setOrganizationName("Schneiden-Kalkulation")
    app.setStyle("Fusion")
    # Qt-eigene Texte (Datei-Dialoge, Kontextmenüs in Eingabefeldern …) auf Deutsch
    app._translators = []
    import os
    paths = [QLibraryInfo.path(QLibraryInfo.TranslationsPath)]
    if getattr(sys, "_MEIPASS", None):
        paths.insert(0, os.path.join(sys._MEIPASS, "translations"))
    for name in ("qtbase_de", "qt_de"):
        for path in paths:
            t = QTranslator(app)
            if t.load(name, path):
                app.installTranslator(t)
                app._translators.append(t)
                break
    app._wheel_guard = _WheelGuard(app)
    app.installEventFilter(app._wheel_guard)
    from .core.params import load_settings
    from .ui.theme import theme
    try:
        st = load_settings()
        mode, font_pt = st.theme, st.font_pt
    except Exception:
        mode, font_pt = "system", 10.0
    theme.apply(app, mode, font_pt)


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    setup_app(app)
    from .ui.main_window import MainWindow
    w = MainWindow()
    w.show()
    # Datei als Argument (z.B. „Öffnen mit …“ oder auf die EXE gezogen)
    for arg in sys.argv[1:]:
        if not arg.startswith("-"):
            w.open_path(arg)
            break
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
