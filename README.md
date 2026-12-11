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
   links zeigen echte mm; die linke obere Ecke der (nicht gelöschten) Zeichnung ist 0/0. Alle Maße mit
   drei Nachkommastellen, Preise mit zwei.
5. **Rechtsklick** auf eine Kontur: *Ist Materialkontur* (wird nicht geschnitten; die Platte kommt dann aus
   der Zeichnung), *Ist Außenkontur*, *Ist Innenkontur*, *Nicht schneiden*, *Doch schneiden*,
   *Automatisch erkennen lassen*. Ein Rechteck, das genau einem Plattenformat entspricht, gilt automatisch
   als Materialkontur. **Jede freistehende Kontur ist ein eigenes Teil** (Außenkontur); was darin liegt,
   ist Innenkontur.
6. **Beschriftung** wird grau angezeigt und nie geschnitten – egal ob sie als Text (PDF, DXF, SVG) oder als
   Kurven (z.B. „12 mm“ in DXF/EPS/SVG) in der Datei steht. Als Kurven gezeichnete Schrift erkennt das Programm.
   Erkannte Zeichen erscheinen hellgrau, bleiben anklickbar und lassen sich löschen oder per Rechtsklick
   *Doch schneiden*. Abschaltbar unter *Zeichnung, Layer & Hinweise*. Zeichen über 15 mm Höhe gelten als
   gewollte Schnittkontur.

PDF, AI und EPS enthalten keinen sicheren Maßstab: oben erscheint dann ein gelber Hinweis mit dem
Außenmaß – mit *Maßstab stimmt* bestätigen oder *Kalibrieren*.

## Kalkulation

Rechts oben auf **Kalkulation** umschalten:
- Material und Stärke wählen → Vorschub, Gas und Druck kommen aus der Parameterliste.
- Platte wählen → *Stück pro Platte* wird automatisch berechnet (im Hintergrund, die Oberfläche wartet nie).
  Gleiche Einzelteile werden einzeln angeordnet, verschiedene eng zu einem Satz gepackt – der Abstand aus
  der Zeichnung spielt keine Rolle. Geprüft werden Raster und versetzte Reihen bzw. Spalten, 0°/90°
  (schräg gezeichnete Teile werden gerade gestellt), verschiedene Versätze, und freie Reststreifen am Rand
  werden mit gedrehten Teilen aufgefüllt.
- **Abstand dynamisch:** Unter der Vorschau steht, wie viele Stück bei anderen Abständen passen – Wert
  anklicken übernimmt ihn. Kein echtes Freiform-Nesting (beliebige Winkel, Teile ineinander) – das bleibt
  Aufgabe der CAM-Software.
- **Rückgängig/Wiederholen gilt für alles** – auch für Eingaben in der Kalkulation (Abstand, Platte,
  Preise …).
- Neue Plattenformate unter *Einstellungen*: „200x200“ eintippen + Enter → wird zu „200 × 200“, Breite
  und Höhe füllen sich selbst. Reihenfolge per Ziehen änderbar.
- **Ein- und Auslegen (Taktzeit)**: Zeit je Platte, um die Rohplatte einzulegen und nach dem Schneiden
  samt aller Teile herauszunehmen.
- **Nachbearbeitung** läuft während des Schneidens der nächsten Platte: berechnet wird nur die Zeit,
  die länger dauert als das Lasern (abschaltbar).
- Strg+P = PDF-Kalkulationsblatt, Strg+S = Kalkulation speichern (`.grue`).
- Seltene Einstellungen (Stundensätze, Schnittbereiche, Rand & Abstände, Kopfdaten, Rechenweg) sind
  aufklappbar darunter.

**Logo:** Über „Darstellung → Logo wählen …“ ein Bild auswählen (oder `logo.png` in den Datenordner `Schneiden-Kalkulation-Daten` legen) – es erscheint oben
links und im PDF-Kalkulationsblatt (ein weißes Logo wird im hellen Modus und im PDF dunkel eingefärbt).
Das Logo liegt nur lokal und gehört nicht ins Repository.

**Schachtelung (ab 0.5.0):** Die Platte wird rekursiv in Blöcke geteilt; jeder Block bekommt das beste Muster
(gedreht, versetzt, gemischt). Unregelmäßige Teile (Dreiecke, L-Formen …) werden zusätzlich als Paare
(ein Teil um 180° gedreht) ineinander geschoben, wenn das mehr Teile ergibt.
Klick auf die Plattenvorschau öffnet die große Ansicht (Mausrad zoomt, Ziehen verschiebt) mit Export der
Belegung 1:1 in mm als DXF, CAD (DXF-Inhalt), PDF, EPS oder PS.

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

**Einfach / Erweitert (ab 0.6.0):** Oben in der Kalkulation umschalten. „Einfach“ zeigt nur Material, Platte und
Preis (EK, Faktor, Bestellmenge); „Erweitert“ zusätzlich Zeiten, Abstandsvorschläge und alle aufklappbaren Bereiche.
Die Wahl wird gespeichert. Erklärungen stehen als Hover-Text an Beschriftungen und Feldern.
**Schriftgröße:** Einstellungen → Preise & Zeiten → Schriftgröße (7–20 pt, Standard 10 pt).

**Beschriftung aus der Datei (ab 0.6.2):** Text, der in DXF/PDF/SVG als Text steht (z.B. „Flansch 100x50 M 1:1“),
wird nie geschnitten, lässt sich aber anklicken, mit dem Rahmen markieren und mit Entf, „Markierte löschen“
oder dem Radiergummi entfernen (Strg+Z macht es rückgängig; wird in der .grue gespeichert).
