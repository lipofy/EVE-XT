# EVE-XT – Plan: Laser-Kalkulation mit Vektor-Import

Stand: 2026-12-09 (Version 2, nach Durchsprache der Excel) · Grundlage: Kalkulations-Excel
(Blätter „Berechnung“ und „Parameter“)

Vertrauensstufen: **[Sicher]** = geprüft/belegt · **[Wahrscheinlich]** = starke Schlussfolgerung ·
**[Vermutung]** = Annahme/Idee

---

## 1. Was die Excel bedeutet – Zeile für Zeile (geklärt)

| Zeile | Begriff | Bedeutung | Im Programm |
|---|---|---|---|
| 12 | EK Material (Platte) | Einkaufspreis einer Rohplatte | Eingabe je Kalkulation |
| 13 | Faktor / Marge | Aufschlag aufs Material: 1,30 = +30 % (kein „%“-Wert) | Eingabe, Vorgabe in den Einstellungen |
| 14 | Stück pro Platte | Teile je Rohplatte | **wird automatisch berechnet** (Nesting, Abschnitt 2) – manuell überschreibbar |
| 15 | Umfang pro Platte | Gesamtlänge **aller** Schneidlinien aller Teile auf der Platte (Außen- + Innenkonturen) [Sicher] | aus der Zeichnung × Stück/Platte |
| 16 | Schneidgeschwindigkeit | Vorschub in mm/min, hängt von Material + Stärke ab | aus den Schneidparametern (Abschnitt 3) |
| 18 | Schneidzeit | Umfang / Vorschub × 60 – **je Platte**, nicht je Stück [Sicher] | berechnet |
| 19 | Einstechzeit | 108 s = 54 Teile × **2 Einstiche** (Außenkontur + Bohrung) × **1 s** [Wahrscheinlich] | Einstiche zählt das Programm automatisch (jede Kontur = 1 Einstich) × Zeit **je Einstich** |
| 20 | Taktzeit | 540 s = 54 × 10 s. Stundensatz 40–60 € = **Personal**, nicht Maschine → Handhabung: Teile aus dem Restgitter lösen, entnehmen, ablegen, ggf. Platte einlegen [Wahrscheinlich] | aufgeteilt in **je Stück** (Vorgabe 10 s) + **je Platte** (Vorgabe 0 s) |
| 21 | Nachbearbeitung | 540 s = 54 × 10 s, z.B. Entgraten | je Stück (Vorgabe 10 s) |
| 23–25 | Stundensätze | Schneiden 130 €, Takt 60 €, Nacharbeit 60 € | Einstellungen, je Kalkulation änderbar |
| 30 | VK Material | **V**er**k**aufspreis Material = EK × Faktor (10 € × 1,3 = 13 €) [Sicher] | berechnet |
| 31 | Materialkosten [Gas, 40 €/h] | Gaskosten je Stunde Laserzeit (Schneiden + Einstechen); die 40 € stehen fest in der Formel | Gaspreis in den Einstellungen, je Gasart möglich (N₂/O₂/Luft) |
| 32 | GESAMT | Preis pro **Platte** | berechnet |
| 33 | „Kosten bei 3000 Stück“ | ist in Wahrheit nur **Preis pro Stück** = Gesamt / Stück pro Platte. Die 3000 gehen gar nicht in die Rechnung ein [Sicher] | Stückzahl-Feld → benötigte Platten, Auftragssumme, echter Stückpreis |

**Wichtig zur Einstechzeit:** Wenn ihr „2 Sekunden“ eintragt, muss klar sein, ob je **Stück** oder je
**Einstich**. Das Programm rechnet je Einstich. Bei der Ronde (2 Konturen) entsprechen 2 s je Stück = **1 s je
Einstich**. Wer hier 2 s eingibt, verdoppelt die Einstechzeit (216 s statt 108 s). [Sicher]

**Referenztest:** Mit den Excel-Werten liefert das Programm auf den Cent **62,43 € je Platte / 1,1561 € je
Stück** (automatischer Test, Excel-Rundungsmodus). [Sicher]

---

## 2. Stück pro Platte automatisch (Nesting)

- Plattenformate sind in den **Einstellungen** hinterlegt (Name, X, Y). Vorgabe: 300×200, 500×500,
  1000×500, 1250×2500, 1500×3000.
