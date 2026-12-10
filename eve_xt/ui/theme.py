"""Hell-/Dunkelmodus. „System“ folgt der Windows-Einstellung automatisch."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette

LIGHT = dict(
    window="#f3f4f6", base="#ffffff", alt="#f7f8fa", text="#1f2328", muted="#6b7280",
    border="#dcdfe4", accent="#2563eb", accent_soft="#dbeafe", accent_text="#ffffff",
    canvas="#ffffff", card="#ffffff", result="#1e293b", result_text="#ffffff",
    result_muted="#a5b4c8", ok="#15803d", ok_bg="#dcfce7", warn="#92400e", warn_bg="#fef3c7",
    err="#b91c1c", err_bg="#fee2e2", off="#c7cbd2", sel="#f97316", delete="#ef4444",
    outer="#1d4ed8", inner="#15803d", button="#ffffff", hover="#eef2f7",
)
DARK = dict(
    window="#1c1d20", base="#26282c", alt="#2c2f34", text="#e7e8eb", muted="#9ca3af",
    border="#3a3d43", accent="#3b82f6", accent_soft="#1e3a8a", accent_text="#ffffff",
    canvas="#141517", card="#232529", result="#0b1220", result_text="#ffffff",
    result_muted="#94a3b8", ok="#4ade80", ok_bg="#14532d", warn="#fcd34d", warn_bg="#3f2a06",
    err="#f87171", err_bg="#4c1010", off="#4a4e56", sel="#fb923c", delete="#f87171",
    outer="#60a5fa", inner="#4ade80", button="#2c2f34", hover="#33363c",
)


class Theme(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.mode = "system"
        self.dark = False
        self.c = dict(LIGHT)
        self._hooked = False
        self.font_pt = 10.0

    @staticmethod
    def system_is_dark() -> bool:
        try:
            return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        except Exception:
            return False

    def apply(self, app, mode: str = None, font_pt: float = None):
        if mode:
            self.mode = mode
        if font_pt:
            self.font_pt = max(7.0, min(20.0, float(font_pt)))
            f = app.font()
            f.setPointSizeF(self.font_pt)
            app.setFont(f)
        if not self._hooked:
            try:
                QGuiApplication.styleHints().colorSchemeChanged.connect(
                    lambda *_: self.apply(app) if self.mode == "system" else None)
            except Exception:
                pass
            self._hooked = True
        self.dark = self.system_is_dark() if self.mode == "system" else self.mode == "dark"
        self.c = dict(DARK if self.dark else LIGHT)
        c = self.c
        pal = QPalette()
        role = QPalette.ColorRole
        for r, key in ((role.Window, "window"), (role.WindowText, "text"), (role.Base, "base"),
                       (role.AlternateBase, "alt"), (role.Text, "text"), (role.Button, "button"),
                       (role.ButtonText, "text"), (role.ToolTipBase, "card"),
                       (role.ToolTipText, "text"), (role.PlaceholderText, "muted"),
                       (role.Highlight, "accent"), (role.HighlightedText, "accent_text"),
                       (role.Link, "accent"), (role.Mid, "border"), (role.Midlight, "border"),
                       (role.Dark, "border"), (role.Light, "base")):
            pal.setColor(r, QColor(c[key]))
        for r in (role.WindowText, role.Text, role.ButtonText):
            pal.setColor(QPalette.Disabled, r, QColor(c["muted"]))
        app.setPalette(pal)
        app.setStyleSheet(self.stylesheet())
        self.changed.emit()

    def stylesheet(self) -> str:
        c = self.c
        k = self.font_pt / 10.0
        pt = lambda v: f"{v * k:.1f}pt"
        return f"""
        QWidget {{ font-size: {pt(10)}; }}
        QToolTip {{ background:{c['card']}; color:{c['text']}; border:1px solid {c['border']}; padding:4px; }}
        QFrame#card {{ background:{c['card']}; border:1px solid {c['border']}; border-radius:10px; }}
        QLabel#cardTitle {{ font-size:{pt(9)}; font-weight:600; color:{c['muted']};
                            text-transform:uppercase; letter-spacing:0.5px; }}
        QLabel#big {{ font-size:{pt(16)}; font-weight:600; }}
        QLabel#muted {{ color:{c['muted']}; }}
        QFrame#result {{ background:{c['result']}; border-radius:10px; }}
        QFrame#result QLabel {{ color:{c['result_text']}; background:transparent; }}
        QFrame#result QLabel#resMuted {{ color:{c['result_muted']}; }}
        QFrame#result QLabel#resBig {{ font-size:{pt(22)}; font-weight:700; }}
        QFrame#result QLabel#resMid {{ font-size:{pt(12)}; font-weight:600; }}
        QFrame#result QToolButton {{ color:{c['result_muted']}; border:none; background:transparent; }}
        QFrame#banner {{ background:{c['warn_bg']}; border-bottom:1px solid {c['border']}; }}
        QFrame#banner QLabel {{ color:{c['warn']}; background:transparent; }}
        QFrame#selbar {{ background:{c['card']}; border:1px solid {c['border']}; border-radius:10px; }}
        QLabel#overlay {{ color:{c['muted']}; background:transparent; }}
        QToolButton#section {{ border:none; font-weight:600; padding:6px 2px; text-align:left;
                               color:{c['text']}; background:transparent; }}
        QToolButton#section:hover {{ color:{c['accent']}; }}
        QToolBar {{ background:{c['window']}; border:none; spacing:4px; padding:4px; }}
        QToolBar#palette {{ border-right:1px solid {c['border']}; }}
        QToolBar QToolButton {{ border-radius:8px; padding:6px; background:transparent; }}
        QToolBar QToolButton:hover {{ background:{c['hover']}; }}
        QToolBar QToolButton:checked {{ background:{c['accent_soft']}; }}
        QPushButton {{ background:{c['button']}; border:1px solid {c['border']}; border-radius:7px;
                       padding:5px 12px; color:{c['text']}; }}
        QPushButton:hover {{ background:{c['hover']}; }}
        QPushButton#primary {{ background:{c['accent']}; color:{c['accent_text']}; border:none; }}
        QPushButton#segment {{ font-weight:600; }}
        QPushButton#segment:checked {{ background:{c['accent']}; color:{c['accent_text']}; border:none; }}
        QToolButton::menu-indicator {{ image:none; width:0px; }}
        QDoubleSpinBox, QSpinBox, QLineEdit {{ background:{c['base']}; border:1px solid {c['border']};
                       border-radius:6px; padding:4px 6px; color:{c['text']}; min-height:20px; }}
        QComboBox {{ min-height:24px; padding-left:6px; }}
        QComboBox QAbstractItemView {{ background:{c['base']}; color:{c['text']};
                       selection-background-color:{c['accent']}; }}
        QTableWidget, QListWidget {{ background:{c['base']}; border:1px solid {c['border']};
                       border-radius:6px; gridline-color:{c['border']}; }}
        QHeaderView::section {{ background:{c['alt']}; color:{c['muted']}; border:none; padding:4px; }}
        QScrollArea {{ background:transparent; border:none; }}
        QSplitter::handle {{ background:{c['border']}; width:1px; }}
        QStatusBar {{ color:{c['muted']}; }}
        """

    def color(self, key: str) -> QColor:
        return QColor(self.c[key])

    def group_color(self, hex_color: str) -> QColor:
        """Gruppenfarbe, im Dunkelmodus aufgehellt für Kontrast."""
        col = QColor(hex_color)
        if self.dark and col.lightness() < 140:
            col = col.lighter(160)
        return col


theme = Theme()
