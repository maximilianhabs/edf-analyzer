# Wie stark verfälscht die R-Zacken-Detektion die HRV-Werte?

**Dieses Protokoll wurde vor der ersten Messung geschrieben.** Es legt fest, was verglichen
wird, mit welcher Wahrheit und unter welchen Regeln. Wer die Regeln erst nach den Zahlen
festlegt, findet immer welche, die passen.

## Die Frage

`docs/BENCHMARK_QRS.md` beziffert, wie gut die R-Zacken gefunden werden: 95,53 % der Schläge
bei korrekt gewähltem Kanal. Die HRV-Formeln selbst sind gegen analytische Sollwerte geprüft
(SDNN = A/√2 und weitere, siehe `analysis/methods.py`).

Zwischen beidem klafft eine Lücke. Die Formeln sind auf **perfekten** RR-Reihen bewiesen; die
Anwendung rechnet auf **detektierten**. Ein verpasster Schlag verschmilzt zwei RR-Intervalle
zu einem doppelt so langen — das trifft RMSSD, das aufeinanderfolgende Differenzen misst,
härter als SDNN, das um den Mittelwert streut.

Bisher ist unbekannt, wie groß dieser Fehler in den Zahlen ist, die Anwender ablesen. Genau
das misst dieser Benchmark: **nicht, ob richtig gerechnet wird, sondern ob das Ergebnis
stimmt.**

## Wahrheit

Die Schlag-Annotationen der MIT-BIH Arrhythmia Database — von Kardiologen geprüft, dieselbe
Quelle wie im QRS-Benchmark. Aus ihnen wird eine RR-Reihe gebildet und daraus die HRV.

Das ist der bestmögliche Vergleich: dieselbe Aufnahme, dasselbe Signal, derselbe
Auswertungsweg — der einzige Unterschied ist, **woher die Schläge kommen**.

## Verglichen wird die vollständige Kette der Anwendung

Auf beide Schlagreihen — annotierte wie detektierte — wird **dieselbe** Verarbeitung
angewandt, die auch die Anwendung benutzt:

    build_rr_series()          # Artefaktmaske über analysis/ecg.py::rr_artefaktmaske
    .clean_rr                  # nur die unauffälligen Intervalle
    compute_hrv_time_domain()  # SDNN, RMSSD, pNN50, mittlere HF …

Ein Benchmark, der die Rohreihe nähme, misst etwas, das niemand angezeigt bekommt.

> **Diese Überschrift stimmt erst seit dem 30.12.2026.** Am 29.12. wurde festgestellt, dass
> hier eine Verarbeitung gemessen wurde, die das Produkt an keiner Stelle benutzte:
> `build_rr_series()` rechnete 3-stufig (<300/>2000 ms, > 20 % vom lokalen Median über
> Fenster 5, Dropout), während Anwendung, PDF und Export über die 4-stufige Kette in
> `views/ecg_hrv.py::compute_rr()` liefen. An echten Aufnahmen mit identischen R-Zacken wich
> der RMSSD um bis zu 13,7 ms ab, und die Benchmark-Kette verwarf bis zum Zwölffachen an
> Intervallen.
>
> Behoben: Beide Wege rechnen jetzt über `analysis/ecg.py::rr_artefaktmaske()`, die Kette der
> Anwendung. Das 20-%-Kriterium ist entfallen — bei absoluter Arrhythmie weicht per
> Definition jeder Schlag stark vom Nachbarn ab, weshalb es dort systematisch echte Schläge
> verwarf. Die Dropout-Stufe greift erst ab 12 gleichen Werten in Folge statt ab 3: die alte
> Schwelle lag im Quantisierungsbereich der Abtastrate (bei 200 Hz beträgt das RR-Raster
> 5 ms) und traf damit die **regelmäßigen** Aufnahmen, nicht die gestörten. **Die Zahlen
> unten sind deshalb am 30.12.2026 neu gemessen worden**; die Fassung vom 13.08. galt für die
> alte Kette. Festgehalten als Punkt 1.12 in `docs/REVIEW_TRACKER.md`.

