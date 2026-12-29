# Rhythmusbeurteilung und die Grenzen des P-Wellen-Nachweises

Dieses Dokument erklärt, wie der EDF-Analyzer zwischen Vorhofflimmern und gehäuften
Extrasystolen unterscheidet, und warum die Abwesenheit einer P-Welle in einer einzelnen
EKG-Spur aus dem EEG-Labor grundsätzlich nicht sicherbar ist.

Anlass war eine Aufnahme (10 min, Kanal POL X1, 825 R-Zacken), bei der die Oberfläche
„Vorhofflimmern · Grenzbereich" anzeigte, ein Drittel der RR-Intervalle verwarf und im
Poincaré-Plot ein propellerförmiges Muster zeigte. Der klinische Eindruck war Vorhofflimmern,
weil keine P-Welle abzugrenzen war. Die Messung sagt etwas anderes.

---

## 1. Die vier Stufen und was jede davon kann

| Stufe | Frage | Modul |
|---|---|---|
| ① Artefakte | Sind die Schläge echt? | `analysis/ecg_quality.py` |
| ② Vorhofflimmern | Wie unregelmäßig ist der Rhythmus? | `analysis/rhythm_screening.py` |
| ②b P-Welle | Gibt es organisierte Vorhofaktivität? | `analysis/p_wave_analysis.py` |
| ②c Form | *Wie* ist der Rhythmus unregelmäßig? | `analysis/poincare_morphology.py` |
| ③ Extrasystolen | Einzelne vorzeitige Schläge mit Pause? | `analysis/ectopy_detection.py` |

Stufe ② misst mit CosEn, **wie** unregelmäßig eine RR-Serie ist, nicht **wie** sie
unregelmäßig ist. Das ist der Grund für Stufe ②c: gehäufte Extrasystolen und Vorhofflimmern
können denselben CosEn-Wert erzeugen und sehen im Poincaré-Plot trotzdem völlig verschieden aus.

Wichtig für die Lesart von Stufe ②: Der Bereich −2,0 bis −1,4 ist **nicht** eine Vorstufe zum
Vorhofflimmern, sondern der Literaturbereich für *Sinusrhythmus mit Ektopie* (Median −1,7;
Sarkar et al., Physiol Meas 2015;36:1873). Ein Treffer dort spricht **für** Extrasystolen und
**gegen** Vorhofflimmern. Die Oberfläche sagt deshalb „eher Ektopie" und nicht „Grenzbereich".

---

## 2. Stufe ②c — warum die Form entscheidet

### Die Mechanik

Eine Extrasystole mit nachfolgender Pause erzeugt im Poincaré-Plot (RR_n gegen RR_n+1)
**genau drei** Punkte außerhalb der Hauptwolke, immer an denselben drei Stellen:

| # | Intervallpaar | Lage | Bedeutung |
|---|---|---|---|
| ① | normal → kurz | ~6 Uhr | der vorzeitige Schlag setzt ein |
| ② | kurz → lang | ~10 Uhr | Extrasystole, dann Pause |
| ③ | lang → normal | ~3 Uhr | nach der Pause zurück im Takt |

Der Grundrhythmus bleibt dazwischen regelmäßig, also bleibt eine dichte Zentralwolke stehen.
Ergebnis: Zentralwolke plus drei zentrifugale Arme — der Eindruck eines Propellers.

**Das trennscharfe Merkmal ist nicht die Streuung, sondern die Gleichheit der drei Arme.**
Jede einzelne Extrasystole setzt zwangsläufig genau einen Punkt in jedes der drei Felder. Bei
reiner Ektopie müssen die drei Zahlen deshalb nahezu gleich sein. Eine ungerichtete Wolke
besetzt dieselben Felder zufällig und damit ungleich.

Vorhofflimmern hat keinen Grundrhythmus, von dem abgewichen wird. Es gibt keine Zentralwolke
und keine ausgezeichneten Richtungen, sondern eine breite Wolke, die auch die Felder
kurz→kurz und lang→lang füllt — Felder, die isolierte Extrasystolen praktisch leer lassen,
weil auf eine Pause kein zweiter vorzeitiger Schlag folgt.

### Am Anlassfall gemessen

