# Schneiden-Kalkulation – Laserschneiden

Desktop-Programm für Windows. Es berechnet Kosten und Zeiten fürs Laserschneiden wie die bisherige
Excel-Kalkulation und misst Schnittlängen direkt aus Vektordateien (DXF, PDF, AI, EPS).

## Installation (Windows)

**Variante A – fertige EXE (empfohlen):**
GitHub → *Actions* → *Windows-Build* → neuester Lauf → Artefakt **Schneiden-Kalkulation-Windows** herunterladen und
entpacken. Darin `Schneiden-Kalkulation.exe` starten. Der ganze Ordner lässt sich auf andere Rechner
kopieren; Einstellungen und Schneidparameter liegen im Unterordner `Schneiden-Kalkulation-Daten`.

> **Windows-Warnung „Der Computer wurde durch Windows geschützt“:** erscheint, weil die EXE nicht
> digital signiert ist. *Weitere Informationen* → *Trotzdem ausführen*. Dauerhaft vermeiden: vor dem
> Entpacken Rechtsklick auf die ZIP → *Eigenschaften* → Haken bei *Zulassen* → OK.

**Variante B – aus dem Quellcode:** Python 3.11+ installieren, dann `start.bat` doppelklicken
(beim ersten Start werden die Abhängigkeiten installiert).

Eine eigene EXE baut `build_windows.bat` (Ergebnis in `dist\Schneiden-Kalkulation`).

**EPS-Dateien** brauchen zusätzlich das kostenlose [Ghostscript](https://ghostscript.com/releases/gsdnld.html);
es wird nach der Installation automatisch gefunden.

## Bedienung in 3 Schritten

1. **Datei laden:** Vektordatei ins Fenster ziehen oder *Datei öffnen* (Strg+O).
2. **Prüfen & Gruppieren** (Reiter 1):
   - Links Maßstab und Außenmaß kontrollieren. PDF/AI/EPS enthalten keinen Maßstab: bestätigen oder
     *Kalibrieren* (Element mit bekanntem Maß anklicken → Sollmaß eingeben).
   - Klick = ganze Kontur, Alt+Klick = Einzelelement, Shift = hinzufügen, Rahmen ziehen, Strg+A = alles.
   - Die Länge der Auswahl wird sofort angezeigt.
   - Außen- und Innenkonturen werden automatisch getrennt; Rechtsklick weist die Auswahl einer
     Schnittgruppe zu. Jede Gruppe kann eigene Schneidparameter haben.
3. **Platte & Kalkulation** (Reiter 2 und 3):
   - Plattenformat wählen → *Stück pro Platte* wird berechnet (Raster oder versetzte Reihen).
   - Material und Stärke wählen → Vorschub, Gas und Druck kommen aus der Parameterliste.
   - EK, Faktor und Zeiten eintragen → Preis pro Platte und pro Stück.
   - Strg+P erzeugt das PDF-Kalkulationsblatt, Strg+S speichert die Kalkulation (`.skalk`).

Ansicht: Mausrad = Zoom, mittlere Maustaste ziehen = verschieben, Taste F = alles zeigen.

## Schneidparameter

- **Im Programm:** *Schneidparameter* → anlegen, bearbeiten, löschen.
- **Per Excel:** Eine Datei `Schneidparameter.xlsx` (oder `.xls`) neben die EXE oder in `Schneiden-Kalkulation-Daten`
  legen; sie wird beim Start gelesen. Spalten: Material, Materialstärke, mm/min (Vorschub), Schneidgas,
  Druck, Kommentare, optional Einstechzeit [s]. Eine Vorlage erzeugt *Schneidparameter → Als Excel
  exportieren*.

## Genauigkeit

- Linien, Kreise, Bögen und Polylinien-Bögen werden analytisch exakt berechnet.
- Ellipsen, Splines und Bézierkurven werden numerisch integriert (Fehler < 0,0000001 mm).
- Doppelte Linien werden entfernt, Strich- und Mittellinien ignoriert, offene Konturen gemeldet.
- Die Rechnung ist auf den Cent gegen die Excel getestet (`tests/test_calc.py`).

## Entwicklung

```
pip install -r requirements.txt pytest
python -m pytest          # Tests
python -m eve_xt          # Programm starten
```

Struktur: `eve_xt/core` (Geometrie, Import, Nesting, Kalkulation, Parameter – ohne Oberfläche, voll
getestet), `eve_xt/ui` (PySide6-Oberfläche). Plan und offene Punkte: [PLAN.md](PLAN.md).
