# EVE-XT – Plan: Laser-Kalkulation mit Vektor-Import

Stand: 2026-12-09 · Grundlage: `Calculation Steiff – File 103.xls` (Blätter „Berechnung“ und „Parameter“)

Vertrauensstufen: **[Sicher]** = geprüft/belegt · **[Wahrscheinlich]** = starke Schlussfolgerung · **[Vermutung]** = Annahme/Idee

---

## 0. Die drei wichtigsten Punkte vorab

1. **Den Maßstab automatisch zu erkennen geht nur bei DXF/DWG zuverlässig, bei PDF/AI/EPS nicht.** [Sicher]
   PDF, AI und EPS speichern Geometrie in typografischen Punkten (1 pt = 0,3528 mm) auf einer Seite. Ob die Zeichnung im Maßstab 1:1, 2:1 oder „passend aufs Blatt“ gedruckt wurde, steht nicht maschinenlesbar in der Datei.
   → Lösung: automatische *Vorschläge* (Maßstabstext „M 2:1“ im Schriftfeld, Bemaßung gegen gemessene Länge, Plausibilität gegen Plattengröße) **plus** ein Werkzeug zum Kalibrieren (ein bekanntes Element anklicken und das Sollmaß eingeben). Der erkannte Maßstab steht immer gut sichtbar als Badge in der Oberfläche, und kalkuliert wird erst, wenn er bestätigt ist.
2. **Die Excel-Tabelle hat Fehler in den Beschriftungen und versteckte Konstanten.** Die Rechnung selbst ist in sich schlüssig. Wer die Beschriftungen aber 1:1 übernimmt, gibt später falsche Werte ein. Details in Abschnitt 1. [Sicher]
3. **„Exakt“ heißt: mathematisch exakte Längen statt Pixelmessung.** Linien, Kreise, Bögen und Polylinien mit Bulge rechnet das Programm analytisch. Splines, Ellipsen und Bézierkurven werden numerisch integriert, mit einstellbarer Toleranz (Ziel: < 0,001 mm je Element). Den größten Fehler in der Praxis verursacht nicht die Mathematik, sondern **doppelte oder überlappende Linien** in Kundendateien. Sie verfälschen die Schnittlänge stark. Das Programm muss sie erkennen und melden. [Sicher]

---

## 1. Analyse der Excel (was das Programm nachbilden muss)

### 1.1 Formeln (Blatt „Berechnung“)

| Zeile | Bedeutung | Formel in Excel | Wert |
|---|---|---|---|
| C18 | Schneidzeit | `ROUNDUP(Umfang / v · 60; 2)` = 4644 / 500 · 60 | 557,28 s |
| C19 | Einstechzeit | Eingabe | 108 s |
| C20 | Taktzeit | Eingabe | 540 s |
| C21 | Nachbearbeitung | Eingabe | 540 s |
| C27 | Preis Schneiden | `ROUNDUP(130 / 3600 · (C18 + C19); 2)` | 24,03 € |
| C28 | Preis Taktzeit | `ROUNDUP(60 / 3600 · C20; 2)` | 9,00 € |
| C29 | Preis Nachbearbeitung | `ROUNDUP(60 / 3600 · C21; 2)` | 9,00 € |
| C30 | VK Material | `ROUNDUP(EK · Faktor; 2)` = 10 · 1,3 | 13,00 € |
| C31 | Gas | `ROUNDUP(40 / 3600 · (C18 + C19); 2)` – **40 €/h fest in der Formel** | 7,40 € |
| C32 | Gesamt pro Platte | Summe C27..C31, ROUNDUP 2 | 62,43 € |
| C33 | Preis pro Stück | C32 / Stück pro Platte (nicht gerundet) | 1,1561 € |

Dieses Beispiel wird **Referenz-Testfall Nr. 1**: Das Programm muss auf den Cent genau 62,43 € und 1,1561 € liefern.

### 1.2 Gefundene Probleme