| Größe | Messwert | Lesart |
|---|---|---|
| Arm ① / ② / ③ | 141 / 140 / 135 Punkte | nahezu gleich — zwingend bei Ektopie |
| `arm_balance` | 0,96 | kleinster zu größtem Arm |
| Anteil der Außenpunkte in ①②③ | 90 % | gerichtet, nicht diffus |
| Felder kurz→kurz / lang→lang | 3 % | bei Vorhofflimmern besetzt, hier fast leer |
| Zentralwolke | 44 % | es gibt einen Grundrhythmus |
| Ektopie-Ereignisse | 148 (18 % der Schläge), alle schmaler QRS | supraventrikulär |
| CosEn-Median | −1,67 | Literaturwert für Sinus mit Ektopie: −1,7 |

### Belastbarkeit

Die Schwellen (`ARM_FRACTION_MIN`, `ARM_BALANCE_MIN`, `CENTRAL_FRACTION_MIN`,
`DIFFUSE_FRACTION_MIN`, `ARM_SHARE_OF_ALL_MIN`) sind an vier Aufnahmen kalibriert und im Modul
als **eigene Konvention** gekennzeichnet, nicht als Literaturwerte. Der „diffus"-Zweig hat
bislang nur die synthetische Fixture als Anker; vor Vertrauen darauf gehört ein echter
Vorhofflimmern-Fall durchgerechnet.

Zur Formenlehre allgemein: die Einteilung comet / torpedo / fan / complex geht auf Woo et al.,
Am Heart J 1992;123(3):704-710 zurück (bibliographisch belegt, Volltext nicht eingesehen). Sie
ist hier **nicht** implementiert, weil sie diese Frage nicht trennt — sie beschreibt Breite und
Komplexität, nicht Gerichtetheit. Lorenz-Plot-Detektoren implantierbarer Monitore arbeiten mit
einer ähnlichen Feldzählung: Sarkar, Ritscher, Mehra, IEEE TBME 2008;55(3):1219-1224.

---

## 3. Warum die Abwesenheit einer P-Welle nicht sicherbar ist

Das ist der methodisch wichtigste Abschnitt dieses Dokuments.

### Das Grundproblem

Stufe ②b richtet alle R-Zacken eines Fensters aufeinander aus und bildet ein Median-Ensemble
(Schlag-Summation, analog Signal-Averaged-ECG). Bei Sinusrhythmus hat die P-Welle eine feste
zeitliche Beziehung zum QRS und überlebt die Mittelung; Flimmerwellen sind zum R-Timing
unkorreliert und mitteln sich heraus. Gemessen wird nicht eine µV-Schwelle, sondern die
**Kohärenz**: wie stark jeder Einzelschlag im P-Fenster (−250 bis −60 ms vor R) mit dem
Ensemble korreliert.

Eine niedrige Kohärenz hat aber **zwei völlig verschiedene Ursachen**, die bis 12/2026 nicht
unterschieden wurden:

- **(a)** Es gibt keine an das QRS gekoppelte Vorhofaktivität. Das ist der gesuchte Befund.
- **(b)** Die Spur ist in ihren niederamplitudigen Anteilen zu verrauscht, um *irgendetwas*
  Reproduzierbares zu zeigen. Dann sagt die Zahl nichts über den Vorhof.

Beides sah im Ergebnis identisch aus — und in Fall (b) hätte `combine_with_pwave()` den
Vorhofflimmern-Verdacht **fälschlich verstärkt**.

### Das ST-Kontrollfenster

Die Unterscheidung ist einfach. Das ST-Segment direkt nach dem QRS (`CONTROL_WIN`, 70 bis
190 ms nach R) ist bei Sinusrhythmus wie bei Vorhofflimmern gleichermaßen fest an das QRS
gekoppelt — es gehört zur Kammererregung. Also:

- Kontrollfenster **sauber**, P-Fenster bricht ein → der Befund ist echt und P-spezifisch.
- Kontrollfenster bricht **mit ein** → es liegt an der Spur, nicht am Vorhof. Die
  Sicherheitsstufe wird nicht angehoben, und die Oberfläche sagt „nicht beurteilbar
  (rauschbegrenzt)" statt „P-Welle nicht abgrenzbar".

An 16 realen POL-X1-Aufnahmen gemessen, jeweils nur auf NN-Schlägen:

| Aufnahme | P-Fenster | Kontrollfenster | Lesart |
|---|---|---|---|
| Vergleichsgruppe (n=15), Median | 0,97 | 0,96 | Spur belastbar, P-Welle vorhanden |
| `CA1772WV breach.edf` | 0,24 | 0,97 | echter, P-spezifischer Befund |
| `CA1773EA arr.edf` (Anlassfall) | 0,37 | 0,49 | **Spur zu verrauscht, keine Aussage** |

### Was im Anlassfall ausgeschlossen wurde

Der Befund „keine P-Welle" wurde gegen vier naheliegende Erklärungen geprüft:

1. **Einstreuung der T-Welle des Vorschlags.** Bei kurzen Extrasystolen-Intervallen
   (375–500 ms) fällt die T-Welle des Vorschlags in das P-Fenster — tatsächlich bei 81 % der
   Extrasystolen, bei NN-Schlägen bei 0 %. **Erklärt nichts**: auf 362 reinen NN-Schlägen
   bleibt die Kohärenz bei 0,37 statt 0,35.
2. **Der Kanal kann keine P-Welle auflösen.** Widerlegt: POL X1 liefert in der
   Vergleichsgruppe Median-Kohärenz 0,97.
3. **Retrograde P-Welle hinter dem QRS** (junktionaler Rhythmus). Widerlegt: das
   Kontrollfenster ist mit 0,49 ebenso inkohärent (Vergleichsgruppe 0,96).
4. **Der Grundrhythmus ist in Wahrheit auch unregelmäßig.** Widerlegt: RMSSD nur über direkt
   benachbarte Zentralband-Intervalle 45,6 ms bei CV 4,0 % — Vergleichsgruppe Median 41,6 ms,
   CV 1,9 bis 8,5 %. Es gibt einen organisierten, regelmäßigen Schrittmacher.

Was bleibt: Diese Aufnahme hat das schlechteste Verhältnis von P-Amplitude zur Streuung der
Einzelschläge im ganzen Feld (1,82 gegen Median 3,72). Das QRS ist kohärent, alles daneben
nicht — das Muster von Rauschen, nicht von fehlender Vorhofaktivität.

### Die Regel

> **Eine nicht nachweisbare P-Welle ist kein Nachweis einer fehlenden P-Welle.**

Bei ~40 µV P-Amplitude gegen ~24 µV Schlag-zu-Schlag-Streuung liegt die P-Welle am
Sichtbarkeitslimit — für den Algorithmus **und** für das Auge. Eine einzelne, verrauschte
EKG-Spur aus dem EEG-Labor kann die Vorhofaktivität nicht klären. Dafür braucht es ein
12-Kanal-EKG.

Entscheidend ist: Die Rhythmusevidenz aus Stufe ②c (drei gleich besetzte Arme) und der glatte
Grundrhythmus sind **unabhängig von der P-Welle** gemessen. Sie tragen den Schluss allein.

---

## 4. Visualisierungen und was sie zeigen sollen

| Diagramm | Ort | Zweck |
|---|---|---|
| Poincaré mit markierten Armen | Rhythmus-Screening, bei Stufe ②c | macht die Mechanik ①②③ sichtbar statt sie nur zu behaupten |
| Ensemble-Schlag mit Streuband | Fenster-Navigator | zeigt, **ob** die Auslenkung im P-Fenster aus der Streuung der Einzelschläge herausragt |
| P-Fenster und ST-Kontrollfenster markiert | im selben Diagramm | macht die Rauschsperre nachvollziehbar |

Das Streuband ist der didaktische Kern: Verschwindet die Auslenkung im Band, ist eine P-Welle
in dieser Spur grundsätzlich nicht sicherbar. Das ist eine Aussage über die Messung, nicht über
den Patienten — und genau diese Unterscheidung war vorher im Befund nicht zu sehen.

---

## 5. HRV bei solchen Aufnahmen

HRV-Zeit- und Frequenzmaße sind über NN-Intervalle definiert — Abstände zwischen zwei normalen
Sinusschlägen. Eine Extrasystole und ihre Pause sind keine NN-Intervalle und müssen entfernt
werden; mit jedem entfernten Intervall wird die Reihe lückenhafter. Ab einem gewissen Anteil
misst das Ergebnis nicht mehr die autonome Modulation, sondern wie die Lücken gefüllt wurden.

Grenzen im EDF-Analyzer (`analysis/poincare_morphology.py`, eigene konservative Konvention):