- Rand zur Plattenkante und Abstand zwischen den Teilen sind einstellbar (Vorgabe 5 mm / 5 mm).
- Das Programm probiert automatisch:
  1. **Raster** (Reihen × Spalten)
  2. **Versetzte Reihen**: jede zweite Reihe um ½ (auch ¼, ⅓, ¾) versetzt und so dicht wie möglich
     herangeschoben. Für Kreise ergibt das die dichteste Packung.
  3. jeweils **0° und 90° gedreht**
  Es nimmt die beste Variante und zeigt sie als Vorschau.
- Geprüft wird mit dem **echten Umriss**, nicht nur mit dem umschließenden Rechteck.
- **Beispiel Ronde D25 auf 300×200** (Rand 5, Abstand 5): Raster = **54 Stück** (genau der Excel-Wert),
  versetzt = **63 Stück (+17 %)**. [Sicher, per Test belegt] Ob 5 mm Abstand für euch passen, legt ihr fest.
- Grenzen: kein freies Nesting mit beliebigen Winkeln und keine Teile in Löchern anderer Teile. Das bleibt
  Aufgabe der Lasersoftware. Fürs Angebot reicht die Abschätzung. [Wahrscheinlich]
- Später möglich: Paar-Anordnung (jedes zweite Teil um 180° gedreht, gut für Dreiecke/L-Formen) und
  Restflächen mit gedrehten Teilen auffüllen.

---

## 3. Schneidparameter (Material, Stärke, Vorschub, Gas, Druck)

- **Zwei Quellen, beide gleichzeitig nutzbar:**
  1. **Im Programm**: anlegen, ändern, löschen (Dialog „Schneidparameter“). Gespeichert im Ordner
     `EVE-XT-Daten` neben dem Programm. Kopiert man den Programmordner auf einen anderen Windows-Rechner,
     sind die Parameter dabei.
  2. **Excel-Liste**: Jede Datei `Schneidparameter*.xlsx/.xls` im Programm- oder Datenordner wird beim
     Start automatisch gelesen. Weitere Excel-Dateien lassen sich in den Einstellungen hinzufügen. Die
     Spalten werden über die Überschriften erkannt (wie im Reiter „Parameter“).
- Vorbelegt sind die **44 Einträge aus eurem Reiter „Parameter“**.
- In der Kalkulation: **Material → Stärke → Parametervariante** (bei mehreren Einträgen, z.B. anderes Gas)
  auswählen. Vorschub, Gas, Druck und optional die Einstechzeit werden übernommen. Der Vorschub bleibt
  überschreibbar, eine Abweichung wird markiert („manuell, Liste: 1000“).
- Bereits bekannte Auffälligkeiten in der Liste: V2A 1,57 mm mit 450 **und** 250 mm/min; Gold 1 mm ohne
  Vorschub (das Programm warnt). [Sicher]
- Die Excel-Kalkulation nutzt 500 mm/min für V2A 1 mm, die Liste sagt 1000. **Die Liste gewinnt**, solange
  ihr den Wert nicht überschreibt. Das halbiert den Schneidanteil gegenüber der Excel. Bitte klären, welcher
  Wert stimmt. [Sicher]

---

## 4. Vektor-Import & Messen

| Format | Status | Genauigkeit | Maßstab |
|---|---|---|---|
| **DXF** | fertig | analytisch exakt (Linie, Kreis, Bogen, Bulge-Polylinie), Ellipse/Spline numerisch < 1e-7 mm | Einheit aus der Datei ($INSUNITS) → automatisch bestätigt |
| **PDF** | fertig | Bézierkurven exakt integriert (CAD-Kreise als Bézier: ±0,03 %) | **nicht in der Datei hinterlegt** → bestätigen oder kalibrieren |
| **AI** | fertig (PDF-kompatibel gespeichert = Illustrator-Standard) | wie PDF | wie PDF |
| **EPS** | fertig, braucht **Ghostscript** (kostenlos, separat installieren) | wie PDF | wie PDF |
| DWG | nein → bitte als DXF exportieren | – | – |

**Bedienung:** Datei ins Fenster ziehen oder öffnen.
- Klick = ganze Kontur, Alt+Klick = Einzelelement, Shift = hinzufügen/entfernen
- Rahmen ziehen = alles darin, Strg+A = alles; die Länge wird sofort angezeigt
- Rechtsklick = einer Schnittgruppe zuweisen

**Maßstab (1:1, 2:1, 1:2 …):**
- DXF: aus der Einheit, zusätzlich Prüfung über Bemaßungen (DIMLFAC, überschriebene Maßtexte) und
  Maßstabstexte („M 2:1“).