**Der Ausreißerfilter läuft auf beiden Seiten mit — bewusst.** Er entfernt Intervalle, die
robust (Hampel) oder gegenüber ihren Nachbarn (25 %) herausfallen, und trifft damit genau die
überlangen Intervalle, die ein verpasster Schlag erzeugt. Er könnte den Detektionsfehler also weitgehend auffangen. Ob er das tut, ist eine
der Fragen dieser Messung; ihn nur auf einer Seite laufen zu lassen, würde die Antwort
vorwegnehmen.

## Kennwerte

Verglichen werden die Werte, die in Oberfläche und Report stehen: **mittlere Herzfrequenz,
SDNN, RMSSD, pNN50**. Je Aufnahme wird die Abweichung `detektiert − annotiert` berichtet,
absolut und relativ; über alle Aufnahmen Median und Spannweite.

Der **Median** ist die Hauptgröße, nicht der Mittelwert: einzelne Aufnahmen mit schwerer
Arrhythmie erzeugen Ausreißer, die einen Mittelwert dominieren würden, ohne den typischen
Fall zu beschreiben. Die Ausreißer werden trotzdem einzeln ausgewiesen.

## Schichtung — vor der Messung festgelegt

Die vorige Schichtung nach der Auswahlmethode der Datenbank hat sich als wirkungslos
erwiesen (`docs/BENCHMARK_QRS.md`, Chunk 5). Diesmal wird nach einer Eigenschaft geschichtet,
die für die Fragestellung nachweislich zählt: **dem Anteil nicht-normaler Schläge** in den
Annotationen (Symbol ≠ `N`).

| Gruppe | Kriterium | Warum |
|---|---|---|
| **sinusnah** | ≤ 5 % nicht-normale Schläge | entspricht dem Einsatzfeld: EKG neben einem Routine-EEG |
| **arrhythmisch** | > 5 % | HRV ist hier ohnehin eingeschränkt deutbar |

Die 5-%-Grenze ist gesetzt, bevor die Verteilung bekannt ist. Sie ist eine Konvention, keine
Optimierung — falls sie die Gruppen sehr ungleich teilt, wird das berichtet und die Grenze
**nicht** nachträglich verschoben.

Berichtet werden beide Gruppen und die Gesamtheit.

## Kanalwahl

**MLII, wo vorhanden** (43 von 44 Aufnahmen; bei Aufnahme 114 steht MLII an zweiter Stelle).
Das entspricht der Annahme „der EKG-Kanal ist korrekt gewählt" — die Kanalidentifikation ist
nach Festlegung des Betreibers Aufgabe des Anwenders und nicht Gegenstand dieses Benchmarks.

## Was dieser Benchmark nicht zeigt

* **Keine klinische Gültigkeit.** Gemessen wird die Übereinstimmung mit einer perfekten
  Schlagreihe, nicht, ob ein HRV-Wert eine Aussage über den Patienten trägt.
* **Keine Aussage über Frequenzdomäne und nichtlineare Maße.** LF/HF, DFA und Sample Entropy
  bleiben zunächst außen vor; sie hängen zusätzlich von Interpolation und Fensterung ab und
  verdienen eine eigene Betrachtung.
* **MIT-BIH ist nicht repräsentativ zusammengestellt** (siehe `docs/BENCHMARK_QRS.md`).
  Deshalb die Schichtung oben.
* **30-Minuten-Ableitungen im Liegen.** Routine-EEGs dauern 20 Minuten und enthalten
  Wachheitswechsel und Hyperventilation.
* **Keine Aussage über die R-Zacken-Erkennung selbst** — die steht in
  `docs/BENCHMARK_QRS.md`. Hier wird gemessen, was von einem Detektionsfehler in den
  angezeigten Zahlen ankommt.

## Durchführung

    pip install -r requirements-benchmark.txt
    python3 benchmarks/fetch_mitdb.py --all      # ~500 MB, 20-50 MBit/s: grob 2-4 min
    python3 benchmarks/run_hrv.py --all --csv benchmarks/results/hrv_alle44.csv

Ergebnisse siehe unten.

---

# Ergebnisse

Gemessen am **30.12.2026** über alle 44 bewerteten Aufnahmen, mit der kanonischen
Bereinigung (`analysis/ecg.py::rr_artefaktmaske`). Die Fassung vom 13.08.2026 galt für die
alte, strengere Kette der Analyseschicht; die Unterschiede stehen in jedem Abschnitt dabei.