| Anteil ausgeschlossener RR-Intervalle | Einordnung |
|---|---|
| bis 5 % | interpretierbar |
| über 5 % | eingeschränkt |
| über 15 % | **nicht verwertbar** |
| Verdacht auf Vorhofflimmern | **nicht verwertbar**, unabhängig vom Anteil |

Im Anlassfall waren 35,8 % ausgeschlossen. Die Seite zeigte danach SDNN 53,5 ms wie jeden
anderen Messwert; ungefiltert sind es 243,9 ms. Die Differenz ist allein die Bereinigung.
Zusätzlich war SD1 > SD2 (59 gegen 47 ms), was physiologisch nicht vorkommt.

Die 5-%-Grenze ist in der Praxis verbreitet, ließ sich aber in **keiner Primärquelle** belegen
(Task Force ESC/NASPE 1996, Eur Heart J 17:354-381, und Sassi et al., Europace 2015,
doi:10.1093/europace/euv015 nur bibliographisch bestätigt, Volltexte nicht eingesehen). Sie ist
deshalb im Code ausdrücklich als eigene Setzung benannt und wird nicht als Zitat ausgegeben.

**Ausgeschlossene Extrasystolen sind keine Artefakte, sondern echte Schläge.** Die Wortwahl
„verworfen" legt sonst nahe, es handle sich um Messfehler. Die Oberfläche sagt das ausdrücklich.

### Wo diese Prüfung greift — und wo sie es bis 29.12.2026 nicht tat

Die beiden unteren Zeilen der Tabelle standen bis zum 29.12.2026 **nur auf dem Papier**. Der
Aufruf lautete an der einzigen Stelle, die ihn überhaupt machte, `hrv_validity(_excl_pct)`:
`rhythm_verdict` und `ectopy_pct` waren implementiert und getestet, wurden aber nie übergeben.
Die Vorhofflimmer- und die Ektopie-Überstimmung waren damit wirkungslos. An der AFib-Fixture
griff die Sperre nur zufällig, über den Ausschlussanteil von 25,3 %. Hätte dort ein sauberes
Signal mit wenig verworfenen Intervallen vorgelegen, wäre „SDNN normal" stehen geblieben.

Zweitens prüften **PDF, Excel und der visuelle Report überhaupt nicht**. Sie benoteten
SDNN und RMSSD über `grade_hrv()` und färbten sie grün als „normal" — auch bei
Vorhofflimmern, in genau den Dokumenten, die Internisten vorgelegt werden.

Beides ist behoben. `hrv_validity_fuer_aufnahme()` in `analysis/poincare_morphology.py`
beschafft Rhythmusverdikt und Ektopieanteil selbst, damit keine Aufrufstelle sie vergessen
kann; `views/report.py::_compute_hrv()` beurteilt die Aufnahme **einmal** und liefert das
Ergebnis an Oberfläche, PDF und Export. In `pdf_report.py`, `report_export.py` und
`glory_report.py` hängt die Benotung an je einem Haken um `grade_hrv()` statt an 6 bis 11
Einzelstellen — eine vergessene Einzelstelle fällt sonst niemandem auf.

Ist eine Aufnahme nicht verwertbar, **bleiben die Zahlen stehen und die Benotung fällt weg**:
keine Zonenfarbe, Bewertung „nicht verwertbar", Referenztext „kein Normwertvergleich", dazu
die Begründung im Klartext. Die Zahl zu verschweigen wäre falsch — sie ist gerechnet und
jemand wird danach fragen. Sie als Messwert wie jeden anderen zu benoten, ist es auch.

Festgenagelt in `tests/test_kennwert_integritaet.py`: jedes Modul, das `grade_hrv()` aufruft,
muss die Verwertbarkeit prüfen, und kein Aufruf von `hrv_validity()` darf ohne
`rhythm_verdict`/`ectopy_pct` auskommen.

---

## 6. Befund des Anlassfalls

**Kein Vorhofflimmern.** Sinusrhythmus um 82/min mit gehäuften supraventrikulären
Extrasystolen (148 Ereignisse, 18 % der Schläge, alle schmaler QRS, nicht-kompensatorische
Pause). HRV dieser Aufnahme nicht verwertbar. Der P-Wellen-Befund ist rauschbegrenzt und trägt
nichts zur Rhythmusfrage bei — in keine Richtung.

Screening-Marker, keine Diagnose. Zur Klärung der Vorhofaktivität ist ein 12-Kanal-EKG
erforderlich.