| # | Befund | Risiko | Vorschlag |
|---|---|---|---|
| 1 | „Schneidzeit **je Stück**“ wird aus dem „Umfang **pro Platte**“ berechnet, gilt also je Platte. [Sicher] | Wer einen Wert je Stück eingibt, kalkuliert um den Faktor 54 zu niedrig. | Eingaben immer **je Stück** erfassen, das Programm multipliziert mit Stück/Platte. |
| 2 | Einstechzeit 108 s = 54 Teile × 2 Einstiche (Außenkontur + Bohrung) × 1 s. Taktzeit und Nachbearbeitung 540 s = 54 × 10 s. [Wahrscheinlich] | Gleicher Beschriftungsfehler, außerdem wird von Hand umgerechnet. | Einstiche **automatisch aus der Zeichnung zählen** (Anzahl geschlossener Konturen) × Einstechzeit je Einstich (aus der Parametertabelle). |
| 3 | Umfang 4644 mm von Hand eingetragen. Theoretisch: 54 × (π·25 + π·2,5) = **4665,3 mm** (−0,46 %). [Sicher] | Abweichung durch Handeingabe. | Die Länge kommt direkt aus der Datei. |
| 4 | Gaskosten 40 €/h stehen fest in der Formel, unabhängig vom Gas (N₂ / O₂ / Luft). [Sicher] | Steigt der Gaspreis, sind alle Kalkulationen falsch. N₂ unter Hochdruck kostet deutlich mehr als Druckluft. [Wahrscheinlich] | Gaskosten je Gasart als Parameter (€/h, oder €/m³ × Verbrauch m³/h je Druck), **mit Gültigkeitsdatum**. |
| 5 | Geschwindigkeit 500 mm/min von Hand. In der Parametertabelle steht für V2A, 1 mm: **1000 mm/min**. [Sicher] | Entweder bewusst vorsichtig gerechnet oder ein Fehler, das ist offen. | Wert aus der Tabelle vorschlagen, Überschreiben erlauben, Überschreibung kennzeichnen. |
| 6 | In der Parametertabelle gibt es Duplikate mit Widersprüchen (V2A 1,57 mm: 450 **und** 250 mm/min) und Lücken (Gold 1 mm ohne Geschwindigkeit). [Sicher] | Unklar, welcher Wert gilt. | Beim Import bereinigen: Material + Stärke + Gas + Druck als eindeutiger Schlüssel, eine Kommentarspalte für Laser oder Optik. |
| 7 | „Faktor / Marge“ mit der Einheit „%“, es handelt sich aber um einen Faktor. Er gilt nur für das Material. [Sicher] | Missverständnis bei der Eingabe. | Als Faktor beschriften. Ob die Marge auch auf Maschinenzeit gehört, entscheidest du. |
| 8 | „Kosten bei 3000 Stück“ ist in Wahrheit der Stückpreis. 3000 / 54 = 55,6 → **56 Platten**, die angebrochene Platte fehlt. [Sicher] | Bei kleinen Stückzahlen spürbar zu niedrig. | Stückzahl eingeben → Anzahl Platten (aufgerundet) → Gesamtpreis und echter Stückpreis. |
| 9 | ROUNDUP nach jedem Zwischenschritt. [Sicher] | Rundungsfehler summieren sich (meist nur wenige Cent). | Umschalter „Excel-kompatibel runden“ (Standard während der Umstellung) gegen „exakt, erst am Ende runden“. |
| 10 | Rüstzeit, CAM-Programmierung, Leerfahrten und Verschnitt fehlen. [Sicher] | Bei Kleinserien wird zu billig kalkuliert. | Optionale Fixkosten je Auftrag (Rüsten, Programmieren). |

---

## 2. Zielbild: Bedienung in 3 Schritten

