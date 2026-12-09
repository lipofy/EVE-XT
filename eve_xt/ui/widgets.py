"""Kleine UI-Helfer."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractSpinBox, QDialogButtonBox, QDoubleSpinBox, QFrame, QLabel, QMessageBox,
                               QSpinBox)


def fmt(x: float, d: int = 2) -> str:
    """Zahl im deutschen Format (Tausenderpunkt, Dezimalkomma)."""
    if x is None:
        return "–"
    s = f"{x:,.{d}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def fmt_time(sec: float) -> str:
    if sec < 60:
        return f"{fmt(sec, 3)} s"
    m, s = divmod(sec, 60)
    if m < 60:
        return f"{fmt(sec, 3)} s ({int(m)} min {int(round(s))} s)"
    h, m = divmod(m, 60)
    return f"{fmt(sec, 3)} s ({int(h)} h {int(m)} min)"


def dspin(value=0.0, lo=0.0, hi=1e9, decimals=2, step=1.0, suffix="") -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(decimals)
    w.setSingleStep(step)
    w.setValue(value)
    if suffix:
        w.setSuffix(" " + suffix)
    w.setKeyboardTracking(False)
    w.setAlignment(Qt.AlignRight)
    w.setButtonSymbols(QAbstractSpinBox.NoButtons)
    w.setFocusPolicy(Qt.StrongFocus)
    return w


def ispin(value=0, lo=0, hi=10**9, suffix="") -> QSpinBox:
    w = QSpinBox()
    w.setRange(lo, hi)
    w.setValue(value)
    if suffix:
        w.setSuffix(" " + suffix)
    w.setKeyboardTracking(False)
    w.setAlignment(Qt.AlignRight)
    w.setButtonSymbols(QAbstractSpinBox.NoButtons)
    w.setFocusPolicy(Qt.StrongFocus)
    return w


def hline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setFrameShadow(QFrame.Sunken)
    return f


def badge(text: str, ok: bool) -> str:
    color = "#1b5e20" if ok else "#b71c1c"
    bg = "#e8f5e9" if ok else "#ffebee"
    return (f"<span style='background:{bg};color:{color};padding:2px 6px;"
            f"border-radius:4px;font-weight:600'>{text}</span>")


class Title(QLabel):
    def __init__(self, text: str):
        super().__init__(text)
        self.setStyleSheet("font-weight:600; font-size:11pt; margin-top:6px;")


# Deutsche Beschriftung der Standard-Schaltflächen (unabhängig von Qt-Übersetzungsdateien)
GERMAN_BUTTONS = {
    QDialogButtonBox.Ok: "OK", QDialogButtonBox.Save: "Speichern",
    QDialogButtonBox.Cancel: "Abbrechen", QDialogButtonBox.Close: "Schließen",
    QDialogButtonBox.Yes: "Ja", QDialogButtonBox.No: "Nein", QDialogButtonBox.Apply: "Übernehmen",
    QDialogButtonBox.Discard: "Verwerfen", QDialogButtonBox.Reset: "Zurücksetzen",
    QDialogButtonBox.Help: "Hilfe", QDialogButtonBox.Open: "Öffnen",
}


def buttons(flags) -> QDialogButtonBox:
    bb = QDialogButtonBox(flags)
    for std, text in GERMAN_BUTTONS.items():
        b = bb.button(std)
        if b is not None:
            b.setText(text)
    return bb


def ask(parent, title: str, text: str, yes: str = "Ja", no: str = "Nein") -> bool:
    """Ja/Nein-Frage mit deutschen Schaltflächen."""
    m = QMessageBox(QMessageBox.Question, title, text, QMessageBox.NoButton, parent)
    by = m.addButton(yes, QMessageBox.YesRole)
    m.addButton(no, QMessageBox.NoRole)
    m.exec()
    return m.clickedButton() is by
