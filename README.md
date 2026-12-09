# Schneiden-Kalkulation – Laserschneiden

Desktop-Programm für Windows. Es berechnet Kosten und Zeiten fürs Laserschneiden wie die bisherige
Excel-Kalkulation und misst Schnittlängen direkt aus Vektordateien (DXF, CAD, PDF, AI, SVG, EPS, PS).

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

**EPS/PS-Dateien:** EPS aus CorelDRAW und Illustrator liest das Programm selbst. Für EPS/PS aus
anderen Programmen liegt Ghostscript im Unterordner `ghostscript` bei (Lizenz: AGPL, siehe dort).

**„.cad“** ist kein einheitliches Format. Solche Dateien öffnen nur, wenn sie innen DXF, PDF oder SVG
sind. DWG geht nicht – bitte im CAD als DXF exportieren.

## Schnell die Schnittlänge messen

1. **Datei ins Fenster ziehen** (oder Strg+O).
2. Rechts unter **Messen** steht sofort die **Schnittlänge gesamt** und die Liste **gleicher Elemente**
   (z.B. „4× Kreis Ø 6,14“). Zeile anklicken = diese Elemente werden in der Zeichnung markiert.
3. **Werkzeugpalette** links:
   - **Markieren** (V): Element anklicken (wird sofort orange), mit **Shift** weitere dazu – die Längen
     werden addiert. Beim Überfahren stehen Länge, Ø und Radius direkt am Mauszeiger. **Entf** löscht die
     Markierten. Alt+Klick = nur ein Einzelelement statt der ganzen Kontur. Rahmen ziehen = alles darin.
   - **Löschen** (E): Der Mauszeiger wird zum Quadrat – was man anklickt oder überstreicht, ist sofort weg.
   - **Verschieben** (H) · **Rückgängig** (Strg+Z) · **Wiederholen** (Strg+Y) · **Alles zeigen** (F).
     Rückgängig/Wiederholen gibt es auch als Schaltflächen oben.
4. Ansicht: **Mausrad = Zoom**, **Mausrad gedrückt halten und ziehen = verschieben**. Lineale oben und
   links zeigen echte mm; die linke obere Ecke der Zeichnung ist 0/0.
5. **Rechtsklick** auf eine Kontur: *Ist Materialkontur* (wird nicht geschnitten; die Platte kommt dann aus
   der Zeichnung), *Ist Außenkontur*, *Ist Innenkontur*, *Nicht schneiden*, *Doch schneiden*,
   *Automatisch erkennen lassen*. Ein Rechteck, das genau einem Plattenformat entspricht, gilt automatisch
   als Materialkontur.
6. **Beschriftung** (z.B. „12 mm“ als Kurven gezeichnet) erkennt das Programm und schneidet sie nicht.
   Erkannte Zeichen erscheinen hellgrau, bleiben anklickbar und lassen sich löschen oder per Rechtsklick
   *Doch schneiden*. Abschaltbar unter *Zeichnung, Layer & Hinweise*. Zeichen über 15 mm Höhe gelten als
   gewollte Schnittkontur.

PDF, AI und EPS enthalten keinen sicheren Maßstab: oben erscheint dann ein gelber Hinweis mit dem
Außenmaß – mit *Maßstab stimmt* bestätigen oder *Kalibrieren*.

## Kalkulation

Rechts oben auf **Kalkulation** umschalten:
- Material und Stärke wählen → Vorschub, Gas und Druck kommen aus der Parameterliste.
- Platte wählen → *Stück pro Platte* wird automatisch berechnet. Geprüft werden Raster und versetzte
  Reihen bzw. Spalten, 0°/90° (schräg gezeichnete Teile werden gerade gestellt), verschiedene Versätze,
  und freie Reststreifen am Rand werden mit gedrehten Teilen aufgefüllt. Brächte ein kleinerer Abstand
  zwischen den Teilen mehr Stück, erscheint ein Tipp mit *Übernehmen*.
  Kein echtes Freiform-Nesting (beliebige Winkel, Teile ineinander) – das bleibt Aufgabe der CAM-Software.
- Einkauf je Platte und Faktor eintragen → unten steht der **Preis pro Stück**.
- Neue Plattenformate unter *Einstellungen*: „200x200“ eintippen + Enter → wird zu „200 × 200“, Breite
  und Höhe füllen sich selbst. Reihenfolge per Ziehen änderbar.
- **Ein- und Auslegen (Taktzeit)**: Zeit je Platte, um die Rohplatte einzulegen und nach dem Schneiden
  samt aller Teile herauszunehmen.
- **Nachbearbeitung** läuft während des Schneidens der nächsten Platte: berechnet wird nur die Zeit,
  die länger dauert als das Lasern (abschaltbar).
- Strg+P = PDF-Kalkulationsblatt, Strg+S = Kalkulation speichern (`.grue`).
- Seltene Einstellungen (Stundensätze, Schnittbereiche, Rand & Abstände, Kopfdaten, Rechenweg) sind
  aufklappbar darunter.

**Darstellung:** Hell, Dunkel oder wie Windows – oben rechts unter *Darstellung*.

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
- Die Rechnung ist auf den Cent gegen die Excel getestet (`tests/test_calc.py`, mit ausgeschalteter
  paralleler Nachbearbeitung – die Excel kennt diese nicht).

## Entwicklung

```
pip install -r requirements.txt pytest
python -m pytest          # Tests
python -m eve_xt          # Programm starten
```

Struktur: `eve_xt/core` (Geometrie, Import, Nesting, Kalkulation, Parameter – ohne Oberfläche, voll
getestet), `eve_xt/ui` (PySide6-Oberfläche). Plan und offene Punkte: [PLAN.md](PLAN.md).
