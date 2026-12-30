# Changelog

Alle nennenswerten Änderungen an diesem Projekt werden hier dokumentiert.
Format angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.0.0/).

## [Unreleased]

### Behoben — die Trapezregel halbierte die Randbins jedes Bandes (30.12.2026)

`np.trapezoid` über eine **maskierte Teilmenge** gewichtet den ersten und letzten Stützpunkt
nur halb. Schneidet man ein Frequenzband aus dem Spektrum heraus, sind das genau dessen
Randbins — und weil benachbarte Bänder sich ihre Grenze teilen, fehlt diese halbe Leistung
zweimal. Gemessen: ein 20-µV-Sinus genau auf einer Bandgrenze (4, 8 oder 13 Hz) ergab 116,7
statt 200 µV², also **41,7 % zu wenig**.

Das Tückische daran: Über **alle** Bins zusammen stimmte die Gesamtleistung die ganze Zeit
(200,00 µV²). Der Fehler entstand erst beim Aufteilen und konnte deshalb in keiner
Gesamtprobe auffallen.

Der Fehler stand an **acht Stellen** in sechs Modulen — Bandleistung des EEG-Spektrums, der
Report-Seite und des A/P-Gradienten, die drei Banddefinitionen der Aperiodik-Auswertung, die
flattened power, sowie LF/HF der HRV im Welch- **und** im Lomb-Scargle-Pfad. Dort wiegt es
doppelt, weil LF und HF sich ihre Grenze bei 0,15 Hz teilen und das Verhältnis daraus
gebildet wird. Alle acht rechnen jetzt über `analysis/spectral.py::bandflaeche`, das die
Leistung mit der Bin-Breite aus `np.gradient` summiert — bei gleichmäßigem Frequenzraster
exakt `np.sum(psd[maske]) * df`, bei ungleichmäßigem (Lomb-Scargle) das Mittel der
Nachbarabstände.

**Wirkung an 16 echten Aufnahmen** (posteriores O1, ganze Aufnahme): Die absoluten
Bandleistungen steigen um 2,2 bis 6,9 % — das ist die bisher verlorene halbe Randleistung.
Die relativen Bandanteile verschieben sich um bis zu 1,4 Prozentpunkte, systematisch:
**Delta nach oben** (Median +0,48, maximal +1,36 Punkte), **Beta nach unten** (Median −0,25,
maximal −1,34), weil die steile 1/f-Flanke an beiden Delta-Rändern am meisten verlor. Der
Delta/Alpha-Quotient steigt im Median um 1,9 %, maximal um 6,7 %. Die Schätzung des Reviews
(rund 2 Prozentpunkte, Delta am stärksten) trifft damit in der Richtung und liegt in der
Höhe leicht darüber.

Ein struktureller Test hält den Zustand fest: `np.trapezoid` darf in `analysis/` und `views/`
nicht mehr auf einer maskierten Teilmenge auftauchen.

Damit sind **alle fünf Befunde des Reviews R8 behoben** (Punkte 1.9 bis 1.13 in
`docs/REVIEW_TRACKER.md`).

### Behoben — zwei RR-Bereinigungsketten, jetzt eine (30.12.2026)

Für dieselbe Aufnahme gab es zwei verschiedene Artefaktbereinigungen der RR-Reihe:
`analysis/ecg.py::build_rr_series` (3-stufig, > 20 % vom gleitenden Median) nutzten der
veröffentlichte MIT-BIH-Benchmark, die Spalte „artefaktkorrigiert" und die Hamilton-
Vergleichsspalte des Excel-Reports sowie zwei Seiten; `views/ecg_hrv.py::compute_rr`
(4-stufig, Hampel k=3 plus 25 % lokal) nutzten Oberfläche, PDF und Export.

Gemessen an acht echten Aufnahmen mit **identischen** R-Zacken (Zackenreihen bitgleich
geprüft, der Unterschied ist allein die Bereinigung): RMSSD-Abweichung bis 13,7 ms —
`CA17732P` 10,0 gegen 23,7 ms, also mehr als das Doppelte, und das ist der Unterschied
zwischen „deutlich reduziert" und „unauffällig". Ausschlussanteil 3,8 % gegen 23,1 %, bei
`CA17735R` 1,1 % gegen 12,8 %.

Kanonisch ist jetzt die Kette der Anwendung, als `analysis/ecg.py::rr_artefaktmaske`. Die
Zahlen der Oberfläche ändern sich dadurch nicht: an 16 echten Aufnahmen gegengeprüft, die
bereinigten RR-Reihen sind vor und nach dem Umbau **bitgenau identisch**.

Zwei Kriterien der alten Kette sind dabei nicht übernommen worden:

* **> 20 % vom gleitenden Median** — bei absoluter Arrhythmie weicht per Definition jeder
  Schlag stark vom Nachbarn ab, das Kriterium verwarf dort systematisch echte Schläge
  (bekannt aus dem Cross-Report-Abgleich vom 09.08.2026, SDNN +6,6 %).
* **Dropout ab 3 gleichen Werten in Folge** — das traf die **Quantisierung**, nicht den
  Dropout. Bei 200 Hz beträgt das RR-Raster 5 ms; `CA17732P` hat dadurch nur 71 verschiedene
  RR-Werte auf 1491 Intervallen und 25,2 % gleiche Nachbarn. 295 Intervalle galten als
  „Dropout", alle zwischen 740 und 850 ms, also rund um den RR-Median von 805 ms. Betroffen
  waren damit die **regelmäßigen** Aufnahmen, während Vorhofflimmern mit 111 verschiedenen
  Werten unberührt blieb — das Kriterium wirkte genau verkehrt herum. Die Schwelle liegt
  jetzt bei 12: In 16 echten Aufnahmen erreichen die Läufe höchstens 8, meist 5, ein echter
  Dropout ergibt Läufe von Dutzenden (synthetisch 40).

Zugleich zeigt die Abhängigkeit nicht mehr falsch herum: Der streamlit-freie Rumpf von
`compute_rr` liegt als `analysis/ecg.py::rr_aus_datei` in der Analyseschicht, `views` hält
nur noch den zwischengespeicherten Mantel. Zwei geduldete Schichtverstöße in
`tools/check_layering.py` sind damit gestrichen (7 → 5).

**Der MIT-BIH-Benchmark ist neu gerechnet** (`docs/BENCHMARK_HRV.md`,
`benchmarks/results/hrv_alle44.csv`, alle 44 Aufnahmen) und fällt **besser** aus als zuvor:
der Median des Betrags der Abweichung zwischen annotierten und detektierten Schlägen sinkt in
der arrhythmischen Gruppe von 5,75 auf 0,85 ms (SDNN) und von 5,95 auf 1,05 ms (RMSSD),
Aufnahmen mit über 10 ms RMSSD-Abweichung von 10 auf 2. Erklärbar: Das alte 20-%-Kriterium
verwarf in annotierter und detektierter Reihe unterschiedliche Intervalle — ein Teil dessen,
was als Detektionsfehler erschien, war der Ausreißerfilter selbst.

Beim Gegenlesen fiel zusätzlich auf, dass das dokumentierte Lehrbeispiel Aufnahme 121
(ΔRMSSD +73,1 ms) sich **nicht reproduzieren** lässt — weder mit der alten Kette (+0,7 ms)
noch mit der neuen (+0,5 ms), während die übrigen vier Ausreißer der alten Tabelle exakt
reproduzieren. Die Zahl stammt aus einem älteren Codestand. Die Aussage dahinter bleibt
richtig und wird jetzt von Aufnahme 108 getragen (sinusnah, 1,4 % nicht-normale Schläge,
ΔRMSSD +9,4 ms); die Korrektur steht im Benchmark-Protokoll.

### Behoben — Reports mittelten Spannungen statt Leistungsspektren (29.12.2026)

Die Spektrum-Seite mittelt die **Leistungsspektren** von O1 und O2 und begründet das im Code
ausdrücklich damit, dass sich gegenphasige Anteile sonst auslöschen. Die Reports mittelten
trotzdem die **Spannungen**: `analysis/glory_report.py` setzte `d["post"] = (o1 + o2) / 2`,
`analysis/report_export.py` und die Report-Seite ebenso, und darauf lief jeder quantitative
Wert. Der Report widersprach damit der Begründung, die das Projekt selbst dokumentiert.

Gemessen mit zwei 10-Hz-Signalen à 20 µV, Alpha-Bandleistung Oberfläche gegen Report:
0° → 200/200 µV², 45° → 200/170,7, 90° → 200/100, 135° → 200/29,3, **180° → 200/0**. Falsch
war allein der Report; angeglichen wurde deshalb der Report, nicht „vereinheitlicht".

Betroffen waren nicht nur die Bandleistungen: relative Bandanteile, Delta/Alpha und die
übrigen Verhältnisse, SEF95 und Medianfrequenz, der aperiodische Exponent, der
Alpha-Schwerpunkt, der Verlauf über die 60-s-Abschnitte und — seit demselben Tag — das
Gütemaß des Alpha-Peaks, das die epochenweise Streuung auf derselben Spur rechnete.

Der Fix trennt zwei Wege, statt das Spannungsmittel abzuschaffen:

* **Zeitsignal** (`d["post"]`): Rohkurve, Fensterwahl und die nichtlinearen Zeitbereichsmaße
  (Sample-/Permutationsentropie, LZC) brauchen eine Spur. Dort ist das Spannungsmittel richtig.
* **Spektrale Kennwerte**: laufen über die neue `analysis.spectral.psd_mittel` bzw. über
  `views.report._compute_bandpower`, das jetzt eine Kanalliste annimmt und die PSDs mittelt.
  Umgestellt sind `glory_report._collect`, `report_export._eeg_metrics`, die Report-Seite,
  `eeg_course.representative_course`, `spectral._epochen_gipfel` (Gütemaß) und
  `glory_report._best_alpha_window`. Letzteres bewertet den relativen Alphaanteil, suchte also
  auf einem phasenausgelöschten Mittel systematisch an den alphastarken Fenstern vorbei.

Die Spektrogramm-Heatmaps der Konsensus-Ansicht bleiben zeitgemittelt: sie zeigen den
Verlauf einer Spur, zwei Heatmaps je Seite wären schlechter lesbar, die Bildunterschrift legt
es offen, und aus ihnen wird kein Kennwert abgeleitet — alle Zahlen stammen aus `_fft_figure`.

