"""Deutsche Zahleneingabe: Tausenderpunkt darf nicht als Dezimalpunkt gelesen werden."""
import pytest

pytest.importorskip("PySide6")

from eve_xt.ui.dialogs import _num_de  # noqa: E402


@pytest.mark.parametrize("text,value", [
    ("1.000", 1000.0), ("1.200", 1200.0), ("12.500,5", 12500.5), ("0,7", 0.7),
    ("1,000", 1.0), ("2500", 2500.0), ("1.5", 1.5), ("200 mm", 200.0), ("", None),
])
def test_num_de(text, value):
    assert _num_de(text) == value


def test_settings_dialog_shows_tabs():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QTabWidget
    app = QApplication.instance() or QApplication([])
    from eve_xt.core.params import Settings
    from eve_xt.ui.dialogs import SettingsDialog
    d = SettingsDialog(Settings())
    tabs = d.findChild(QTabWidget)
    assert tabs is not None and tabs.parent() is d and tabs.count() >= 3