- PDF/AI/EPS: Vorschlag aus dem Text im Schriftfeld; sonst muss der Maßstab bestätigt werden. Eine rote
  Warnung bleibt sichtbar, bis das geschehen ist.
- Kalibrieren: Element mit bekanntem Maß anklicken → Sollmaß eingeben → Faktor. Liegt er nahe an einem
  Normmaßstab, wird darauf gerundet.
- Das Außenmaß wird immer groß angezeigt, als schnelle Plausibilitätskontrolle.

**Automatische Prüfungen:**
- Doppelte Linien werden entfernt (die häufigste Fehlerquelle bei Kundendateien).
- Überlappende Linien werden gemeldet.
- Offene Konturen werden mit Spaltmaß gemeldet.
- Strich-/Mittellinien und ausgeblendete Layer werden ignoriert.

**Schnittgruppen:** Außenkontur und Innenkonturen werden automatisch erkannt. Weitere Gruppen sind
möglich. Jede Gruppe kann eigene Schneidparameter haben (anderes Material/Stärke/Gas, eigener Vorschub)
oder „nicht schneiden“ (z.B. Gravur, Hilfslinien).

---

## 5. Kalkulationsmodell

```
Je Schnittgruppe g:   Schneidzeit_g = Länge_g × Stück/Platte / Vorschub_g × 60
                      Einstechzeit_g = Einstiche_g × Stück/Platte × Zeit je Einstich
                      Gas_g          = Gaspreis_g / 3600 × (Schneidzeit_g + Einstechzeit_g)
Je Platte:            Preis Schneiden = Satz_Schneiden / 3600 × (Σ Schneidzeit + Σ Einstechzeit)
                      Preis Takt      = Satz_Takt / 3600 × (Takt je Stück × Stück + Takt je Platte)
                      Preis Nacharb.  = Satz_Nach / 3600 × Nacharbeit je Stück × Stück
                      VK Material     = EK × Faktor
                      GESAMT          = Summe;  Preis/Stück = GESAMT / Stück pro Platte
Auftrag (optional):   Platten = AUFRUNDEN(Stückzahl / Stück pro Platte)
                      Gesamt  = Zeitkosten anteilig + Material (wahlweise volle Platten) + Fixkosten
```
- Rundung umschaltbar: **Excel-kompatibel** (Aufrunden nach jedem Schritt, Standard) oder **exakt**.
- Fixkosten je Auftrag (Rüsten, CAM-Programmierung) als optionales Feld, in der Excel bisher nicht
  enthalten.

---

## 6. Umsetzungsstand

| Phase | Inhalt | Stand |
|---|---|---|
| 1 | Kalkulationskern, Excel-Parität | ✅ fertig, getestet |
| 2 | DXF-Import, Anzeige, Klick-Messung, Konturen, Einstiche, Duplikate | ✅ fertig, getestet |
| 3 | Schnittgruppen, Innen/Außen, Layer-Filter, Parameter je Gruppe | ✅ fertig |
| 4 | PDF/AI/EPS, Maßstabsvorschläge, Kalibrierung | ✅ fertig (EPS nur mit Ghostscript) |
| 5 | Nesting mit Versatz, PDF-Kalkulationsblatt, Speichern/Laden, Windows-EXE | ✅ fertig (EXE über GitHub Actions) |
| 6 | **Abgleich mit echten Kundendateien** gegen die Lasersoftware | ⏳ braucht eure Dateien |
| später | Preise mit Gültigkeitsdatum/Historie, Paar-Nesting, DWG, Angebots-Vorlage mit Logo | offen |

---

## 7. Offene Punkte

1. **Vorschub V2A 1 mm:** 500 (Excel-Kalkulation) oder 1000 mm/min (Parameterliste)?
2. **Einstechzeit:** Ist 1 s je Einstich richtig (= 2 s je Ronde)? Bei dickerem Material länger → Spalte
   „Einstechzeit [s]“ in der Parameterliste pflegen.
3. **Taktzeit:** Ist meine Lesart richtig (Handhabung durch Personal)? Wenn das Einlegen der Platte dazu
   gehört, besser als „Taktzeit je Platte“ erfassen statt je Stück.
4. **Teileabstand / Rand** für das Nesting (Vorgabe 5 mm / 5 mm).
5. **Gaspreise je Gasart** (N₂ unter Hochdruck kostet deutlich mehr als Druckluft) [Wahrscheinlich].
6. **Testdateien:** 10–20 echte Kundendateien mit der Schnittlänge aus eurer Lasersoftware.
