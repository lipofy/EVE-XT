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
        r = calculate(CalcInput(10, 1.3, 54, [GroupInput("x", 86.0, 2, 500)], 10, 0, 10))
        assert r.total_plate == 62.43, r.total_plate
        from .ui.main_window import MainWindow
        w = MainWindow()
        base = os.path.dirname(os.path.abspath(sys.argv[0]))
        ex = os.path.join(base, "beispiele", "ronde_d25_bohrung_2_5.dxf")
        if os.path.exists(ex):
            assert w.open_path(ex)
            assert w.ppanel.pieces_per_plate() > 0
        from .core.importers.pdf_import import load_pdf  # noqa: F401  (pdfminer-Daten)
        w.close()
        with open(log, "w", encoding="utf-8") as fh:
            fh.write("OK\n")
        return 0
    except Exception:
        with open(log, "w", encoding="utf-8") as fh:
            fh.write(traceback.format_exc())
        return 1


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    from PySide6.QtCore import QLocale
    from PySide6.QtWidgets import QApplication

    QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
    app = QApplication(sys.argv)
    app.setApplicationName("Schneiden-Kalkulation")
    app.setOrganizationName("Schneiden-Kalkulation")
    app.setStyle("Fusion")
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