**Nachkontrolle an den acht vom Nutzer gegengelesenen Aufnahmen** (die Güteeinstufung des
Alpha-Peaks durfte sich nicht ins Gegenteil drehen): keine einzige Einstufung kippt. Im besten
Alpha-Fenster bleiben alle acht gleich, die Streuung ändert sich um höchstens 0,23 Hz
(`CA1772PJ` 1,24 → 1,01). Über die ganze Aufnahme gerechnet ändert sich genau ein Fall, und
zwar **zugunsten des Nutzerurteils**: `CA1772PJ` — von ihm als „ja, Peak ~10 Hz" beurteilt —
hatte im Spannungsmittel überhaupt keinen Gipfel mehr („kein") und liefert jetzt 10,00 Hz mit
mäßiger Güte. Die Phasenauslöschung hatte dort den Gipfel getilgt, den der Nutzer sieht.

### Behoben — der Alpha-Peak bestätigte nur seine eigene Vorauswahl (29.12.2026)

`_peak_freq()` war ein `argmax` innerhalb der Bandmaske. Ein argmax liefert immer einen Wert,
und zwar immer einen aus dem Band: die Funktion konnte gar nichts anderes sagen als „Alpha
gefunden". Gemessen an synthetischen Signalen ergab ein 6-Hz-Theta ohne jedes Alpha „8,00 Hz",
eine Nulllinie ebenso, ein 3-Hz-Delta ebenso — und **weißes Rauschen ergab „12,00 Hz"**. Der
Rauschfall ist der gefährlichste und stand nicht im Review: eine plausible Zahl fällt
niemandem auf. Nachgelagerte Prüfungen halfen nicht, denn `glory_report._vorhanden()` siebt
nur NaN, und NaN entstand nur bei einem einzigen Bin im Band, also praktisch nie.

Ein Gipfel wird jetzt nur noch gemeldet, wenn es einen gibt. Zwei notwendige Bedingungen:

1. **Lokales Maximum**, geprüft im gesamten Spektrum statt nur innerhalb der Maske. Nur so
   bleibt ein verlangsamtes Alpha bei genau 8,0 Hz messbar — klinisch der wichtige Fall —
   während der monoton fallende Ausläufer eines Theta-Gipfels auffliegt. Daran scheitern
   Theta, Delta und die Nulllinie.
2. **Prominenz über 5,0** gegenüber dem beidseitigen Untergrund (klassisch: beidseits
   absteigen, bis die Kurve wieder über den Gipfel steigt). Daran scheitert weißes Rauschen,
   das sehr wohl lokale Maxima hat, nur eben keine ausgeprägten.

Die Schwelle ist zweifach kalibriert. Synthetisch über je 25 Rauschrealisierungen: ohne Alpha
höchstens 2,47, schwächstes noch echtes Alpha (2 µV Sinus in 15 µV 1/f-Untergrund) mindestens
24,58. Dann an 16 echten POL-Aufnahmen gegengeprüft, weil ein reiner Sinus die Prominenz
überschätzt — echtes Alpha ist ein breiter Buckel auf steigendem 1/f-Untergrund, keine Linie.
Dort liegen die Werte ebenfalls zweigeteilt: vier Aufnahmen mit kräftigem Alpha bei 12,5 bis
39,2, die übrigen bei 1,08 bis 3,22. Die Lücke deckt sich, 5,0 liegt in beiden.

**Nachtrag vom selben Tag, nach Gegenlesen durch den Nutzer an acht Aufnahmen:** die
Prominenzschwelle war falsch und ist wieder entfernt. Der Nutzer vergibt einen Alpha-Peak bei
einer Prominenz von 1,60 und verwirft bei 1,27 — die Bereiche überlappen, eine trennende Zahl
auf der Gipfelhöhe gibt es nicht. Fünf von acht Aufnahmen hätte die Schwelle zu Unrecht
verworfen. Auch die Streuung der Lage über die Epochen trennt nicht allein (1,10 bei „ja"
gegen 1,14 bei „nein").

Was trennt, sind die Gründe, die der Nutzer selbst nennt. Beide sind messbar, und beide
betreffen nicht den Gipfel, sondern die Aufnahme:

* **hochfrequente Störung** — „viel EMG-Artefakt, keine schönen Frequenzen". Anteil der
  Leistung über 25 Hz: die so beurteilte Aufnahme liegt bei 12,9 %, alle übrigen bei 0,7 bis
  2,7 %. Dasselbe Kriterium fängt weißes Rauschen (17 %), und zwar über eine physikalische
  Eigenschaft statt über eine gesetzte Gipfelhöhe.
* **Verlangsamung** — „sehr verlangsamtes EEG, da sollte kein Peak detektiert werden".
  Alpha/Theta: die so beurteilte Aufnahme liegt bei 0,34, alle als Alpha gelesenen bei ≥ 0,73.

Bleibt ein Gipfel übrig, wird er gemeldet **und bewertet** statt verworfen — das vom Nutzer
gewünschte Gütemaß. Es ist die Streuung der epochenweisen Gipfelfrequenz und bildet sein
Urteil ab: die Aufnahmen, die er „lehrbuchartig" und „verlässlich" nannte, liegen bei SD 0,27
und 0,35 Hz, die „schwer darstellbaren" bei 1,08 bis 1,22 Hz. Benotet wird nur bei „gut" oder
„mäßig"; bei „unsicher" steht die Zahl weiterhin im Report, aber ohne Normwertvergleich —
dieselbe Linie wie bei der HRV-Verwertbarkeit.

Damit stimmen alle 16 Prüffälle: acht synthetische und die acht vom Nutzer beurteilten
Aufnahmen. Die alphaspezifischen Gründe stehen in `alpha_peak()`, nicht in `_peak_freq()`,
das auch für Delta, Theta und Beta benutzt wird.

### Behoben — HRV wurde benotet, ohne zu prüfen, ob sie überhaupt definiert ist (29.12.2026)

HRV-Zeit- und Frequenzmaße sind über NN-Intervalle definiert. Bei Vorhofflimmern gibt es keine,
bei gehäuften Extrasystolen zu wenige. `hrv_validity()` kennt diese drei Gründe seit dem
01.12.2026 — der Ausschlussanteil, das Rhythmusverdikt und der Ektopieanteil. Nur wurde die
Funktion an der einzigen Stelle, die sie aufrief, mit **einem** davon aufgerufen:
`hrv_validity(_excl_pct)`. `rhythm_verdict` und `ectopy_pct` waren implementiert und in
`tests/test_poincare_morphologie.py` getestet, kamen in der Produktion aber nie an. Beide
Überstimmungen waren toter Code mit grünen Tests. An der AFib-Fixture griff die Sperre nur
zufällig, über 25,3 % ausgeschlossene Intervalle; bei sauberem Signal wäre sie stumm geblieben.

Schwerer wog der zweite Teil: **PDF, Excel und der visuelle Report prüften überhaupt nicht.**
Sie benoteten SDNN und RMSSD über `grade_hrv()` und färbten sie grün als „normal" — auch bei
Vorhofflimmern, also in genau den Dokumenten, die kardiologisch-internistischen Kollegen
vorgelegt werden. An einer realen Aufnahme mit Vorhofflimmern (18 von 19 Fenstern im
AFib-Bereich, CosEn −0,44) standen dort SDNN 87 ms und RMSSD 99 ms als unauffällige Messwerte.

Neu ist `hrv_validity_fuer_aufnahme()` in `analysis/poincare_morphology.py`: es beschafft
Rhythmusverdikt und Ektopieanteil selbst, damit keine Aufrufstelle sie vergessen kann.
`views/report.py::_compute_hrv()` beurteilt jede Aufnahme einmal und liefert das Ergebnis an
Oberfläche, PDF und Export — eine Quelle statt vier. In `pdf_report.py`, `report_export.py` und
`glory_report.py` hängt die Benotung jeweils an einem Haken um `grade_hrv()` statt an 6 bis 11
Einzelstellen; eine vergessene Einzelstelle fällt sonst niemandem auf.

Ist eine Aufnahme nicht verwertbar, bleiben die Zahlen stehen und die **Benotung** fällt weg:
keine Zonenfarbe, Bewertung „nicht verwertbar", Referenztext „kein Normwertvergleich", dazu die
Begründung im Klartext — im PDF als Hinweisabsatz, im Export als eigene Sektion
„HRV — Verwertbarkeit". Die Zahl zu verschweigen wäre falsch, sie ist gerechnet und jemand
fragt danach. Sie als Messwert wie jeden anderen zu benoten, ist es auch.

An echten Aufnahmen belegt: Vorhofflimmern → „nicht verwertbar", und die Begründung nennt jetzt
**zuerst** den Rhythmus statt nur den Ausschlussanteil.

### Hinzugefügt — Regressionstests gegen Kennwerte ohne geprüfte Vorbedingung (29.12.2026)

`tests/test_kennwert_integritaet.py`. Anlass ist ein externes Review (R8, siehe
`docs/REVIEW_TRACKER.md`), dessen fünf Befunde alle nachgemessen wurden und alle zutreffen.
Gemeinsamer Nenner ist kein Rechenfehler, sondern eine Zahl, die ausgegeben und benotet wird,
ohne dass die Vorbedingung geprüft ist: ein Alpha-Peak ohne Alpha, eine Leistung aus
gegenphasig ausgelöschten Kanälen, eine HRV aus einer Aufnahme, in der sie nicht definiert ist.

Die vier noch offenen Befunde (Tracker 1.9, 1.10, 1.12, 1.13) stehen dort als
`xfail(strict=True)` mit Messwert und Begründung. Wird einer behoben, schlägt der Test als
XPASS fehl — das ist der Hinweis, die Markierung zu entfernen, kein Fehlalarm. Dazu kommen
Tests, die den jeweiligen Mechanismus eingrenzen: dass die Gesamtleistung über alle Bins
stimmt und erst das Aufteilen verliert, dass gleichphasige Kanäle in beiden Rechenwegen
übereinstimmen und erst die Phase sie trennt, und dass die Alpha-Bandleistung die Fehlfälle
bereits sauber trennt.

Zwei Dinge dabei gelernt, die für künftige Testsignale gelten: Befund 1.10 divergiert bei 0°
Phasenversatz **nicht**, und Befund 1.12 zeigt sich an einem glatten synthetischen Sinus
überhaupt nicht — das 20-%-Kriterium wird dort nie gereizt. Erst mit 5 % Extrasystolen
divergieren die beiden Bereinigungen, also genau am klinisch relevanten Fall. Ein synthetisches
Testsignal muss den Fehlerfall wirklich treffen, sonst bestätigt der Test nur sich selbst.

### Behoben — eine verrauschte Spur verstärkte den Vorhofflimmern-Verdacht (01.12.2026)

Eine niedrige P-Wellen-Kohärenz hatte zwei nicht unterscheidbare Ursachen: fehlende, an das QRS
gekoppelte Vorhofaktivität — der gesuchte Befund — oder eine Spur, die in ihren
niederamplitudigen Anteilen überhaupt nichts Reproduzierbares zeigt. Im zweiten Fall hob
`combine_with_pwave()` die Sicherheitsstufe an, obwohl die Messung nichts über den Vorhof sagt.

Stufe②b messt jetzt zusätzlich ein **ST-Kontrollfenster** (70 bis 190 ms nach R). Das
ST-Segment gehört zur Kammererregung und ist bei jedem Rhythmus fest an das QRS gekoppelt:
bricht es mit ein, liegt es an der Spur. Dann bleibt die Sicherheitsstufe unverändert, und die
Oberfläche sagt „nicht beurteilbar (rauschbegrenzt)" statt „P-Welle nicht abgrenzbar".

An 16 realen POL-X1-Aufnahmen gemessen (nur NN-Schläge): Vergleichsgruppe (n=15) P-Fenster
Median 0,97 bei Kontrollfenster 0,96. `CA1772WV breach.edf` mit P 0,24 bei Kontrolle 0,97 ist
ein echter, P-spezifischer Befund und wird weiterhin als solcher gewertet. Der Anlassfall mit
P 0,37 bei Kontrolle 0,49 ist rauschbegrenzt — dort war die Anhebung falsch.

Dazu zwei neue Diagramme und `docs/RHYTHMUS_UND_PWELLE.md`, das die ganze Kette dokumentiert:
den Poincaré-Plot mit markierten Armen ①②③ und den Ensemble-Schlag mit Streuband über die
Einzelschläge sowie eingezeichnetem P- und Kontrollfenster. Das Streuband ist der Kern:
verschwindet die Auslenkung darin, ist eine P-Welle in dieser Spur grundsätzlich nicht
sicherbar — für den Algorithmus wie für das Auge. Eine nicht nachweisbare P-Welle ist kein
Nachweis einer fehlenden P-Welle.

Im Anlassfall wurden vier Alternativerklärungen geprüft und verworfen: Einstreuung der T-Welle
des Vorschlags (trifft bei 81 % der Extrasystolen zu, erklärt aber nichts — auf 362 reinen
NN-Schlägen bleibt die Kohärenz bei 0,37 statt 0,35), Unvermögen des Kanals (POL X1 liefert in
der Vergleichsgruppe 0,97), retrograde P-Welle hinter dem QRS (Kontrollfenster ebenso
inkohärent) und ein ebenfalls unregelmäßiger Grundrhythmus (RMSSD nur über benachbarte
Zentralband-Intervalle 45,6 ms bei CV 4,0 %, Vergleichsgruppe Median 41,6 ms — der
Grundrhythmus ist glatt). 15 neue Tests.

### Neu — Form der Punktwolke als eigene Stufe, und ein harter HRV-Vorbehalt (01.12.2026)

Anlass war eine Aufnahme, bei der die Seite „Vorhofflimmern · Grenzbereich" anzeigte und ein
Drittel der RR-Intervalle verwarf, während der Poincaré-Plot ein propellerförmiges Muster
zeigte: eine dichte Zentralwolke und davon abgehend drei Arme bei etwa 3, 6 und 10 Uhr.

Nachgemessen an dieser Aufnahme (10 min, POL X1, 825 R-Zacken): die drei Arme sind mit 141,
140 und 135 Punkten nahezu gleich besetzt und enthalten 90 % aller Punkte außerhalb des
Zentrums; die Felder kurz→kurz und lang→lang, die Vorhofflimmern füllt, halten 3 %. Das ist
die Signatur von Extrasystolen, nicht von Vorhofflimmern — jede einzelne Extrasystole mit
nachfolgender Pause setzt zwangsläufig genau einen Punkt in jedes der drei Felder, weshalb
die drei Zahlen gleich sein müssen. Die Ektopie-Erkennung fand hier 148 Ereignisse (18 % der
Schläge), alle mit schmalem QRS. Der CosEn-Median lag bei −1,67 und damit praktisch auf dem
Literaturwert für Sinusrhythmus mit Ektopie (−1,7).

- **Stufe②c — Form der Punktwolke** (`analysis/poincare_morphology.py`, neu): zählt die
  Besetzung eines 3×3-Rasters relativ zum Median-RR und unterscheidet „Zentralwolke mit drei
  gleich starken Armen" (Extrasystolen), „diffuse, ungerichtete Wolke" (mit Vorhofflimmern
  vereinbar) und „schmale Wolke". Eigene Evidenzquelle neben CosEn, das nur misst, WIE
  unregelmäßig eine Serie ist, nicht WIE sie unregelmäßig ist.
- **Das Label „Grenzbereich" ist weg.** Es stand unter der Überschrift „Vorhofflimmern" und
  las sich damit als Vorstufe zum Vorhofflimmern. Der Bereich −2,0 bis −1,4 ist aber der
  Bereich für Sinusrhythmus MIT EKTOPIE; ein Treffer dort spricht für Extrasystolen und gegen
  Vorhofflimmern. Jetzt: „eher Ektopie", mit entsprechend umgeschriebener Begründung.
- **HRV-Verwertbarkeit** wird auf der Seite EKG & HRV geprüft und benannt: über 5 %
  ausgeschlossener RR-Intervalle „eingeschränkt", über 15 % „nicht verwertbar". Im Anlassfall
  waren es 35,8 % — die Seite zeigte danach SDNN 53,5 ms, als wäre das ein Messwert wie jeder
  andere (ungefiltert 243,9 ms; die Differenz ist allein die Bereinigung). Ausgeschlossene
  Extrasystolen sind keine Artefakte, sondern echte Schläge; der Hinweis sagt das ausdrücklich.
  Die Zahlen werden weiterhin berechnet und angezeigt, aber nicht mehr kommentarlos.

Die Schwellen der Formerkennung sind an vier Aufnahmen kalibriert (der Anlassfall, die
synthetische VHF- und die synthetische Normal-Fixture, eine weitere reale Aufnahme) und als
eigene Konvention gekennzeichnet, nicht als Literaturwerte. Die 5-%-Grenze für ausgeschlossene
Intervalle ist in der Praxis verbreitet, ließ sich aber in keiner Primärquelle belegen und ist
deshalb im Code ausdrücklich als eigene, konservative Setzung benannt. Der „diffus"-Zweig hat
bislang nur die synthetische Fixture als Anker — vor Vertrauen darauf gehört ein echter
Vorhofflimmern-Fall durchgerechnet. 25 neue Tests.

### Behoben — Epochen-Navigation sprang auf Epoche 1 zurück (01.12.2026)

Auf der Seite EKG & HRV führte die untere Navigationsleiste (unter „QRS-Erkennung — aktuelle
Epoche mit erkannten R-Peaks“) beim Weiterklicken zurück auf Epoche 1 und blieb dort; im
EEG-Viewer trat dasselbe beim Epochenwechsel auf. Ursache: Streamlit bevorzugt bei gesetztem
Widget-`key` den gespeicherten Zustand gegenüber dem übergebenen `value`. Der Slider behielt
nach einem Knopfdruck seinen alten Wert, der Abgleich „hat der Nutzer den Slider bewegt?“
schlug deshalb an und überschrieb die gerade gewählte Epoche sofort wieder. Der Slider-Key
enthält jetzt die aktuelle Epoche; damit ist er nach jedem Wechsel ein neues Widget und
übernimmt `value`, während eine echte Slider-Bewegung weiterhin greift. Der Fehler bestand
seit 06/2026 (git blame) und war nicht durch die Polaritäts-Änderung entstanden.

### Behoben — EKG-Polarität war je nach Seite verschieden (26.11.2026)

Dieselbe Aufnahme erschien in der Kanal-Identifikation und im Rhythmus-Screening invertiert
(P- und T-Welle nach unten), im EEG-Viewer dagegen aufrecht. Ursache war nicht die Anzeige,
sondern die Entscheidung selbst: `detect_polarity_flip()` verglich die lokalen Extremwerte
auf dem Signal so, wie der Aufrufer es übergab. Hochfrequentes Rauschen hebt dabei das
Maximum an, ohne die breitere echte Auslenkung zu berühren — bei nahezu symmetrischem QRS
kippt die Entscheidung dadurch je nachdem, ob eine Stelle vor oder nach ihrem Anzeige-Bandpass
fragt. Die Entscheidung läuft jetzt immer über ein intern auf 0,5–40 Hz gefiltertes Signal.

Nachgeprüft über alle 92 lokal vorliegenden Aufnahmen mit POL X1: Genau eine ändert ihr
Ergebnis, und zwar zum Richtigen. Für alle anderen bleibt alles, wie es war.

### Neu — Aufnahmeunterbrechungen und unplausible EKG-Kanäle werden gemeldet (26.11.2026)

- **Aufnahmeunterbrechungen**: Vermerkt das Gerät eine Unterbrechung (`Recording Gap`), stehen
  die Aufnahmeteile im EDF trotzdem lückenlos aneinander. An jeder Naht entsteht ein
  künstlich verlängertes RR-Intervall, das im Tachogramm wie eine Asystolie aussieht. EKG/HRV
  und Rhythmus-Screening weisen jetzt darauf hin. An einem Routine-EEG mit vier solchen
  Lücken ergaben die ungefilterten Werte SDNN 140 ms statt 35,3 ms.
- **Unplausible EKG-Kanäle**: Weicht die aus den R-Zacken bestimmte Herzfrequenz um mehr als
  25 % von der QRS-Rate der Kanalklassifikation ab, erscheint ein Hinweis — typisch für
  Doppelzählung der T-Welle oder einen Kanal, der gar kein EKG führt.

Beide Hinweise ändern keinen berechneten Wert und keine Kanalwahl.

### Neu — „bester Grundrhythmus" und „Verlauf über die Aufnahme" getrennt ausgewiesen (03.10.2026, Review R7)

Die Reports rechnen Bandpower, Alpha-Gipfel und Ratios auf dem sauberen 60-s-Fenster mit dem
klarsten posterioren Alpha. Das beschreibt den bestmöglichen Grundrhythmus, ist aber nicht
repräsentativ: Phasen mit Müdigkeit oder Verlangsamung fallen heraus. Bisher stand das nur in
der Herkunftszeile.

- **Neues Modul `analysis/eeg_course.py`**: dieselben Kennwerte für jeden sauberen, nicht
  überlappenden 60-s-Abschnitt der Aufnahme, zusammengefasst als Median und 25.–75. Perzentil.
  Unter drei sauberen Abschnitten gibt es keine Aussage.
- **Tabellen-Report (PDF/Excel)**: neuer Abschnitt „EEG — Hauptfenster und Verlauf über die
  Aufnahme (posterior)". Er nennt das Hauptfenster mit Zeitangabe und Auswahlgrund, die Zahl
  der sauberen Abschnitte und stellt Hauptfenster und Verlaufsmedian nebeneinander (relative
  Bandanteile, Delta/Alpha, Alpha-Schwerpunkt).
- **Visueller Report**: Die Unterschrift des Spektrums nennt das Fenster mit Zeitangabe und
  den Alpha-Median über die sauberen Minuten.
- **Die bisherigen Werte ändern sich nicht** (78/78 Kennwerte identisch).
- Herkunftszeile: Die PSD-Epochenlänge wird jetzt aus der Abtastrate berechnet statt fest als
  „4 s" angegeben.

Dabei gefunden und behoben: Seit der Protokollierung vom 01.10. schrieb jeder Report zehn
Tracebacks ins Log, weil es für manche HRV-Werte (mittleres RR, pNN20, SD1 …) keine Normwerte
gibt. Das ist der erwartete Fall, kein Fehler, und wird nicht mehr protokolliert. Ein Test
stellt sicher, dass ein normaler Report keine Warnung ins Log schreibt.

Tests (`tests/test_eeg_verlauf.py`): konstruiertes Signal aus 5 min Alpha und 5 min Theta.
Das Hauptfenster liegt im Alpha-Teil, der Verlauf zeigt die Verlangsamung; Artefaktabschnitte
fallen heraus; zu wenige Abschnitte ergeben keine Aussage. Alle 122 Tests bestanden, Preflight
grün, alle zehn Seiten fehlerfrei.

Noch offen zu diesem Punkt: Der Verlauf erscheint bisher nur in den Reports, nicht auf der
Spektrum-Seite der App.

### Behoben — Spektralanalyse: Multitaper-Skalierung, Artefakt-Rückfall (02.10.2026, Review R7)

Ein externes Review der EEG-Spektralanalyse, alle Punkte im Code nachgeprüft. Übersicht aller
Reviews und offenen Punkte: [docs/REVIEW_TRACKER.md](docs/REVIEW_TRACKER.md).

- **Multitaper halbierte die absolute Leistung** (`analysis/spectral.py`): Die Verdopplung für
  das einseitige Spektrum fehlte. Ein 10-Hz-Sinus der Amplitude 10 ergab 25 statt 50 µV²; Welch
  war richtig. Betroffen war nur die absolute Leistung bei eingeschaltetem Multitaper (Spektrum-
  Seite, Methodenvergleich). Relative Anteile, Peak-, Median- und Kantenfrequenz waren nicht
  betroffen, die Reports nutzen den Multitaper nicht.
- **Keine saubere Epoche → trotzdem alle verwendet**: Waren mit eingeschaltetem
  Artefaktfilter alle Epochen über der Schwelle, rechnete `_compute_psd` auf allen Epochen
  weiter. Jetzt entsteht kein Spektrum, die Anzeige zeigt „—".
- **Dasselbe im visuellen Report** (`glory_report._clean_concat`, eigener Zusatzfund): War die
  ganze Aufnahme als Artefakt markiert, kam das ganze Signal zurück. Jetzt keine
  Spektralkennwerte, kein A/P-Gradient und keine Aperiodik.
- **Versteckter Absturz im visuellen Report**: Die Prüfung `v == v` sollte NaN aussortieren,
  ließ aber einen fehlenden Wert durch (`None == None` ist wahr). Ohne Alpha-Peak, also ohne
  O1/O2 oder ohne sauberes EEG, brach der Report mit `KeyError` ab. Gefunden durch den neuen
  Test.
- **Epochenlänge ausgewiesen**: nominal 4 s, aber höchstens 1024 Punkte, bei 500 Hz also
  2,05 s. Die Spektrum-Seite zeigt den tatsächlichen Wert, `docs/PREPROCESSING.md` ist
  korrigiert.

Tests: Sinusleistung bei Welch und Multitaper für 200/256/500 Hz, kein Spektrum ohne saubere
Epoche, Epochenlänge, `_clean_concat`, ganzer visueller Report bei komplett
artefaktbehafteter Aufnahme. Gegenprobe: ohne die Änderungen schlagen 7 Tests fehl.
Alle 116 Tests bestanden, Preflight grün, 78/78 Kennwerte identisch, alle zehn Seiten fehlerfrei.

### Betrieb — Ressourcengrenzen für den Container (01.10.2026)

Der Container lief ohne RAM- und CPU-Grenze. Jetzt gelten auf dem Server 2,5 GB RAM plus
1 GB Auslagerung und 1,5 von 2 CPU-Kernen, gesetzt per `docker update` ohne Neustart.
Gemessene RAM-Spitze über alle Seiten (32 Kanäle, 500 Hz):

| Aufnahme | Datei | Spitze |
|---|---|---|
| 20 min | 39 MB | 1,85 GB |
| 40 min | 77 MB | 2,40 GB |
| 90 min | 173 MB | 3,89 GB |

Eine 90-Minuten-Aufnahme braucht mehr RAM, als der ganze Server hat (3,8 GB). Ohne Grenze
hätte sie die anderen Dienste mitgerissen. Mit Grenze wird nur dieser Container beendet und
neu gestartet. Eine erste Grenze von 2 GB war zu knapp und wurde nach der Messung angehoben.

**Zu große Aufnahmen werden vor dem Laden abgelehnt** (`core/edf_validation.py`): Höchstens
30 Mio. Messwerte (Kanäle × höchste Abtastrate × Dauer, aus dem Header). Das entspricht etwa
31 min bei 32 Kanälen und 500 Hz oder 2 h bei 21 Kanälen und 200 Hz. Die Meldung nennt die
mögliche Dauer und was zu tun ist. Die Dateigrenze sinkt von 200 auf 100 MB, sie ist nur eine
grobe erste Schranke. Bisher hätte eine lange Aufnahme den Container beim Laden zum Absturz
gebracht. Zwei Tests (knapp darüber abgelehnt, knapp darunter angenommen); Gegenprobe: ohne
die Änderung schlagen beide fehl.

Der Healthcheck bleibt unverändert. Docker startet einen als „unhealthy" markierten
Container ohne Orchestrator nicht neu; ein aufwendigerer Check hätte also nur Rechenzeit
gekostet.

### Behoben — stille Fehler sichtbar, HRV im Report nach Kanalkorrektur, README-Validierung (01.10.2026)

- **Report-HRV nach Kanalkorrektur:** Die HRV-Zusammenfassung der Report-Seite wurde in der
  Sitzung gespeichert und nach einer Änderung der EKG-Kanäle nicht neu berechnet. Sie ist jetzt
  an Datei und EKG-Kanäle gebunden (`views/report.py`) und wird neu berechnet, sobald sich
  eines von beiden ändert.
- **Visueller Report zeigte „100 % sauber" bei fehlgeschlagener Artefakterkennung**
  (`analysis/glory_report.py`): Der Ersatzwert war 1.0. Jetzt zeigt das Diagramm grau „—" mit
  dem Text „Artefakterkennung fehlgeschlagen".
- **Stille Fehler:** 30 bisher stumme `except`-Zweige in 13 Dateien protokollieren den Fehler
  jetzt (`logger.warning(..., exc_info=True)`), auch im Aufräum-Thread. Ein unbemerkt
  fehlschlagender Aufräumlauf könnte sonst Uploads länger als 4 h liegen lassen. Die Ausgabe ist
  unverändert.
- **Zwei Fallen durch funktionslokales `import logging`** in `report_export.py` und
  `glory_report.py` entfernt. Ein solcher Import macht `logging` in der ganzen Funktion lokal und
  führt zu `UnboundLocalError`, wenn der Zweig mit dem Import nicht durchlaufen wurde.
- **README (DE/EN):** Der Hinweis „nicht klinisch validiert (z. B. MIT-BIH)" war veraltet. Er
  nennt jetzt die retrospektiven MIT-BIH-Benchmarks der drei EKG-Verfahren. Ausdrücklich bleibt
  stehen: keine prospektive klinische Validierung und keine annotierte EEG-Referenz.
- **Neue Regressionstests** (`tests/test_ergebnis_konsistenz.py`):
  - HRV wird nach Kanalkorrektur neu berechnet.
  - Kein `except` verschluckt einen Fehler still; Ausnahmen sind in einer Liste begründet.
  - `logging` wird nie funktionslokal importiert.
  - Der visuelle Report zeigt eine fehlgeschlagene Erkennung an.
  - Gegenprobe: Ohne die Änderungen schlagen 4 Tests fehl.

Prüfung:
- Alle Tests in `tests/`: 104 bestanden.
- Preflight grün.
- 78/78 Kennwerte identisch.
- Alle zehn Seiten fehlerfrei.

### Behoben — veraltete Exporte, Fehler als „100 % sauber", versteckte Cache-Eingaben (01.10.2026)

Vier Punkte aus dem dritten externen Review, alle im Code bestätigt. Die berechneten Werte
bleiben unverändert (78/78 Kennwerte identisch, alle zehn Seiten fehlerfrei); geändert hat sich,
was angezeigt bzw. als gültig angeboten wird.

1. **Visueller Report blieb nach Einstellungsänderungen stehen.** Wer Alter, Geschlecht oder
   Kanalzuordnung änderte und „Reports erzeugen" erneut klickte, bekam neue Tabellen-Reports,
   aber den alten visuellen Report — und dessen Knopf verschwand. Ein Fehler aus dem
   Knopf-Umbau vom August. Jetzt merkt sich jeder Export die Konfiguration (Datei, Alter,
   Geschlecht, pädiatrisch, Kanalkorrekturen), aus der er entstand: Tabellen-Reports bleiben
   abrufbar, werden bei Abweichung aber deutlich als veraltet markiert; ein nicht mehr
   passender visueller Report wird nicht mehr angeboten, der Knopf erscheint wieder; beim
   Neuerzeugen wird er verworfen.
2. **Eine fehlgeschlagene Artefakterkennung erschien als „0 Segmente, 100 % sauber".**
   `analysis/report_export.py` ersetzte jeden Fehler still durch eine leere Maske — ein
   technischer Fehlschlag wurde zur Qualitätsaussage. Weiterhin wird mit den unkorrigierten
   Werten gerechnet (die bleiben gültig), aber der Report sagt jetzt „Artefakterkennung
   fehlgeschlagen — keine Aussage über die Signalqualität", die Herkunftsangabe ebenso, und
   der Fehler landet mit Stacktrace im Server-Log.
3. **Vier gecachte Funktionen lasen die Kanalkorrekturen am Schlüssel vorbei** — alle auf
   „Erweiterte Analysen" (`_detect_all`, `_fooof_compare`, `_asym_compute`, `_mt_compare`).
   Nach einer Umklassifizierung zeigte die Seite weiter das alte Ergebnis. Das Review nannte
   eine Stelle; eine Suche über alle Zwischenspeicher fand vier, acht weitere waren bereits
   korrekt. Jetzt mit `overrides_key` wie auf den übrigen Seiten.
4. **Zwei Altersvorgaben.** Der Report-Export setzte ohne Angabe 50 ein, die Oberfläche seit
   August 52. `STANDARD_ALTER` liegt jetzt einmal in `analysis/hrv_reference.py` und wird von
   beiden benutzt.

`tests/test_ergebnis_konsistenz.py`: je ein Test pro Punkt, alle vier schlagen ohne die
Behebung fehl; dazu eine Gegenprobe, dass der Normalfall unverändert aussieht, und eine neue
Ratsche — jede gecachte Funktion, die Kanalkorrekturen oder den Session-State liest, muss sie
als Parameter im Schlüssel tragen (die Unterstrich-Ratsche erkennt diese Klasse nicht).
100 Tests, Preflight grün.

### Geändert — Performance: schnellere Klicks, begrenzter Speicher (01.10.2026)

Anlass: Rückmeldung „läuft online langsam, bleibt hängen, nicht mehr so smooth wie zu Beginn".
Eigenes Review, gemessen in einer Umgebung, die Paket für Paket dem Server entspricht; der
Server rechnet dabei rund **4× langsamer** als ein aktueller Mac (gleiche Berechnung 4,2 s statt
1,1 s). Drei Ursachen, drei Schritte — **alle berechneten Werte bleiben unverändert** (geprüft).

**1. Sample Entropy und LZC wurden bei jedem Klick neu gerechnet.** Streamlit führt die Seite
bei jeder Interaktion neu aus; beide Maße liefen ungecacht im Seitenaufbau (`eeg_spectrum.py`,
`report.py`, `ecg_hrv.py`). Jetzt über `core.shared.sampen_cached` / `lzc_cached`
zwischengespeichert, mit dem **Inhalt des Signals** als Schlüssel — ein anderes Signal ergibt
zwingend einen anderen Schlüssel, Vertauschungen sind damit ausgeschlossen. Ergebnisse
identisch zur ungecachten Rechnung (Stichproben beider Fixtures), Verwechslungsprobe bestanden.

| Seite, jeder Klick | vorher (Mac) | nachher (Mac) | live hochgerechnet |
|---|---|---|---|
| EEG-Spektrum | 2,42 s | 0,55 s | ≈ 10 s → ≈ 2 s |
| Report | 2,41 s | 0,27 s | ≈ 8 s → ≈ 1 s |

**2. Die Seitenleiste hielt je Sitzung eine Vollkopie der Aufnahme.** Für vier Anzeigen (Dauer,
Kanalzahl, EKG, Hyperventilation) lag das komplette Dict samt Datenmatrix im Session-State —
und weil `st.cache_data` Kopien ausgibt, war das je aktiver Sitzung eine zusätzliche Kopie.
Jetzt nur noch die vier Angaben: **20 MB → ≈ 0** pro Sitzung (Fixture), Anzeige unverändert.

**3. Kein Zwischenspeicher hatte eine Grenze.** Jeder Upload legte in allen rund 20 Speichern
neue Einträge an, gemessen **+50 MB je Upload**, freigegeben erst durch einen Neustart — auch
lange nachdem die Datei gelöscht war. Jetzt haben alle 22 `st.cache_data` eine Lebensdauer von
4 h (= Lebensdauer der Datei, `core/cleanup.py: CACHE_TTL_S`) und eine Höchstzahl an Einträgen
(4 für die beiden Speicher mit voller Datenmatrix, 32 sonst). Fällt ein Eintrag heraus, wird neu
gerechnet — langsamer, nie falsch. Gemessen über 9 Uploads: Speicher **pendelt sich bei
rund +185 MB ein** statt linear weiterzuwachsen.

Absicherung: `tests/test_cache_isolation.py` prüft jetzt zusätzlich, dass **jeder**
Zwischenspeicher `ttl` und `max_entries` hat. 95 Tests grün, Preflight grün.

Noch offen aus demselben Review (siehe „Bekannt, noch offen"): Epochen-Filterung im
EEG-Viewer, doppeltes Einlesen der EDF auf zwei Seiten, stillschweigend geschluckte Fehler.

### Behoben — Zwischenspeicher konnten Aufnahmen und Reports verschiedener Patienten vertauschen

**Schwerwiegend.** Streamlit lässt Funktionsparameter mit führendem Unterstrich (`_x`) beim
Bilden des Cache-Schlüssels weg. An vier Stellen fehlte dadurch die Aufnahme im Schlüssel — und
weil die Zwischenspeicher prozessweit gelten, wirkte das **über Sitzungen und Nutzer hinweg**:

| Stelle | Folge |
|---|---|
| `core/shared.py::get_filtered_eeg` (EEG-Viewer) | Schlüssel nur aus Kanalbelegung, Abtastrate, Filter: zwei Aufnahmen vom selben Gerätetyp bekamen dieselbe gefilterte Matrix — **der Viewer konnte das EEG eines anderen Patienten zeigen** |
| `views/report.py::_export_bytes` (PDF, Excel, Manifest) | **alle** Parameter mit `_`, Schlüssel leer: jeder Nutzer bekam den **ersten Report seit dem letzten Neustart**, unabhängig von Datei, Alter, Geschlecht |
| `views/report.py::_glory_bytes` (visueller Report) | ebenso |
| `views/artifact_selection.py::_export_corrected` | ebenso, zusätzlich wurde die Artefaktmaske ignoriert |

Reproduziert mit den beiden Fixtures, die genau diese Konstellation haben (gleiche
Kanalbelegung und Abtastrate, verschiedene Signale). Im Code **seit der ersten Version
(17.06.2026)**. Der Viewer-Fall wurde von einem externen Review gefunden, die drei Report-Fälle
von der daraufhin gebauten Ratsche — ein zweites, unabhängiges Review kam zum selben Ergebnis.

**Korrektur einer früheren Meldung:** Der User-Fund vom August („es werden alte Reports
genommen") wurde damals als behoben gemeldet — repariert war aber nur der Session-State, nicht
dieser Zwischenspeicher. Der damalige Test prüfte mit nur einer Datei und konnte den Fehler
deshalb nicht sehen.

Behebung: Die Aufnahme steht jetzt im Schlüssel (`datei_id` beim Viewer, Parameter ohne
Unterstrich bei den Exporten). Bei den Exporten gehören zusätzlich die manuellen
Kanalkorrekturen in den Schlüssel, weil die Funktionen sie aus dem Session-State lesen — ohne
sie bekam man nach einer Umklassifizierung einen veralteten Report.

`tests/test_cache_isolation.py` sichert das dreifach ab: der Viewer mit zwei Aufnahmen, zwei
Nutzer erzeugen nacheinander Reports im selben Prozess (geprüft über die SHA-256 der Datei im
Manifest), und eine Ratsche über **alle** Zwischenspeicher, die jeden ungehashten Parameter ohne
Datei-Kennung daneben meldet. Ohne den Fix schlagen alle drei fehl.

Beim Deploy wird der Zwischenspeicher durch den Container-Neustart vollständig geleert — bereits
vertauschte Einträge überleben ihn nicht.

### Bekannt, noch offen — weitere Befunde aus dem Performance- und Architektur-Review (01.10.2026)

Zwei externe Reviews, von uns im Code nachgeprüft. Noch nicht behoben, in absteigender Wichtigkeit:

- **Ergebnisse bei geänderten Einstellungen — teilweise behoben** (01.10.2026: Exporte,
  Erweiterte Analysen, Report-HRV, siehe oben). Weiter offen: ein gemeinsamer
  Ergebnisschlüssel für alle Seiten.
- **Fehler als unauffälliges Ergebnis — für die Artefakterkennung behoben** (siehe oben).
  Allgemein fehlen unterscheidbare Ergebniszustände (erfolgreich, zu wenig Daten, nicht
  verfügbar, fehlgeschlagen).
- ~~**Speicher wächst mit jedem Upload.**~~ Behoben am 01.10.2026, siehe „Geändert —
  Performance" oben.
- ~~**Fehler werden stillschweigend geschluckt.**~~ Behoben am 01.10.2026 (30 Stellen
  protokollieren jetzt, per Test abgesichert). In der Oberfläche fehlen solche Werte weiterhin
  ohne Begründung (siehe Ergebniszustände oben).
- **Der EEG-Viewer filtert bei jeder Filteränderung die ganze Aufnahme**, obwohl nur eine Epoche
  angezeigt wird. Beschleunigung nur mit ausreichend Randdaten und Vergleichstest gegen den
  Ganzaufnahme-Filter, sonst entstehen Randartefakte.
- **Mehrere Seiten laden die EDF erneut vollständig** in eigenen Zwischenspeichern.
- **RAM-Bedarf etwa 10× Dateigröße** (Messung siehe „Betrieb" oben): Daten als float64
  und mehrfach kopiert. Hebel: float32, weniger Kopien. Erst mit Vergleich der 78 Kennwerte.
- **Kanalprüfung langsam** (User-Fund 01.10.2026): `channel_report.py` baut für jeden Kanal
  die Signalvorschau (Plotly) samt Kennwerten und Bedienelementen, auch wenn der Bereich
  zugeklappt ist, denn Streamlit rendert den Inhalt eines Expanders immer. Bei 25–30 Kanälen
  entstehen so ebenso viele Diagramme, und nach jedem Korrektur-Klick wird alles neu gebaut.
  Abhilfe: die Vorschau erst auf Klick erzeugen. Die Ergebnisse bleiben dabei gleich.
- **Herkunftsangaben unvollständig:** Der Fingerabdruck enthält nur die Anzahl der
  Artefaktsegmente, nicht ihre Grenzen, und keine Kanalkorrekturen.
- **Schichtung:** `analysis/` greift an einigen Stellen noch auf `views/` zu (bekannte, per
  `tools/check_layering.py` begrenzte Altlast); manche gecachte Funktionen lesen versteckt den
  Session-State.
- **Betrieb:** Container ohne RAM-/CPU-Grenzen, Healthcheck prüft nur „antwortet", Host braucht
  Kernel-Updates und Neustart, Abhängigkeiten ohne Lock-Datei.

### Behoben — „EKG & HRV" stürzte bei sehr kurzen Aufnahmen ab

Mit einer kurzen EDF-Datei brach die ganze Seite mit
`TypeError: 'NoneType' object is not subscriptable` ab (User-Fund 2026-09-29). Unter
20 RR-Intervallen liefert die Frequenzanalyse bewusst kein Ergebnis — eine HRV-Spektralanalyse
braucht Minuten, nicht Sekunden. Der Code vermerkte selbst, dass das „überall abgefangen werden"
muss; die Tabelle für den Excel-Export griff trotzdem blind auf `fd["lf_power"]` zu. Und weil sie
bei jedem Öffnen der Seite gebaut wird, riss sie die gesamte Seite mit.

Fehlende Frequenzwerte ergeben jetzt eine leere Zelle statt eines Absturzes. Alle übrigen Zugriffe
auf die Frequenzanalyse in dieser Seite waren bereits abgesichert (geprüft).
`tests/test_kurze_aufnahme.py` kürzt die Fixture auf 12 Sekunden und rendert die Seite; ohne den
Fix schlägt der Test mit genau der gemeldeten Meldung fehl.

### Bekannt, noch offen — Navigation auf dem iPhone hängt (Ursache nachgewiesen)

**Symptom:** Auf dem iPhone (Safari/WebKit) lässt sich eine Datei laden und die
Kanal-Identifikation öffnen; danach öffnet sich über die Seitenleiste keine weitere Seite mehr
(EEG-Viewer, EKG & HRV, …). Einmal blieb schon nach der Passworteingabe die Weiterleitung aus.
Kein Eintrag im Server-Log, keine Fehlermeldung — die Verbindung hängt still. **Im
Desktop-Browser läuft dieselbe Version einwandfrei.**

**Ursache:** Streamlit hat mit **Version 1.57** seinen Webserver von tornado auf
uvicorn/starlette umgestellt (1.53–1.56 lieferten beide mit, ab 1.57 nur noch den neuen). Mit
dem Wechsel auf Python 3.12 am 30.08.2026 kam Streamlit 1.62 und damit der neue Webserver auf
den Server.

**Nachweis (29./30.09.2026):** Dieselbe App, identische Pakete bis auf die Streamlit-Version,
lokal im WLAN, am echten iPhone geprüft — ohne Proxy, ohne Caddy dazwischen:

| Streamlit | Webserver | iPhone |
|---|---|---|
| 1.50 | tornado | ✅ |
| 1.56 | tornado (letzte Version damit) | ✅ |
| 1.57 | uvicorn (erste Version nur damit) | ❌ |
| 1.62 (live) | uvicorn | ❌ |
| 1.64 (neueste) | uvicorn | ❌ |

Ausgeschlossen wurden vorher: unser Code, die Bibliotheken ausser Streamlit (Paket-für-Paket-
Abgleich per `pip freeze`), Server-Last, Speicher, die Caddy-Konfiguration. Eine
iPhone-Emulation mit WebKit (Playwright) zeigte den Fehler **nicht** — aussagekräftig war nur
das echte Gerät.

**Mögliche Lösung, geprüft, bewusst noch nicht umgesetzt:** Streamlit auf 1.56.0 festschreiben.
Am Desktop gegengeprüft: alle Tests grün, `tools/versionsvergleich.py` 78 von 78 Kennwerten
identisch, alle zehn Seiten und die Report-Erzeugung fehlerfrei. Nicht umgesetzt, weil die
Desktop-Version Vorrang hat und ein Versionswechsel dort das einzige Risiko wäre; die
iPhone-Nutzung ist ein Zusatz. Wird später gesondert angegangen.

**Öffentlich bekannt? (Recherche 30.09.2026):** Genau dieses Fehlerbild — Navigation auf iOS
hängt ab 1.57 — ist in den Streamlit-Issues und im Forum **nicht beschrieben**; der offizielle
Feedback-Thread zum neuen Webserver ([#13600](https://github.com/streamlit/streamlit/issues/13600))
enthält keine iOS-Meldungen. Verwandt, aber nicht dasselbe:
[#13326](https://github.com/streamlit/streamlit/issues/13326) (iOS 26 Safari rendert Streamlit
1.52 gar nicht — anderes Symptom, alter Webserver),
[#8334](https://github.com/streamlit/streamlit/issues/8334) (Seitenleisten-Knopf verschwindet
auf dem Handy nach Tastatureingabe),
[#12108](https://github.com/streamlit/streamlit/issues/12108) (WebSocket-Abbrüche je nach
Ping-Intervall). Ein eigener Issue-Bericht bei Streamlit wäre sinnvoll.

### Geändert — Basis-Image auf Python 3.12

Python 3.9 hat im Oktober 2025 sein Lebensende erreicht und erhält keine Sicherheitsupdates
mehr. Das Image lief bis dahin darauf; der Kommentar im Dockerfile („3.9 wegen MNE, bewusste
Wahl gegen FSL-Python 3.12") bezog sich auf die lokale Entwicklungsumgebung, in der FSL ein
eigenes Python mitbringt — für den Container galt er nie.

**Nicht die Python-Version war das Risiko, sondern was sie nach sich zieht.** Auf 3.9
installierte pip `numpy 2.0.2` — die letzte Version mit 3.9-Rädern. Auf 3.12 kommen deutlich
neuere Fassungen, und damit möglicherweise andere BLAS-Pfade und FFT-Implementierungen. Die
Ground-Truth-Tests hätten eine systematische Verschiebung um wenige Promille nicht
zwangsläufig gemeldet: Sie arbeiten mit Toleranzen. Aufgefallen wäre so etwas erst, wenn
zwei Befunde derselben Aufnahme aus verschiedenen Monaten nebeneinanderliegen.

Deshalb neu: `tools/versionsvergleich.py` erhebt die Kennwerte beider Fixture-Aufnahmen —
Spektralbänder, aperiodischer Fit, Entropien, R-Zacken, HRV in Zeit- und Frequenzdomäne — und
vergleicht zwei Umgebungen zahlenweise, mit Einordnung der relativen Abweichung.

Ergebnis des Wechsels:

| | vorher | nachher |
|---|---|---|
| Python | 3.9.25 | 3.12.11 |
| numpy | 2.0.2 | 2.5.2 |
| scipy | 1.13.1 | 1.18.1 |
| mne | 1.8.0 | 1.12.1 |

**78 von 78 Kennwerten identisch** — nicht innerhalb einer Toleranz, sondern gleich. Dazu 90
bestandene Tests (5 übersprungen: optionale Abhängigkeiten) und ein grüner Preflight.

Beim Bau des Vergleichsskripts fiel ein Fehler auf, der es wertlos gemacht hätte: Gerundet
wurde zunächst auf neun *Nachkomma*stellen. MNE liefert Daten in Volt, Bandleistungen liegen
damit bei ~1e-11 — sie wurden glatt zu `0.0`, und der EEG-Teil des Vergleichs hätte
zuverlässig „keine Abweichung" gemeldet, ohne je etwas gemessen zu haben. Jetzt neun
*signifikante* Stellen, unabhängig von der Größenordnung.

Die CI testet nur noch 3.12 (vorher 3.9 und 3.12). Damit entfällt auch der Grund, weshalb die
Abhängigkeiten nicht exakt gepinnt werden konnten — überall läuft nun dieselbe Version.
Exakte Pins wären für die Reproduzierbarkeit das Bessere, sind aber ein eigener Schritt und
noch nicht vollzogen.


### Behoben — EDF-Upload auf iPhone/iPad war blockiert

`st.file_uploader(..., type=["edf"])` übersetzt Streamlit intern in ein HTML
`accept=".edf"`. iOS Safari kennt der Dateiendung `.edf` keinen Dokumenttyp zu und graut die
Datei im Dateipicker aus — **bevor** sie überhaupt an die App übergeben wird. Kein
Streamlit-Bug, sondern iOS' Dateityperkennung; auf Desktop-Browsern fiel es nie auf, weil die
dort deutlich großzügiger sind.

Der Typfilter ist entfernt. Die eigentliche Prüfung übernahm ohnehin schon
`core/edf_validation.py` direkt nach dem Upload — falsche Dateien werden weiterhin mit klarer
Fehlermeldung abgewiesen, nur einen Schritt später als vorher. Kein Sicherheitsverlust, nur
ein anderer Zeitpunkt der Prüfung. Bestätigt per Live-Test vom iPhone.

### Geändert — die Analyseschicht kennt die Oberfläche nicht mehr

Ein drittes Review, diesmal rein auf Architektur, hat den strukturell wichtigsten Punkt
benannt: `analysis/` importierte aus `views/`. Nachgezählt waren es **10 Stellen** — die
Fachlogik hing an der Oberfläche, und ein Lauf ohne Streamlit (CLI, Batch, fremdes Notebook,
Reproduktion durch Dritte) war damit unmöglich.

Beim Nachmessen zeigte sich, wie oberflächlich die Verflechtung war: **sechs der sieben
betroffenen Funktionen benutzen Streamlit überhaupt nicht.** Es war reine Signalverarbeitung
in der falschen Datei. Entsprechend ist nichts umgeschrieben worden, nur verschoben:
`_compute_psd`, `_band_power`, `_peak_freq`, `_peak_freq_cog`, `_spectral_edge`, `_highpass`
und `_epoch_starts` liegen jetzt in **`analysis/spectral.py`** — einem Modul, das sich in
einem frischen Interpreter importieren lässt, ohne dass Streamlit mitgeladen wird (Test).
`views/eeg_spectrum.py` holt die Namen von dort, damit der Seitencode unverändert bleibt.

Gegengeprüft wie beim Registry-Umbau: die Sektionswerte des Reports sind vor und nach der
Verschiebung **bitidentisch** (SHA-256 über alle Werte ausser der Herkunft, die naturgemäss
den Commit enthält).

**`tools/check_layering.py` (neu, im schnellen CI-Job) hält den Zustand als Ratsche.** Die
verbleibenden sieben Verstösse hängen an Funktionen, die tatsächlich mit Streamlit verwoben
sind (`@st.cache_data`, Session-State); sie sind namentlich geduldet, neue nicht. Wird einer
behoben, verlangt der Prüfer, ihn aus der Liste zu streichen — die Liste kann nur kürzer
werden. Ein Prüfer, der ab Tag eins null Verstösse fordert, wäre sofort rot und würde
abgeschaltet; dann schützt er gar nichts. Gegen alle drei Fälle getestet: neuer
views-Import, neuer streamlit-Import, behobene Altlast.

### Behoben — die App verschluckte alle Warnungen

`app.py` hatte ein pauschales `warnings.filterwarnings("ignore")`. Gemessen an einem
vollständigen Durchlauf (Laden, alle Analysen, alle drei Reports) unterdrückte das **genau
eine** Warnung — die bekannte fooof-Deprecation — und verdeckte dafür alles, was
Abhängigkeiten oder eigener Code künftig melden. Die Pillow-Deprecation im visuellen Report
fiel nur deshalb auf, weil sie zufällig in einem Skript ausserhalb der App sichtbar wurde.
Jetzt wird gezielt diese eine Meldung stummgeschaltet. Warnungen landen im Server-Log, nicht
in der Oberfläche — sie stören niemanden, der die App benutzt, erreichen aber den, der sie
beheben kann.

## [0.3.0] — 2026-08-12

Eine Fassung, die vor allem **korrigiert und benennt**. Zwei Dinge darin ändern, was die App
ausgibt: eine Normgrenze, die im Alter ins Bodenlose fiel, und eine Warnung, wenn ein
R-Zacken-Detektor über längere Abschnitte gar nichts findet. Beides waren stille Fehler —
die Werte sahen plausibel aus und waren es nicht.

Dazu der Haftungshinweis, der bisher nur in den READMEs stand, ein maschinenlesbares
Manifest, ein Linter mit bewusst schmaler Regelauswahl und die ausdrückliche Begründung,
warum Delta hier bei 1 Hz beginnt.


### Behoben / Geändert — Quick Wins

- **Tote EKG-Kette entfernt** (74 Zeilen): `run_ecg_analysis()`, `preprocess_ecg()`,
  `compute_rr_intervals()` und `compute_hrv_frequency_domain()` rief niemand auf, sie
  suggerierten aber einen 0,5–40-Hz-Vorfilter vor der QRS-Suche, den der tatsächliche Pfad
  nicht hat. An ihrer Stelle steht eine Notiz, die auf den wirklichen Weg verweist.
- **„G■sior" statt „Gąsior" im HRV-Report behoben.** `pdf_report.py` nutzte ReportLabs
  Helvetica, die kein ą kennt; jetzt dieselbe DejaVu-Registrierung wie im Tabellen-Report.
  Dabei wurde die Einheiten-Spalte breiter, weil DejaVu breiter läuft — sonst brach „Einheit"
  im Kopf um.
- **Überlappende Bewertungsspalte behoben.** Im Tabellen-Report überdruckte eine lange
  Bewertung („leicht-mäßig grenzwertig") den Wert der Nachbarzelle. Alle Sektionen brechen
  jetzt um; Zahlenspalten bleiben rechtsbündig, damit Gesamt und Korrigiert vergleichbar
  bleiben.
- **Spektralparameter in der Report-Herkunft**: Hochpass, PSD-Verfahren (Welch, 4-s-Epochen,
  Hann, 50 %, Ausgabeband), Multitaper-Einstellung, QRS-Bandpass, HRV-Resampling und die
  Analysefenster-Regel. Ohne sie ließ sich eine Bandpower aus dem Report allein nicht
  nachrechnen, obwohl Version und Commit danebenstanden. Ein Test bindet die Angaben an die
  Konstanten im Code.

**Bewusst NICHT gemacht:** `use_container_width` (abgekündigt) durch `width=` ersetzt — 114
Fundstellen, und der Nachfolger existiert erst ab Streamlit ~1.49, während die Requirements
bei `>=1.36` stehen. Der Umbau erzwingt eine höhere Mindestversion und berührt jede Tabelle;
kein Quick Win. Der alte Parameter funktioniert weiterhin. Ebenso die Pillow-Warnung: sie
stammt aus matplotlib, nicht aus diesem Projekt, und die Obergrenze `matplotlib<4` lässt eine
korrigierte Version automatisch nachrücken.

### Dokumentiert — warum Delta bei 1 Hz beginnt und nicht bei 0,5 Hz

Nach Recherche und Messung **bewusst nicht umgestellt**, aber ausdrücklich benannt. Die
verbreitetste Delta-Definition ist 0,5–4 Hz; diese Anwendung rechnet ab 1 Hz. Das war bisher
eine stillschweigende Folge des Hochpasses und stand an keiner für Anwender sichtbaren Stelle.

**Begründung:** Unterhalb 1 Hz liegt der spektrale Gipfel der langsamen Störungen, die man in
einem Routine-EEG nicht loswird — Schwitzartefakte, Elektrodendrift, Wackeln, langsame
Bewegung. Sie kontaminieren genau Delta und Theta. Der 1-Hz-Hochpass hält sie draußen; der
Preis ist bewusst gewählt: eine Verlangsamung, die nur aus Schweiß besteht, ist schlimmer als
eine, die etwas zu schwach gemessen wird.

**Was der Preis ist** (gemessen an simuliertem 1/f^1,8-EEG mit Alpha): 0,5–1 Hz trägt 47 % der
wahren Delta-Leistung; erfasst werden heute 37 % des Bandes 0,5–4 Hz. Eine Umstellung würde
Delta und die Delta/Alpha-Ratio um je 121 % anheben.

Der Hinweis steht jetzt dort, wo die Bandwerte gezeigt werden (EEG-Spektrum, zweisprachig), in
der Methoden-Registry unter `limitations` und ausführlich mit allen Zahlen in
[docs/PREPROCESSING.md](docs/PREPROCESSING.md) — samt der drei Punkte, die eine spätere
Umstellung erfordern würde: drei Codestellen statt einer (nur das Band zu ändern ist
nachweislich wirkungslos), der Artefaktdetektor müsste mitgezogen werden (er filtert selbst
bei 1 Hz und sähe die neu eintretende Drift nicht), und sämtliche Delta-abhängigen
Normschwellen wären neu abzuleiten.

Nebenbei festgehalten: auch heute dämpft der Hochpass die untere Delta-Flanke — bei 1,0 Hz
kommen 50 % der Amplitude durch, vom Band 1–4 Hz werden rund 82 % erfasst. Und
`core/channel_classifier.py` nutzt für die KANALERKENNUNG bereits 0,5–4 Hz; das bleibt
bewusst so, dort ist es unkritisch und eher von Vorteil.

### Behoben — die HRV-Normgrenze fiel im Alter ins Bodenlose

Aufgefallen über den toten `border_hi`-Wert (siehe unten), die Ursache lag aber tiefer. Das
altersadjustierte Modell nach Hansen et al. 2024 war als reiner Exponentialabfall
implementiert, ohne Begrenzung. Für HF-Power ergab das mit 70 min⁻¹:

| Alter | vorher | jetzt |
|---|---|---|
| 55 J. | 11,0 ms² | 11,0 ms² |
| 70 J. | 4,6 ms² | 11,0 ms² |
| 80 J. | 2,6 ms² | 11,0 ms² |
| 85 J. | 1,9 ms² | 11,0 ms² |

Dass das nicht stimmen kann, lässt sich **ohne zusätzliche Literatur** zeigen: der über alle
Altersgruppen gepoolte P5 derselben Studie liegt bei rund 9,5 ms² (Median 100, IQR 38–263,
log-normal genähert). Eine altersadjustierte Grenze, die um das 24-Fache darunter liegt, ist
in sich widersprüchlich — die gepoolte Gruppe enthält die Alten ja.

Die Quellstudie berichtet für HF und LF ausdrücklich ein Abflachen oberhalb etwa 55 Jahren
(„levelled off and assumed a horizontal trend"); die Implementierung setzte den Abfall
stattdessen bis 85 fort. Die Literatur stützt das unabhängig: der parasympathische Nadir liegt
bei 75–80 Jahren. Jetzt umgesetzt:

- Für **HF und LF** endet der Alterseffekt bei 55 Jahren — kein selbst gewähltes Plateau,
  sondern das der Quelle.
- **Alter und Herzfrequenz** werden auf den Bereich geklemmt, den die Studie abdeckt
  (15–85 Jahre, 45–100 min⁻¹). Ausserhalb gibt es keine Beobachtung, an der sich eine Grenze
  festmachen ließe.
- Für **SDNN, RMSSD und Total Power** ändert sich nichts: dort berichtet die Studie kein
  Plateau, und die Werte lagen in plausibler Größenordnung.

Praktische Folge: Bei einem 80-Jährigen mit 90 min⁻¹ steigt die HF-Power-Grenze von 0,7 auf
2,9 ms². Werte dazwischen erschienen bisher als „normal" und heißen jetzt „pathologisch" —
betroffen ist genau die Patientengruppe, bei der eine vagale Depression klinisch zählt.

**Der tote `_min_delta` ist ersatzlos entfallen.** Er sollte die gelbe Zone auf mindestens
5 ms bzw. 20 ms² verbreitern, wurde berechnet und nie verwendet (gefunden per `ruff F841`).
Er behandelte das Symptom: zu schmal war nicht die Zone, sondern die Normgrenze selbst. Mit
deren Korrektur braucht es keine zweite frei gewählte Konstante — ein Test verhindert, dass
sie zurückkommt.

`tests/test_hrv_reference.py` prüft die Selbstkonsistenz gegen den gepoolten P5, das Plateau,
das Nicht-Extrapolieren und den konkreten alten Fehlerfall.

### Hinzugefügt — maschinenlesbares Manifest und ein Linter

- **`{Datei}_manifest.json`** als vierter Export neben PDF, Excel und visuellem Report. PDF
  und Excel sind für Menschen; wer eine Serie auswertet, zwei Aufnahmen vergleicht oder ein
  Ergebnis anderswo nachrechnet, musste die Werte bisher abtippen. Das Manifest enthält
  dieselben Zahlen samt vollständiger Herkunft (Version, Commit, Umgebung, Parameter,
  Fingerabdruck) und der SHA-256-Prüfsumme der Aufnahme — aber **keine Kopfdaten**: die Datei
  wird über ihren Hash identifiziert, nicht über Namen oder Patientenfelder. Ein Manifest darf
  damit weitergegeben werden, auch wenn die Aufnahme es nicht darf.
  `tests/test_manifest.py` prüft zuerst, dass es **strikt gültiges JSON** ist — `json.dumps`
  schreibt für fehlende Werte sonst das Literal `NaN`, das jeder strenge Parser ablehnt.
- **`ruff`** eingerichtet (`ruff.toml`, im schnellen CI-Job). Bewusst schmale Regelauswahl:
  echte Fehler plus die typischen Fallen aus bugbear, keine Stildebatten. Ein Linter, der
  hundert Stilfragen meldet, wird nach zwei Wochen ignoriert — und dann meldet er die drei
  echten Fehler umsonst. 167 Funde auf 0 gebracht.

**Zwei Fallen, die dabei sichtbar wurden — beide gegen einen blinden `--fix` gesprochen:**

- **Ruffs Auto-Fix hätte einen Laufzeitfehler eingebaut.** `views/ecg_hrv.py` importiert
  `VLF_BAND` u. a. in einer verschachtelten Funktion, die *vor* dem äusseren Import derselben
  Namen läuft. Ruff meldet das als Redefinition und hätte die Zeile entfernt — Ergebnis wäre
  ein `NameError` beim Öffnen des HRV-Spektrums gewesen.
- **Die Importsortierung ist deshalb gar nicht aktiviert**, obwohl sie 111 der 167 Funde
  ausmachte: `analysis/glory_report.py` setzt `matplotlib.use("Agg")` zwischen zwei Importen.
  Das muss vor dem ersten `pyplot`-Import stehen, sonst wählt matplotlib im Container ein
  GUI-Backend, das dort nicht existiert. 111 kosmetische Funde sind dieses Risiko nicht wert.

**Dabei gefunden — eine Regel, die nie wirksam wurde.** `analysis/hrv_reference.py` berechnet
`border_hi = max(p5*1.5, p5 + Mindest-Delta)`, benutzt den Wert aber **nirgends**; die
Klassifikation rechnet weiter mit dem harten `p5 * 1.5`. Der Kommentar darüber beschreibt die
Absicht ausdrücklich: bei sehr alten oder kranken Patienten wird die gelbe Zone sonst
biologisch zu schmal. Nachgemessen — 80 Jahre, HF-Power: die Grenze liegt heute bei 1,0 ms²
statt der beabsichtigten 20,7 ms²; RMSSD 8,0 ms bei 70 Jahren erscheint als „normal", wo
„grenzwertig" gemeint war. **Bewusst nicht nebenbei behoben:** die Korrektur ändert angezeigte
Bewertungen und ist damit eine fachliche Entscheidung, keine Aufräumarbeit. Die Variable bleibt
mit Begründung im Code stehen, der Punkt steht im Backlog.

### Hinzugefügt — Abdeckungsprüfung: ein Detektor kann nicht mehr still aussetzen

Der gefährlichste Fehlerfall der HRV-Kette war nicht der Absturz, sondern der stille
Teilausfall: Hamilton und Pan-Tompkins hörten nach einem Amplitudensprung auf zu detektieren,
meldeten **keinen** Fehler und lieferten ein Ergebnis, das plausibel aussah und dem ein
Drittel der Aufnahme fehlte. 462 Schläge sind für sich genommen keine auffällige Zahl — und
niemand kennt die Sollzahl einer fremden Aufnahme.

`analysis/ecg.py::coverage_gaps()` misst deshalb nicht, wie viele Schläge gefunden wurden,
sondern ob über die Aufnahme hinweg überhaupt welche kommen: jeder Abschnitt ab 10 s ohne
einen einzigen Schlag gilt als Lücke — Anfang und Ende eingeschlossen, denn genau dort trat
der reale Fall auf. `DetectorResult` führt Lücken und Abdeckungsanteil mit; eine einzelne
ausgelassene R-Zacke löst nichts aus, sonst warnte die App bei jeder Extrasystole und würde
ignoriert.

Sichtbar an den drei Stellen, an denen die Schlagfolge zu Zahlen wird:

- **EKG & HRV** — Banner mit den betroffenen Abschnitten und dem Hinweis, dass alle Werte
  sich nur auf den Rest beziehen.
- **Rhythmus-Screening** — dort bauen Artefaktfilter, AFib-Verdacht, Ektopie und P-Welle
  *alle* auf der Schlagfolge auf.
- **Detektor-Vergleich** — neue Spalte „Abdeckung (%)" plus Warnung, welche Zeilen nicht die
  ganze Aufnahme abdecken und deshalb mit den übrigen nicht vergleichbar sind.

Auf der synthetischen Fixture meldet nun auch der eigene Detektor eine Lücke: 330–345 s, das
absichtlich eingebaute Schwachsignal-Fenster mit 5 % Amplitude. Das ist kein Fehlalarm,
sondern genau die Information, die vorher fehlte.

### Hinzugefügt — Haftungshinweis dort, wo er gelesen wird

„Kein Medizinprodukt, keine Diagnosesoftware" stand bisher **ausschließlich in den beiden
READMEs**. Im laufenden Programm kam der Satz an keiner Stelle vor, und in keinem
exportierten Report — gegen den Code geprüft, kein einziger Treffer. Wer die App benutzt,
liest kein README; wer einen ausgedruckten Report in der Hand hält, erst recht nicht.

Der Hinweis steht jetzt an allen vier Stellen, an denen jemand mit dem Werkzeug in Berührung
kommt:

- **Login-Seite**, über dem Passwortfeld — also vor der ersten Nutzung.
- **Sidebar auf jeder Seite.** Der Login-Cookie hält 30 Tage; wer täglich damit arbeitet,
  sieht die Login-Seite praktisch nie wieder. Deshalb dauerhaft, dezent, nicht ausblendbar.
- **Tabellen-Report** als erste Sektion (PDF und Excel).
- **Beide PDF-Reports** — im visuellen Report auf jeder Seite, auf dem Deckblatt zusätzlich
  als deutlich sichtbarer Kasten statt als 6,5-pt-Fußzeile.

`tests/test_disclaimer.py` prüft alle vier Orte, den visuellen Report seitenweise.

**Beim Ansehen der erzeugten PDFs gefunden und behoben:** der neue Deckblatt-Kasten und die
Fußzeile überlagerten sich sichtbar. Auf dem Deckblatt entfällt die Fußzeilen-Fassung jetzt.
Wieder ein Fehler, den kein Test gefunden hätte — beide Elemente waren einzeln korrekt.


## [0.2.0] — 2026-08-12

Diese Fassung fügt keine einzige neue Analysemethode hinzu. Sie beantwortet stattdessen für
die vorhandenen 22 Verfahren die Frage, die ein externes Review zu Recht gestellt hat:
**worauf stützt sich eigentlich die Behauptung, dass sie richtig rechnen?**

Vier Dinge sind daraus geworden: ehrliche Etiketten mit hinterlegtem Nachweis, Tests gegen
bekannte Sollwerte, nachvollziehbare Herkunft in jedem Report und eine Spezifikation der
Vorverarbeitung. Dazu eine Reihe von Befunden, die dabei aufgefallen sind — darunter zwei,
die still falsche Ergebnisse erzeugen konnten.

Die Version 0.1.0 (2026-08-11) war der Stand der ersten öffentlichen Schaltung; ein getaggtes
Release gab es dafür nicht.

### Geändert — Methoden-Registry: „validiert" heißt jetzt, was es sagt

- **Das Etikett „✅ validiert" ist ersatzlos verschwunden.** Es stand über 15 Verfahren,
  während die Definition im selben Modul „publizierter/akzeptierter Standard-Algorithmus"
  lautete — das ist *literaturbasiert*. Das Etikett behauptete damit eine geprüfte
  Implementierung, die es nicht gab. Ein externes Review hat den Widerspruch beanstandet; er
  saß ausgerechnet in dem Teil des Projekts, der methodische Ehrlichkeit verspricht.
- **Zwei getrennte Achsen statt einer.** In dem einen alten Feld steckten zwei verschiedene
  Aussagen. Jetzt: **Umsetzungstreue** (vollständig · 🟡 vereinfacht · 🔬 Proxy — 15/6/1,
  inhaltlich unverändert) und **Belegstufe** (📖 literaturbasiert · ✅ implementierungs-
  validiert · 🏥 klinisch validiert).
- **Ausgangsstand bewusst ehrlich: 22 literaturbasiert, 0 implementierungsvalidiert.** Das
  war unbequemer als vorher und war der tatsächliche Stand. Die Belege sind unmittelbar
  danach entstanden (siehe nächster Abschnitt) — aber erst, nachdem die Etiketten stimmten.
- **Ein Etikett ist ohne Nachweis technisch nicht mehr setzbar.** Die Registry ist von einem
  namenlosen 5-Tupel auf ein `Method`-Datenmodell umgestellt; jede Stufe oberhalb von
  literaturbasiert braucht ein `Evidence`-Objekt (Datensatz, geprüfte Größe, Sollwert,
  Toleranz, Test), sonst wirft die Konstruktion einen Fehler. Zusätzliches Feld
  `limitations` für Einschränkungen, die vorher nur in Prosa in der Referenzspalte standen.
- **`tools/check_methods.py`** (neu, abhängigkeitsfrei, im schnellen CI-Job): prüft, dass
  Belege vollständig sind und auf existierende Testdateien zeigen, dass die Zahlen in
  **beiden** READMEs zur Registry passen und dass das alte Etikett nicht zurückkehrt.
  Absichtlich gegen drei Fehlerfälle getestet. Dazu `tests/test_methods_registry.py`, damit
  auch ein lokales `pytest` den Widerspruch findet — die alte Fehlklassifikation überlebte
  so lange, weil sie an keiner einzigen Stelle geprüft wurde.
- **README (beide Sprachen):** neue Doppel-Tabelle samt Erklärung, warum umgestellt wurde.
  Ausserdem sagte das englische README „atrial fibrillation **detection** via CosEn" — die
  App selbst formuliert durchgehend „AFib-**Verdacht**, Screening, keine Diagnose". Die
  Überspitzung stand also nur in der Doku und ist dort jetzt korrigiert (im Deutschen
  ebenso), genauso wie „literatur-validierte Zusatzverfahren" im Vorspann.

### Hinzugefügt — Sollwerte in die Tests, und was dabei herauskam

- **`tests/test_eeg_groundtruth.py`** (neu): die EEG-Sollwerte der synthetischen Fixture
  standen seit ihrer Erzeugung im Manifest, geprüft wurde davon aber nur die EKG-Seite.
  Jetzt geprüft: Alpha-Peak 10,0 Hz auf **allen 19 Kanälen** (±0,3 Hz), Multitaper gegen
  Welch, 1/f-Exponent 2,2 kanalweise, Asymmetrie O1/O2 und die zeitliche Lage des
  Artefakt-Bursts bei 240–245 s.
- **`tests/test_analytic_groundtruth.py`** (neu): Verfahren gegen ihre analytisch bekannte
  Wahrheit — Permutationsentropie von weissem Rauschen = 1,0, DFA-Exponent = 0,5 bzw. 1,0,
  SDNN einer sinusförmigen RR-Reihe = A/√2, SEF95 eines flachen Spektrums, die
  Poincaré-Identität SD1²+SD2² = 2·SDNN². Solche Prüfungen sind schärfer als jede Messung an
  einer Aufnahme, weil der Sollwert nicht selbst geschätzt ist.
- **Registry-Stand danach: 18 implementierungsvalidiert, 4 literaturbasiert.** Jeder der 18
  Einträge trägt Datensatz, Sollwert, Toleranz und den Test, der es prüft — in der App
  sichtbar in derselben Tabellenzeile wie das Etikett, zusammen mit den Einschränkungen.

**Dabei gefunden — die Vergleichsdetektoren brechen still ab.** Die Fixture enthält bei
400–410 s ein Fenster mit siebenfacher EKG-Amplitude. **Hamilton und Pan-Tompkins** aus
`py-ecg-detectors` detektieren bis dorthin sauber und hören dann vollständig auf: letzter
Schlag bei 409 s, **462 statt 702 Schlägen**, 190 s Aufnahme ohne einen einzigen Treffer.
Dabei melden sie keinen Fehler — eine HRV-Auswertung darauf wäre falsch, ohne dass es
auffiele. Der **eigene** Detektor der App übersteht denselben Sprung (685 Schläge, bis
599,9 s), Christov und Two-Average ebenfalls. Folge: der Eintrag „R-Zacken (validierte
Option)" bleibt **literaturbasiert** — ein Verfahren, das im Test durchfällt, bekommt kein
Etikett. Als offener Punkt notiert: eine Abdeckungs-Plausibilisierung, die meldet, wenn ein
Detektor über einen längeren Abschnitt gar nichts findet.

**Weitere Befunde, jeweils als Test festgehalten statt als Toleranz versteckt:**

- **FOOOF unterschätzt den 1/f-Exponenten bei schmalbandigen Linien** — auf der Fixture 1,74
  statt 2,2 bei R² = 0,80, während der eigene, als „vereinfacht" gekennzeichnete Fit 2,20
  trifft. Ursache ist nicht die Einbindung (ohne Gipfel trifft FOOOF alle Testexponenten auf
  ±0,02), sondern die untere Grenze von `peak_width_limits`: eine reine Sinus-Linie lässt
  sich nicht als Gaußgipfel modellieren und landet im aperiodischen Anteil. Der eigene
  Sigma-Clip wirft sie heraus. Bei realistisch breiten EEG-Gipfeln tritt der Effekt nicht auf.
- **DFA α₁ liegt auf dem klinischen Fenster (Skalen 4–16) bei 0,584 statt 0,5** für
  unkorreliertes Rauschen — der bekannte Kleinskalen-Versatz, kein Rechenfehler: derselbe
  Code trifft auf Skalen 16–256 die Theorie (0,511 / 0,493). α₁-Werte sind untereinander
  vergleichbar, dürfen aber nicht gegen 0,5 als Normwert gelesen werden.
- **Engzee ist polaritätskritisch** — 7 Schläge auf dem Rohsignal, 678 nach der
  Polaritätskorrektur. Die Reihenfolge Korrektur → Detektion ist damit zwingend.
- **Die Fixture trägt oberhalb ~25 Hz keine 1/f-Wahrheit mehr**: bei physikalischem Bereich
  ±500 µV und 16 Bit liegt die Quantisierungsstufe bei 0,0153 µV, deren weisses Rauschen
  überdeckt das zu hohen Frequenzen hin verschwindende Signal (gemessene Steigung 40–60 Hz:
  1,72 statt 2,2; eine Kontrollreihe ohne EDF-Umweg bleibt flach bei 2,2). Der Fixture-Fit
  läuft deshalb über 1–20 Hz — kein aufgeweichter Toleranzbereich, sondern der Bereich, in
  dem die Datei die behauptete Wahrheit überhaupt trägt.
- **Die Poincaré-Identität lässt sich nur bei großer Variabilität scharf prüfen**, weil
  `compute_hrv_time_domain` auf 0,1 ms gerundete Werte zurückgibt. Die Toleranz ist aus
  dieser Rundung hergeleitet statt gegriffen; nachgemessen fällt ein um 3 % falsches SD1 bei
  den verwendeten Amplituden auf, bei 25 ms Amplitude täte es das nicht — ein solcher Fall
  ist deshalb absichtlich nicht im Test.


### Hinzugefügt — Herkunft in den Reports

Ein exportierter Report zeigte bisher Werte, aber nichts darüber, **womit** sie entstanden
sind. Es gab überhaupt keine Versionsnummer im Code — nur `CITATION.cff` nannte eine. Wer
zwei Reports derselben Aufnahme aus verschiedenen Wochen nebeneinander legte, konnte nicht
entscheiden, ob ein Unterschied aus der Aufnahme oder aus einer Codeänderung stammt.

- **`core/version.py`** (neu) — eine einzige Versionsquelle: die Nummer wird aus
  `CITATION.cff` gelesen, nicht zusätzlich im Code gepflegt. Ein Test verhindert, dass
  später doch eine zweite Konstante dazukommt.
- **Git-Commit**, mit `+dirty`, wenn beim Erzeugen uncommittete Änderungen vorlagen — dann
  ist das Ergebnis eben *nicht* allein über den Commit reproduzierbar, und genau das soll man
  sehen. `.dockerignore` schließt `.git/` aus, im Image gibt es also kein Repository; der
  Commit wird deshalb beim Bauen hereingereicht
  (`--build-arg EDF_BUILD_COMMIT=$(git rev-parse --short HEAD)`). Fehlt er, steht
  „unbekannt" da statt einer erfundenen Angabe.
- **Python- und Paketversionen der laufenden Umgebung** (aus `importlib.metadata`, nicht aus
  `requirements.txt`: was installiert ist, entscheidet über das Ergebnis).
- **SHA-256 der EDF-Datei und ein Analyse-Fingerabdruck** aus Datei + Version + Commit +
  Analyseparametern. Gleicher Fingerabdruck heißt: gleiche Datei, gleicher Code, gleiche
  Einstellungen — ein Unterschied in den Werten wäre dann erklärungsbedürftig. Der Hash
  identifiziert die Aufnahme, ohne etwas über sie preiszugeben.
- Sichtbar in **allen drei** Ausgaben: als eigene Sektion im Tabellen-Report (PDF und Excel),
  als Block im HRV-Report und als Fußzeile auf **jeder Seite** des visuellen Reports — aus
  dem werden einzelne Seiten ausgedruckt und weitergereicht, und eine Seite ohne ihre
  Herkunft verliert sie genau dann, wenn es darauf ankommt.

**Beim Ansehen der erzeugten PDFs gefunden und behoben:** ReportLab bricht rohe Zellentexte
nicht um — die neue Paketliste lief rechts aus dem Satzspiegel und „Parameter: pädiatrische
Normwerte" überdruckte seinen eigenen Wert. `build_pdf` kann jetzt Sektionen umbrechen
lassen (`wrap`) und eigene Spaltenbreiten mitgeben. Der Fehler war nur sichtbar, weil die
Reports tatsächlich geöffnet und nicht nur erzeugt wurden.


### Hinzugefügt — `docs/PREPROCESSING.md`

Zwischen der EDF-Datei und einem ausgegebenen Kennwert liegen Filter, Fensterwahl,
Artefaktbehandlung und Umtastung. Sie standen nirgends zusammenhängend — über ein Dutzend
Filteraufrufe verteilt über `analysis/` und `views/`, jeder für sich kommentiert, ohne
Gesamtbild. Wer einen Wert nachrechnen wollte, musste den Code lesen.

Die Spezifikation ist **aus dem Code abgeleitet, nicht aus der Absicht**, und
`tests/test_preprocessing_doc.py` bindet sie daran: Bandgrenzen, Artefaktschwellen,
HRV-Frequenzparameter und die Filterordnungen werden aus den Modulen gelesen und gegen das
Dokument geprüft. Eine aus dem Code abgeleitete Doku veraltet sonst leise — und ist dann
schlimmer als keine, weil sie einen Rechenweg behauptet, den es nicht mehr gibt.

Der wichtigste Satz darin klärt die häufigste Fehlannahme: **die Filtereinstellungen im
EEG-Viewer beeinflussen keinen berechneten Wert.** Sie ändern nur die dargestellte Kurve;
die Kennwerte beruhen unverändert auf dem 1-Hz-hochpassgefilterten Signal.

**Beim Ableiten gefunden:**

- **Eine tote, abweichende EKG-Pipeline.** `analysis/ecg.py` enthält `run_ecg_analysis()`,
  das `preprocess_ecg()` (Bandpass 0,5–40 Hz) vor der R-Zacken-Suche anwendet und den
  Frequenzbereich über `compute_hrv_frequency_domain()` rechnet. **Diese Funktion ruft
  niemand auf**, und die beiden anderen ausschließlich sie. Der tatsächliche Pfad filtert
  *nicht* 0,5–40 Hz vor und nutzt eine andere Frequenzbereichsfunktion. Wer die Datei von
  oben liest, muss den Eindruck gewinnen, die EKG-Kette beginne mit diesem Filter. Ein Test
  hält den Zustand fest, bis die Leiche entfernt ist.
- **Delta beginnt bei 1 Hz, nicht bei 0,5 Hz** — ergibt sich zwingend aus dem 1-Hz-Hochpass
  und dem Ausgabeband, stand aber an keiner für Anwender sichtbaren Stelle. Für
  Enzephalopathie und Vigilanzminderung ist gerade der Bereich darunter relevant. Als
  offener Prüfpunkt notiert; nicht nebenbei geändert, weil es jeden Delta-abgeleiteten
  Quotienten verschieben würde.
- **Zwei Welch-Implementierungen, nachgemessen gleichwertig.** `_compute_psd` nutzt das
  symmetrische `np.hanning`, `scipy.signal.welch` das periodische Hann-Fenster (Energie
  299,6 gegen 300,0). Der Unterschied kürzt sich in der Normierung heraus: Alpha-Power,
  Alpha-Schwerpunkt und SEF95 stimmen auf sechs Stellen überein. Festgehalten, damit die
  Frage nicht ein zweites Mal untersucht wird.


### Hinzugefügt — Betriebshärtung

**Upload-Prüfung (`core/edf_validation.py`).** Bisher prüfte der Upload nur Dateiendung und
Größe; alles andere fiel erst beim Laden auf — als Stacktrace. Ein Fall fiel **gar nicht**
auf: eine abgeschnitten übertragene Datei lädt MNE klaglos als kürzere Aufnahme
(nachgemessen: eine halbierte 600-s-Datei wird zu 299 s), und die Analyse rechnet auf dem
Bruchstück weiter, ohne dass es jemandem auffällt. Geprüft wird jetzt allein anhand der
Header, in Millisekunden und ohne die Datei zu laden: ist es überhaupt eine EDF (umbenannte
Fremddatei, BDF), ist der Header in sich schlüssig, passt die Dateigröße zu den
angekündigten Datenblöcken, ist die Aufnahme lang genug.

Abgelehnt wird nur, was nicht analysierbar ist. Kurze Aufnahmen (< 5 min, HRV-Frequenzdomäne)
und niedrige Abtastraten (< 100 Hz) erzeugen eine **Warnung** — die App ist ein
Forschungswerkzeug, kein Torwächter; ungewöhnlich ist nicht unbrauchbar. Jede Meldung sagt,
was nicht stimmt und was zu tun ist, statt „ungültige Datei", und liegt **zweisprachig** vor:
eine abgelehnte Datei ist genau die Stelle, an der ein anderssprachiger Nutzer sonst ohne
Erklärung stehen bliebe. `tools/check_i18n.py` prüft diesen zweiten Übersetzungsort mit
(fehlende Fassung, unübersetzt gebliebener Text, abweichende Platzhalter — letztere würden
zur Laufzeit in `.format()` scheitern).

**Container.** Läuft nicht mehr als root, sondern als eigener Nutzer (`uid 10001`) — der
Container verarbeitet hochgeladene Fremddateien mit einem umfangreichen Parser-Stack, es gibt
keinen Grund für root-Rechte. Ressourcengrenzen gehören an den Start und stehen als
Betriebshinweis im Dockerfile; eine 200-MB-EDF wird von MNE vollständig als float64 in den
Speicher geladen, und ohne Grenze zieht eine einzelne große Aufnahme den Host in den Swap.
Das ist der realistische Fall — nicht ein Angreifer, sondern eine lange Aufnahme.

Nachgeprüft statt angenommen: das Image wurde gebaut und mit `--read-only --memory=2g
--cpus=2` plus tmpfs gestartet, und darin die **komplette Kette** durchlaufen —
Validierung, Laden, alle 15 Report-Sektionen, Tabellen-PDF, Excel und visueller Report. Alles
grün als Nicht-root auf einem schreibgeschützten Dateisystem.

**Abhängigkeiten.** Ober- **und** Untergrenzen statt nur `>=`. Exakte Pins wären für eine
Anwendung das Naheliegende — gerade weil die Reports jetzt die Paketversionen mitschreiben —
gehen hier aber nicht: das Image läuft auf Python 3.9 (wegen MNE), CI und Entwicklung
zusätzlich auf 3.12, und für mehrere Pakete gibt es keine auf beiden installierbare Version
(numpy 2.0.2 ist die letzte mit 3.9-Rädern). Die Obergrenzen schließen den nächsten
Major-Sprung aus; welche Versionen ein konkretes Ergebnis erzeugt haben, steht ohnehin im
Report. Dazu `.github/dependabot.yml`: monatlich, die wissenschaftlichen Pakete als **eine**
Gruppe, weil numpy/scipy/pandas/matplotlib einzeln aktualisiert entweder nicht installieren
oder eine Kombination ergeben, die niemand zusammen getestet hat.


## [0.1.0] — 2026-08-11 — erste öffentliche Fassung

Der Stand, mit dem das Repository von privat auf öffentlich geschaltet wurde: Sicherheits-
Fix am Passwort-Gate, Zweisprachigkeit, Lizenz- und Datenschutz-Bereinigung, lauffähige
Test-Suite und CI. Ein getaggtes Release gab es dafür nicht.

### Hinzugefügt
- **DE/EN-Sprachumschalter** in der Oberfläche (`core/i18n.py`), Wahl per Cookie gespeichert.
  Übersetzt ist alles, was zum Bedienen nötig ist (Navigation, Buttons, Auswahlfelder,
  Hilfe- und Hinweistexte); klinische Parameternamen, Einheiten und Referenzwerte in Tabellen
  bleiben in ihrer etablierten Form. `tools/check_i18n.py` prüft die Vollständigkeit.
- `SECURITY.md` — wie Sicherheitsprobleme zu melden sind, plus Betriebshinweis zur Reichweite
  des Passwort-Gates.
- README zweisprachig: `README.md` (Englisch) und `README.de.md` (Deutsch).

### Behoben
- **Test-Suite lief nur auf dem Rechner des Autors.** `tests/test_ecg_pipeline.py` und
  `tests/test_artifacts.py` verwiesen fest auf eine echte Patientenaufnahme unter
  `~/Downloads/`; für alle anderen war die Suite nicht ausführbar, und die Fallnummer stand
  im Repository. Ausserdem **schlug ein Test fehl** (erwartete 2 EKG-Kanäle, der
  nachgeschärfte Klassifizierer findet 1) — unbemerkt, weil die Tests nie automatisch liefen.
  Jetzt gegen die synthetischen Ground-Truth-Fixtures mit belegten Sollwerten aus deren
  Manifest; der optionale Lauf gegen eine echte Aufnahme geht über `EDF_TEST_FILE=…`.
  Ergebnis: 13 grün ohne jede echte Datei.
- **Echte Aufnahme-Kennungen aus dem Code entfernt.** An 30 Stellen dokumentierten
  Fallnummern aus dem Kliniksystem, an welchem Fall ein Schwellenwert kalibriert wurde —
  fachlich wertvoll, in einem öffentlichen Repo aber unnötig. Ersetzt durch stabile
  Pseudonyme (`Referenzfall A`–`F`); die fachliche Aussage bleibt vollständig erhalten, die
  Zuordnung liegt ausserhalb des Repositories.

### Hinzugefügt (Fortsetzung)
- **CI** (`.github/workflows/test.yml`): pytest auf Python 3.9 und 3.12 plus die drei
  Konsistenz-Prüfer. Die schnellen, abhängigkeitsfreien Prüfer laufen als eigener Job und
  liefern in Sekunden ein Ergebnis. Zuvor gab es Tests, aber niemand führte sie aus.
- `requirements-dev.txt` (nur pytest) — vom Lizenz-Prüfer angemahnt, weil die Tests `pytest`
  importieren, es aber nirgends deklariert war.

### Geändert
- **Keine externen Verbindungen mehr zur Laufzeit** (gemessen, nicht angenommen):
  - Streamlits Nutzungs-Telemetrie jetzt auch in `.streamlit/config.toml` abgeschaltet
    (`gatherUsageStats = false`). Im **lokalen** Lauf gingen vorher pro Sitzung fünf Aufrufe
    an `webhooks.fivetran.com`; das Docker-Image setzte den entsprechenden Schalter bereits
    als CLI-Flag, dort war die Telemetrie also schon aus. Die Einstellung liegt nun an beiden
    Stellen, damit lokale Entwicklung und Container sich gleich verhalten.
  - Schrift **Inter** wird lokal aus `static/fonts/` ausgeliefert statt vom Google-Fonts-CDN
    (drei Teilzeichensätze latin/latin-ext/greek, zusammen 152 KB, variable Achse
    `wght 100–900` vor dem Einchecken mit `fontTools` verifiziert). Erfordert
    `server.enableStaticServing = true`.
  - **Material Symbols** wird gar nicht mehr geladen: die Variante „Rounded" liefert
    Streamlit bereits lokal mit, die eigene CSS-Klasse referenziert jetzt diese. Dadurch
    keine zweite Schriftdatei im Repo — und die eigenen HTML-Icons sehen nun genauso aus wie
    Streamlits native `:material/...:`-Icons. Klasse dabei von `.material-symbols-outlined`
    zu `.material-symbol` umbenannt, damit der Name nicht die falsche Variante suggeriert.
  - Ergebnis über sechs Seiten + Login-Bildschirm nachgemessen: **null externe Requests**.
- **`py-ecg-detectors` (GPL-3.0) ist keine Standard-Abhängigkeit mehr.** Das Projekt steht
  unter Apache-2.0; eine normale Installation soll keine Copyleft-Bibliothek mitbringen. Das
  Paket liegt jetzt allein in `requirements-validated.txt`, das Docker-Image nimmt es nur mit
  `--build-arg WITH_VALIDATED_DETECTORS=1` auf. **Kein Funktionsverlust im Standardfall:** die
  App läuft vollständig, der eigene Detektor war ohnehin der Default; es entfallen nur die
  Vergleichsdetektoren — und die Oberfläche bietet sie dann gar nicht erst an bzw. erklärt,
  wie man sie nachrüstet, statt sie anzubieten und still etwas anderes zu rechnen.
- **`neurokit2` aus den Abhängigkeiten entfernt** — stand in `requirements.txt`, wurde aber
  in der gesamten Projekt-Historie nie importiert. Weniger Installationsgewicht, eine
  Lizenz weniger zu führen, kleinere Angriffsfläche. Gegengeprüft: alle im Code
  vorkommenden externen Imports sind weiterhin deklariert (Abgleich des Import-Baums gegen
  `requirements*.txt`).
- `NOTICE` ergänzt und faktenbasiert überarbeitet: Schriftlizenz (SIL OFL), alle direkten
  Abhängigkeiten mit Lizenz, optionale Copyleft-Abhängigkeit getrennt ausgewiesen. Alle
  Angaben aus den Paket-Metadaten der installierten Version ausgelesen
  (`importlib.metadata`), nicht aus dem Gedächtnis. Dabei zwei eigene Fehler korrigiert:
  **matplotlib** steht unter einer PSF-artigen Eigenlizenz, nicht unter BSD, und **MNE** lässt
  sich aus den Metadaten gar nicht belegen (dort nur „OSI Approved") — beides steht jetzt so
  da, statt eine plausible Lizenz zu behaupten. `matplotlib` fehlte zuvor ganz.
- README: internes Betriebskapitel zu einem konkreten Server durch eine allgemeine
  Selbst-Hosting-Anleitung ersetzt.

### Sicherheit
- **Hartcodiertes Default-Passwort entfernt** (`core/auth.py`): Der Login-Schutz nutzte bisher
  `os.environ.get("EDF_PASSWORD", "<Default>")` — ein im Quellcode sichtbarer Fallback-Wert,
  falls die Umgebungsvariable fehlte. Da dieser Fallback dem tatsächlich produktiv genutzten
  Passwort entsprach, wäre er in einem öffentlichen Repo für jeden lesbar gewesen.
  `EDF_PASSWORD` ist jetzt eine **Pflicht-Umgebungsvariable**; die App startet ohne sie mit
  einer klaren Fehlermeldung statt eines unsicheren Defaults. Der Produktivserver hatte die
  Variable bereits explizit gesetzt — **kein Passwortwechsel nötig, kein Ausfall**.
- Die Commit-Historie wurde vor der Veröffentlichung mit `git filter-repo` bereinigt, um den
  alten Default-Wert auch aus vergangenen Commits zu entfernen (nicht nur aus dem aktuellen
  Stand). Dadurch haben sich Commit-Hashes ab dem betroffenen Commit geändert.

## Älter

Frühere Änderungen wurden nicht fortlaufend in diesem Format dokumentiert — siehe `git log`
für die vollständige Entwicklungshistorie.