## Für den typischen Fall ist der Fehler nicht messbar

Median der Abweichung `detektiert − annotiert`:

| Gruppe | Aufnahmen | ΔHF (min⁻¹) | ΔSDNN (ms) | ΔRMSSD (ms) | ΔpNN50 (%) |
|---|---|---|---|---|---|
| **sinusnah** (≤ 5 % nicht-normale Schläge) | 20 | **0,0** | **−0,2** | **0,0** | **0,0** |
| arrhythmisch (> 5 %) | 24 | −0,1 | −0,2 | 0,0 | −0,05 |
| gesamt | 44 | 0,0 | −0,2 | 0,0 | 0,0 |

**Die Vereinheitlichung der Bereinigung hat die Übereinstimmung deutlich verbessert, und zwar
dort, wo sie vorher schlecht war.** Alte gegen neue Kette, Median des Betrags der Abweichung:

| Gruppe | \|ΔSDNN\| alt → neu | \|ΔRMSSD\| alt → neu |
|---|---|---|
| sinusnah | 0,25 → 0,30 ms | 0,25 → 0,30 ms |
| arrhythmisch | **5,75 → 0,85 ms** | **5,95 → 1,05 ms** |

Aufnahmen mit \|ΔRMSSD\| über 10 ms: **10 → 2** von 44; mit \|ΔSDNN\| über 10 ms: 9 → 3. Bei
31 Aufnahmen wurde die RMSSD-Abweichung kleiner, bei 10 größer.

Das ist kein geschöntes Ergebnis, sondern erklärbar: Das alte 20-%-Kriterium verwarf in den
beiden Reihen **unterschiedliche** Intervalle, weil die detektierte Reihe andere lokale
Mediane hat als die annotierte. Ein Teil dessen, was als Detektionsfehler erschien, war also
der Ausreißerfilter selbst.

Die 5-%-Grenze teilt die Datenbank fast hälftig (20 zu 24) — sie musste nicht verschoben
werden.

Das ist das wichtigste Ergebnis, und es gilt jetzt für **beide** Gruppen: **Obwohl 4,5 % der
Schläge nicht gefunden werden, erreichen die HRV-Werte praktisch exakt die Wahrheit.** Der Grund steht schon im
Protokoll oben: Der Ausreißerfilter verwirft Intervalle, die aus ihrer Nachbarschaft
herausfallen, und trifft damit genau die überlangen Intervalle, die ein verpasster Schlag
erzeugt. Die
Detektionslücke erreicht die angezeigten Zahlen also gar nicht.

Der Median verdeckt allerdings Einzelfälle, und die sind erheblich.

## Die entscheidende Größe ist nicht die Trefferquote, sondern die Zeitgenauigkeit

Aufnahme 121 ist der Schlüsselfall. Sie ist **sinusnah** (0,1 % nicht-normale Schläge), und
die Trefferquote ist nahezu perfekt: **99,89 % Sensitivität, 100 % Vorhersagewert, zwei
verpasste Schläge von 1858.** Trotzdem:

| | annotiert | detektiert |
|---|---|---|
| RMSSD | 20,1 ms | **93,2 ms** |
| größte aufeinanderfolgende Differenz | 91 ms | 219 ms |
| verworfene Intervalle | 0,7 % | 0,4 % |

Nicht die Anzahl weicht ab, sondern die **Lage** der Schläge: Die Standardabweichung des
Zeitfehlers beträgt hier 39,1 ms. Da RMSSD aufeinanderfolgende Differenzen misst, erzeugt
zitternde Lokalisierung unmittelbar künstliche Variabilität — aus 20 ms werden 93.

Über alle 44 Aufnahmen:

| Zusammenhang | r |
|---|---|
| \|ΔRMSSD\| ~ **Streuung des Zeitfehlers** | **+0,57** |
| \|ΔRMSSD\| ~ Sensitivität | −0,42 |
| \|ΔSDNN\| ~ Streuung des Zeitfehlers | +0,13 |

Und der Zusammenhang ist an den Rändern eindeutig:

| | SD(Δt) | Sensitivität | \|ΔRMSSD\| |
|---|---|---|---|
| 6 Aufnahmen mit **kleinster** Streuung | 1,1–1,3 ms | 98,8–100 % | **0,0–1,4 ms** |
| 6 Aufnahmen mit **größter** Streuung | 15,7–39,1 ms | 76,8–99,9 % | 6,8–92,8 ms |