```
┌──────────────┐    ┌───────────────────────────────┐    ┌──────────────────────┐
│ 1. Datei     │ →  │ 2. Prüfen & Gruppieren        │ →  │ 3. Kalkulieren       │
│ Drag & Drop  │    │ Maßstab-Badge  [1:1 ✓]        │    │ Material ▼ Stärke ▼  │
│ oder Öffnen  │    │ Außenmaß 25,00 × 25,00 mm     │    │ v, Gas, Druck auto   │
│              │    │ ⚠ 2 doppelte Linien entfernt  │    │ Stückzahl, Platte    │
│              │    │ Klick = Kontur + Länge        │    │ → Preis/Stück, PDF   │
└──────────────┘    └───────────────────────────────┘    └──────────────────────┘
```

### 2.1 Auswählen und Messen
- **Klick** wählt die ganze zusammenhängende Kontur aus (das braucht man beim Laserschneiden fast immer). **Alt+Klick** wählt nur ein einzelnes Segment (Linie oder Bogen).
- **Rahmen ziehen**, **Strg+A** für alles, **Shift+Klick** fügt zur Auswahl hinzu.
- Eine Infoleiste zeigt laufend: Länge der Auswahl, Anzahl der Konturen, Anzahl der Einstiche, offen oder geschlossen, Bounding Box.
- Beim Überfahren mit der Maus erscheint eine Vorschau mit Elementtyp, Länge, Radius und Layer.

### 2.2 Schnittgruppen (für unterschiedliche Bearbeitung im selben Bauteil)
- Eine Auswahl wird einer **Schnittgruppe** zugewiesen, zum Beispiel „Außenkontur“, „Innenkonturen“, „Gravur“ oder „Material B“. Jede Gruppe hat eine eigene Farbe.
- Jede Gruppe hat einen **eigenen Parametersatz**: Material, Stärke, Geschwindigkeit, Gas, Druck, Einstechzeit. Damit sind unterschiedliche Bearbeitungen und Materialien im selben Bauteil abgedeckt.
- **Automatische Vorgruppierung** als Vorschlag:
  - **Innen/Außen** über die Topologie (welche geschlossene Kontur in welcher liegt) [Sicher machbar]
  - **nach Layer oder Farbe** der DXF, denn viele Konstrukteure kodieren die Bearbeitung über Layer
- Nicht zu schneidende Elemente wie Bemaßung, Text, Schriftfeld, Mittellinien (Strichpunkt) und Schraffuren werden automatisch ausgeblendet. Einblenden geht per Layer-Liste.

### 2.3 Prüfungen, die Fehler vermeiden (Qualitätsampel)
- Doppelte oder überlappende Segmente (beheben oder ignorieren)
- Offene Konturen mit Spalt unter einer Toleranz (Hinweis „Kontur nicht geschlossen, Spalt 0,02 mm“)
- Sehr kleine Elemente (< 0,05 mm), meist Exportartefakte
- Einheit unbekannt (DXF `$INSUNITS = 0`) → Warnung, Annahme mm
- Außenmaß weicht von der Angabe in den Teiledaten ab (z. B. „Ronde D 25“) → Hinweis

---

## 3. Dateiformate: was realistisch ist

| Format | Machbarkeit | Genauigkeit | Maßstab | Anmerkung |
|---|---|---|---|---|
| **DXF** | Voll [Sicher] | Analytisch exakt | Einheit aus `$INSUNITS`, Modellbereich normalerweise 1:1 | Hauptformat. Blöcke/INSERTs mit Skalierung auflösen; ungleichmäßig skalierte Kreise werden zu Ellipsen. |
| **PDF** | Gut [Sicher] | Bézierkurven numerisch integriert; der Kreis aus 4 Béziers weicht ca. 0,03 % ab [Sicher] | **Nicht erkennbar** → Vorschlag + Kalibrierung | Pfade mit Transformationsmatrix (CTM) auslesen; Text- und Schraffurpfade filtern. |
| **AI** (ab CS) | Gut [Wahrscheinlich] | wie PDF | wie PDF | Moderne AI-Dateien enthalten einen PDF-kompatiblen Teil (Standard beim Speichern) → läuft über den PDF-Import. Ohne PDF-Kompatibilität: Fehlermeldung mit Anleitung. |
| **EPS** | Mittel | wie PDF | wie PDF | Braucht Ghostscript für EPS → PDF. **Lizenz: AGPL**, nicht mitliefern, sondern separat installieren lassen (siehe Abschnitt 6). |
| **DWG** | Später | exakt (nach Konvertierung) | wie DXF | Proprietäres Format; Umweg über den kostenlosen ODA File Converter (Lizenzbedingungen prüfen) oder die Bitte an den Kunden, DXF zu exportieren. |
| **SVG** | Nebenbei | wie PDF | `viewBox` + Einheiten | Kleiner Aufwand, nützlich. |
| STEP/IGES | Nein | – | – | 3D, außerhalb des Umfangs. |

