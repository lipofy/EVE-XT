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


# Hover-Erklärungen: Beschriftung → Tooltip (gilt für Beschriftung UND Eingabefeld)
TIPS = {
    # Kalkulation
    "Material": "Material, Dicke und Variante (Gas/Verfahren) aus der Schneidparameter-Liste.",
    "Platte": "Plattenformat. Stück pro Platte wird automatisch durch Schachteln ermittelt.",
    "Stück pro Platte": "Wie viele Teile auf eine Platte passen. Haken „automatisch“ = aus der Schachtelung.",
    "Preis & Zeiten": "Einkaufspreis, Aufschlag und Zeiten, die in den Stückpreis einfließen.",
    "Einkauf je Platte": "Einkaufspreis (EK) einer Rohplatte in €.",
    "Faktor Material": "VK Material = EK × Faktor (1,300 = 30 % Aufschlag).",
    "Bestellmenge (optional)": "Bestellte Stückzahl. Dann werden Auftragspreis und benötigte Platten gezeigt.",
    "Ein- und Auslegen (Taktzeit)": "Zeit je Platte: Rohplatte einlegen, Teile und Restgitter herausnehmen.",
    "Ein- und Auslegen (Taktzeit) je Platte": "Zeit je Platte: Rohplatte einlegen, Teile und Restgitter "
                                              "herausnehmen.",
    "Taktzeit je Platte": "Ein- und Auslegen: Rohplatte einlegen, Teile und Restgitter herausnehmen.",
    "Nachbearb. je Stück": "Nachbearbeitung (Entgraten, Sortieren, Verpacken …) je Teil in Sekunden.",
    "Nachbearbeitung je Stück": "Entgraten, Sortieren, Verpacken … je Teil in Sekunden.",
    "Ohne Zeichnung rechnen": "Schnittlänge und Einstiche direkt eingeben, wenn keine Zeichnung vorliegt.",
    "Schnittlänge je Stück": "Gesamte Schnittlänge eines Teils in mm.",
    "Einstiche je Stück": "Anzahl Einstiche = Anzahl geschlossener Konturen (außen + Löcher).",
    "Vorschub": "Schneidgeschwindigkeit in mm/min. Kommt aus den Schneidparametern, hier überschreibbar.",
    "Einstechzeit je Einstich": "Zeit, bis der Laser das Blech durchstochen hat (je Kontur einmal).",
    "Gaskosten": "Kosten des Schneidgases je Stunde Laserzeit.",
    "Stundensatz Laser": "Maschinenstundensatz während des Schneidens.",
    "Stundensatz Ein-/Auslegen": "Stundensatz für die Taktzeit (Bediener/Automation).",
    "Stundensatz Nachbearbeitung": "Stundensatz für die Nachbearbeitung.",
    "Fixkosten je Auftrag": "Einmalige Kosten je Auftrag (Rüsten, Programmieren …), werden auf die Teile verteilt.",
    "Rundung": "„wie Excel“ rundet jeden Zwischenschritt auf, „exakt“ rundet erst am Ende.",
    "Parameter": "Schneidparameter für diesen Bereich.",
    "Rand zur Plattenkante": "Freier Rand rund um die Platte, der nicht belegt wird.",
    "Abstand zwischen Teilen": "Steg zwischen zwei Teilen. Kleiner = mehr Teile, aber weniger Stabilität.",
    "Teile in der Zeichnung": "Jede freistehende Außenkontur zählt als eigenes Teil.",
    "Kunde": "Erscheint im Kopf des PDF-Kalkulationsblatts.",
    "Zeichnungsnummer": "Erscheint im Kopf des PDF-Kalkulationsblatts.",
    "Dateiname Kunde": "Originaler Dateiname des Kunden (für das PDF).",
    "Lieferant": "Erscheint im Kopf des PDF-Kalkulationsblatts.",
    "Besonderes": "Freitext für das PDF, z.B. Toleranzen oder Hinweise.",
    # Messen
    "Schnittlänge gesamt": "Summe aller Konturen, die geschnitten werden (ohne ignorierte und Beschriftung).",
    "Markiert": "Länge und Anzahl der aktuell markierten Elemente.",
    "Gleiche Elemente": "Gleiche Formen werden gruppiert. Zeile anklicken = in der Zeichnung markieren.",
    "Laser & Stundensätze": "Vorschub, Einstechzeit, Gas, Stundensätze, Fixkosten und Rundung.",
    "Schnittbereiche (unterschiedlich schneiden)": "Konturen mit anderen Parametern schneiden, z.B. Gravur "
                                                   "oder langsamer für Löcher.",
    "Platte: Rand & Abstände": "Rand, Steg zwischen den Teilen und erlaubte Drehungen fürs Schachteln.",
    "Kopfdaten für das PDF": "Kunde, Zeichnungsnummer usw. für das PDF-Kalkulationsblatt.",
    "Rechenweg (wie in der Excel)": "Jeder Rechenschritt einzeln, zum Nachprüfen.",
    "Zeichnung, Layer & Hinweise": "Datei, Layer, Linientypen und Warnungen beim Import.",
    "Maßstab": "Prüfen, ob die Zeichnung im richtigen Maßstab ist; notfalls kalibrieren.",
    # Einstellungen
    "Schriftgröße": "Schriftgröße der ganzen Oberfläche (Standard 10 pt).",
    "Darstellung": "Hell, Dunkel oder wie in Windows eingestellt.",
    "Standard (alle Gase)": "Gaskosten je Stunde, wenn für das Gas kein eigener Preis eingetragen ist.",
}


def apply_tips(root, tips=None) -> None:
    """Hängt Tooltips an Formular-Beschriftungen, Felder, Kartentitel und aufklappbare Bereiche."""
    from PySide6.QtWidgets import QFormLayout, QToolButton
    tips = tips or TIPS
    for f in root.findChildren(QFormLayout):
        for r in range(f.rowCount()):
            li, fi = f.itemAt(r, QFormLayout.LabelRole), f.itemAt(r, QFormLayout.FieldRole)
            lab = li.widget() if li else None
            if not isinstance(lab, QLabel):
                continue
            t = tips.get(lab.text().replace("&&", "&").strip())
            if not t:
                continue
            if not lab.toolTip():
                lab.setToolTip(t)
            w = fi.widget() if fi else None
            if w is not None and not w.toolTip():
                w.setToolTip(t)
    for lab in root.findChildren(QLabel, "cardTitle"):
        t = tips.get(lab.text())
        if t and not lab.toolTip():
            lab.setToolTip(t)
    for b in root.findChildren(QToolButton, "section"):
        t = tips.get(b.text().replace("&&", "&"))
        if t and not b.toolTip():
            b.setToolTip(t)