**Sensitivität ist für die HRV das falsche Gütemaß.** Aufnahme 121 hat eine hervorragende
Trefferquote und einen um das Viereinhalbfache verfälschten RMSSD; Aufnahme 108 hat eine
schlechte Trefferquote (85 %) und einen um 10,6 ms abweichenden RMSSD. Wer einen
QRS-Detektor für HRV auswählt, sollte nach der Zeitgenauigkeit fragen, nicht nach Se/+P.

## Wo die Werte stark abweichen

| Aufnahme | ΔSDNN | ΔRMSSD | alte Kette | Ursache |
|---|---|---|---|---|
| 228 | **+240,2** | **+30,0** | +258,4 / +23,3 | Sensitivität 45 % — hier bricht die Detektion ein |
| 106 | −19,9 | +4,0 | +6,2 / −9,8 | 26 % nicht-normale Schläge |
| 223 | +10,1 | +3,3 | +14,9 / +12,3 | 22 % nicht-normale Schläge |
| 207 | −5,4 | +10,5 | −14,8 / −92,8 | Kammerflattern, RR teils unter 300 ms |
| 108 | −7,8 | +9,4 | −4,3 / +9,1 | **sinusnah (1,4 %) — der Fall zum Aufpassen** |

Nur noch eine Aufnahme (228) weicht wirklich grob ab, und dort bricht die Detektion
nachweislich ein. Die vormals genannten Fälle 208 und 222 sind durch die Vereinheitlichung
praktisch verschwunden (ΔRMSSD +69,4 → −8,9 bzw. +96,0 → +1,1): ihre Abweichung stammte zum
größten Teil aus dem Ausreißerfilter, nicht aus der Detektion.

> **Korrektur zur Fassung vom 13.08.2026.** Dort stand Aufnahme 121 mit ΔRMSSD **+73,1** ms
> als Lehrbeispiel („sinusnah, Se 99,9 % — reine Zeitstreuung"). Dieser Wert reproduziert
> nicht: Mit der alten Kette nachgerechnet liegt 121 bei ΔRMSSD **+0,7** ms, mit der neuen bei
> +0,5 ms. Die übrigen vier Zeilen der alten Tabelle reproduzieren dagegen exakt. Die Zahl
> stammt also aus einem älteren Codestand — am nächstliegenden ist die Polaritätskorrektur vom
> 26.11.2026 (`detect_polarity_flip`, siehe `tests/test_polaritaet_konsistenz.py`), die genau
> an der Zeitgenauigkeit der R-Zacken ansetzt. Die **Aussage** bleibt richtig und wird von
> Aufnahme 108 getragen: eine sinusnahe Aufnahme mit guter Trefferquote kann im RMSSD um
> 9,4 ms danebenliegen, ohne dass etwas darauf hinweist. Nur das Lehrbeispiel war ein anderes.

## Was daraus folgt

1. **Für die Zeitdomäne auf sinusnahen Aufnahmen ist die Kette belastbar.** Der Median-Fehler
   liegt unter der Anzeigegenauigkeit.
2. **RMSSD und pNN50 sind die empfindlichen Kennwerte**, SDNN und mittlere Herzfrequenz die
   robusten. Die mittlere Herzfrequenz weicht in 26 von 47 Aufnahmen der Tabelle um exakt 0,0 min⁻¹ ab.
3. **Offen:** Die Anwendung weist die Zeitstreuung nirgends aus. Sie ist ohne Annotationen
   nicht direkt messbar, aber es gibt Näherungen (etwa die Streuung der Lage des
   Maximums im Verfeinerungsfenster). Solange das fehlt, kann ein Fall wie 121 unbemerkt
   bleiben — dieselbe Klasse von stillem Fehler, gegen die die Abdeckungsprüfung eingeführt
   wurde. Nach der Vereinheitlichung ist der Beispielfall dafür Aufnahme 108, nicht mehr 121.
4. **Nicht gemessen:** Frequenzdomäne (LF/HF), DFA, Sample Entropy. Sie hängen zusätzlich von
   Interpolation und Fensterung ab.