### Maßstabserkennung im Detail
1. **DXF:** Einheit aus dem Header, Geometrie aus dem Modellbereich (dort 1:1). Layouts und Ansichtsfenster im Papierbereich werden ignoriert. → automatisch, zuverlässig [Sicher]
2. **Bemaßungen:** DXF-DIMENSION-Objekte enthalten das gemessene *und* das angezeigte Maß. Weichen sie ab (z. B. angezeigt 25, gemessen 50), ergibt sich der Maßstab 2:1. → automatischer Vorschlag [Sicher machbar]
3. **Schriftfeld-Text:** Erkennung von „M 1:2“, „Maßstab 2:1“, „Scale 1:1“ im Text (DXF und PDF). → Vorschlag [Wahrscheinlich, je nach Datei]
4. **Plausibilität:** Teil größer als die Platte, oder Außenmaß passt zu einem Standardmaßstab × Angabe in den Teiledaten. → Hinweis
5. **Kalibrieren (immer verfügbar):** Element anklicken, Sollmaß eingeben, das Programm berechnet den Faktor und rundet auf einen Normmaßstab, wenn er nahe liegt (1:1, 1:2, 2:1, 1:5, 5:1, 1:10 …).

---

## 4. Kalkulationsmodell (verbessert, aber Excel-kompatibel)

```
Je Schnittgruppe g:
  Schnittzeit_g   = Länge_g [mm] / v_g [mm/min] · 60          (je Stück)
  Einstechzeit_g  = Einstiche_g · t_Einstich_g                 (je Stück, Einstiche automatisch)
  Gaskosten_g     = (Schnittzeit_g + Einstechzeit_g) / 3600 · Gaspreis_g [€/h]

Je Stück:
  Laserzeit       = Σ_g (Schnittzeit_g + Einstechzeit_g)
  Preis Schneiden = Stundensatz_Schneiden / 3600 · Laserzeit
  Preis Takt      = Stundensatz_Takt / 3600 · Taktzeit_je_Stück
  Preis Nacharb.  = Stundensatz_Nacharb / 3600 · Nacharbeit_je_Stück
  Gas             = Σ_g Gaskosten_g

Je Auftrag:
  Platten         = AUFRUNDEN(Stückzahl / Stück_pro_Platte)
  Material        = Platten · EK_Platte · Faktor
  Fix             = Rüsten + Programmieren (optional)
  Gesamt          = Stückzahl · (Schneiden + Takt + Nacharb + Gas) + Material + Fix
  Preis/Stück     = Gesamt / Stückzahl
```

- **Excel-Modus** bildet die alte Rechnung exakt nach: Rechnung je Platte, ROUNDUP nach jedem Schritt. Zur Kontrolle während der Übergangszeit.
- **Stück pro Platte:** Version 1 nimmt die Zahl als Eingabe. Später optional eine Schätzung über Raster- oder Versatzanordnung mit Bauteilabstand. Echtes Nesting bleibt Sache der CAM-Software. [Vermutung: als Schätzung reicht das fürs Angebot]

### Dynamische Parameter (Gaspreis usw.)
- Alle Preise (Stundensätze, Gaspreise je Gasart, Materialpreise) liegen in einer **Parameterverwaltung mit Gültigkeitsdatum** („Gas N₂: 52 €/h ab 01.01.2027“).
- Jede gespeicherte Kalkulation **friert die verwendeten Parameter ein** (Snapshot). Alte Angebote lassen sich damit exakt reproduzieren, auch wenn der Gaspreis inzwischen gestiegen ist.
- Optional: Knopf „neu rechnen mit aktuellen Preisen“ samt Vergleich alt/neu.
- Die Schnittdaten-Tabelle (Blatt „Parameter“) wird einmalig importiert und ist danach im Programm pflegbar. Export nach Excel bleibt möglich.

---

## 5. Technische Architektur

**Empfehlung: Python 3.12 + PySide6 (Qt) als Desktop-App, ausgeliefert als Windows-Installer.** [Wahrscheinlich die beste Wahl]
Begründung: `ezdxf` ist die mit Abstand vollständigste DXF-Bibliothek (MIT-Lizenz, Splines, Blöcke, Bemaßungen). Qt bringt einen schnellen 2D-Canvas mit Zoom, Pan und Auswahl mit. Der Geometriekern lässt sich als reine Bibliothek ohne Oberfläche testen.

```
eve_xt/
  core/
    geometry/      Segment-Typen (Line, Arc, Bulge, Spline, Ellipse, Bezier), exakte Längen
    topology/      Konturbildung (Verketten), Innen/Außen, Duplikaterkennung
    importers/     dxf.py, pdf.py (inkl. AI), eps.py (über Ghostscript), svg.py
    scale/         Einheiten, Maßstabsvorschläge, Kalibrierung
    calc/          Kalkulationsengine (Excel-Modus + exakter Modus)
    params/        Parameter mit Gültigkeitsdatum, Schnittdatentabelle
  ui/              PySide6: Canvas, Auswahl, Gruppen, Kalkulationsformular
  storage/         SQLite (Parameter, Kalkulationen, Snapshots)
  export/          PDF-Kalkulationsblatt, Excel-Export
tests/
  golden/          Referenzdateien mit bekannten Sollängen
```

| Baustein | Bibliothek | Lizenz |
|---|---|---|
| UI | PySide6 | LGPL (für interne und kommerzielle Nutzung ok) |
| DXF | ezdxf | MIT |
| PDF/AI-Pfade | pdfminer.six oder pikepdf (mit eigenem CTM-Parser) | MIT / MPL-2.0 |
| EPS → PDF | Ghostscript (extern) | AGPL, **nicht mitliefern** |
| Geometrie (Innen/Außen) | shapely | BSD |
| Speicher | SQLite | Public Domain |
| PDF-Export | reportlab | BSD |
| Paketierung | PyInstaller + Inno Setup | GPL mit Ausnahme / frei |

**PyMuPDF wird bewusst nicht genutzt** (AGPL oder kostenpflichtig), obwohl es für PDF technisch bequem wäre.

---

## 6. Risiken & offene Entscheidungen

| Risiko | Bewertung | Gegenmaßnahme |
|---|---|---|
| Maßstab bei PDF/AI/EPS falsch | **Hoch**: falscher Preis um Faktor 2 oder mehr | Pflicht-Bestätigung, Badge, Kalibrierung, Plausibilitätsprüfung |
| Doppelte Linien in Kundendateien | Hoch, kommt häufig vor [Wahrscheinlich] | Automatische Erkennung, Bereinigung mit Hinweis |
| PDF-Export des Kunden löst Kreise in viele kurze Linien auf | Mittel: Länge minimal zu kurz (Sehne statt Bogen) | Warnhinweis bei vielen kurzen Segmenten; optional Bogen-Rückführung |
| Lizenzen (Ghostscript, PyMuPDF = AGPL) | Mittel, relevant **sobald das Programm verkauft oder weitergegeben wird** | Nur permissive Bibliotheken mitliefern; vor einem Verkauf rechtlich prüfen lassen |
| Parametertabelle mit Widersprüchen | Mittel | Bereinigung beim Import, eindeutiger Schlüssel |
| Nesting-Erwartung | Mittel: echtes Nesting ist ein eigenes Produkt | V1: Eingabe; später eine Schätzung |

**Validierung der Genauigkeit:**
1. Synthetische Testdateien mit bekannter Sollänge (Kreis D25 → 78,5398 mm, Rechteck, Langloch, Spline, Bulge-Polylinie, skalierte Blöcke), jeweils als DXF, PDF, AI und EPS.
2. 10–20 **echte Kundendateien** gegen die Schnittlänge, die die CAM- bzw. Lasersoftware anzeigt. Abnahmekriterium: Abweichung < 0,1 % je Datei.
3. Excel-Referenzfall (Abschnitt 1.1) als automatischer Test.

---

## 7. Umsetzungsphasen

| Phase | Inhalt | Ergebnis / Abnahme |
|---|---|---|
| **0 – Klärung** | Offene Fragen (Abschnitt 8), Beispieldateien sammeln, Parametertabelle bereinigen | Freigegebene Spezifikation |
| **1 – Kalkulationskern** | Engine (Excel-Modus + exakter Modus), Parameter mit Gültigkeitsdatum, einfaches Formular ohne Zeichnung | Steiff-Fall ergibt 62,43 € / 1,1561 € ✓ |
| **2 – DXF + Viewer** | DXF-Import, Canvas (Zoom/Pan), Klick → Länge, Konturbildung, Einstiche, Duplikat-Prüfung | Testdateien < 0,001 mm Abweichung ✓ |
| **3 – Gruppen & Verknüpfung** | Schnittgruppen, Innen/Außen-Automatik, Layer-Filter, Parameter je Gruppe → Kalkulation | Kunde-103-Ronde aus DXF → Preis automatisch ✓ |
| **4 – PDF / AI / EPS** | Pfadimport, Maßstabsvorschläge, Kalibrierung, Plausibilität | Gleiche Teile als PDF/DXF → gleiche Länge ✓ |
| **5 – Ausgabe & Betrieb** | PDF-Kalkulationsblatt, Speichern/Laden, Historie, Windows-Installer | Installierbar, im Echtbetrieb nutzbar ✓ |
| Später | DWG, Nesting-Schätzung, SVG, Mehrbenutzer/Netzwerk-DB | – |

---

## 8. Offene Fragen an dich

1. **Betriebssystem:** nur Windows, oder auch macOS?
2. **Rundung:** Soll das Programm dauerhaft Excel-kompatibel runden (ROUNDUP je Schritt) oder exakt rechnen und erst am Ende runden?
3. **Interpretation:** Stimmt es, dass Einstech-, Takt- und Nachbearbeitungszeit in der Excel Werte **je Platte** sind (108 s = 108 Einstiche à 1 s; 540 s = 54 × 10 s)?
4. **Geschwindigkeit:** Warum 500 mm/min im Blatt, wenn in der Tabelle für V2A 1 mm 1000 mm/min steht? Sicherheitsabschlag, anderer Laser oder Fehler?
5. **Gas:** Echte Kosten je Gasart (N₂/O₂/Luft) und Druck vorhanden, oder bleibt es vorerst bei einem Pauschalwert?
6. **Marge:** nur auf Material (wie bisher) oder auch auf Maschinen-/Lohnzeit?
7. **Nutzung:** nur intern, oder soll das Programm irgendwann verkauft bzw. weitergegeben werden? (Lizenzfrage)
8. **Beispieldateien:** 10–20 typische Kundendateien (DXF/PDF/AI/EPS) mit der Schnittlänge aus eurer Lasersoftware zum Abgleich.
9. **Mehrere Materialien im selben Bauteil:** Ist das ein Teil aus mehreren Lagen, oder dieselbe Zeichnung für mehrere Materialvarianten (Angebot A/B)?
