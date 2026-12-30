"""ECG analysis: R-peak detection, RR intervals, HRV metrics."""

import logging
from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass
class RRSeries:
    """
    Träger-Objekt für eine RR-Zeitreihe mit Artefakt-Maske.
    Wird zwischen ecg.py und hrv_freq.py ausgetauscht — niemals rohe Arrays.
    """
    rr_ms:         np.ndarray   # alle RR-Intervalle in ms (inkl. Artefakte)
    rr_times_s:    np.ndarray   # Zeitstempel der R-Peaks (Sekunden)
    artifact_mask: np.ndarray   # bool-Array, True = Artefakt

    @property
    def clean_rr(self) -> np.ndarray:
        """Gefilterte RR-Intervalle (Artefakte ausgeschlossen)."""
        return self.rr_ms[~self.artifact_mask]

    @property
    def clean_times(self) -> np.ndarray:
        """Zeitstempel der sauberen RR-Intervalle."""
        return self.rr_times_s[~self.artifact_mask]

    @property
    def artifact_pct(self) -> float:
        return float(self.artifact_mask.mean() * 100) if len(self.artifact_mask) else 0.0

    @property
    def n_clean(self) -> int:
        return int((~self.artifact_mask).sum())

    @property
    def is_analyzable(self) -> bool:
        """Mindestanforderungen für valide HRV-Analyse (Task Force 1996: ≥ 5 min / ~300 Schläge)."""
        return self.n_clean >= 50 and self.artifact_pct < 30.0


# Hier stand bis 2026-08-12 eine zweite, TOTE EKG-Kette: `preprocess_ecg()` (Bandpass
# 0,5–40 Hz), `compute_rr_intervals()`, `compute_hrv_frequency_domain()` und die Klammer
# `run_ecg_analysis()`, die sie zusammensetzte. Sie wurde von niemandem aufgerufen, wich aber
# vom tatsächlich benutzten Weg ab — wer die Datei von oben las, musste schließen, die
# EKG-Kette beginne mit einem 0,5–40-Hz-Vorfilter. Sie tut es nicht.
#
# Der wirkliche Pfad: detect_r_peaks_polarity_safe() → build_rr_series() →
# compute_hrv_time_domain() bzw. analysis/hrv_freq.py::compute_frequency_domain().
# Der einzige Filter darin ist der 5–15-Hz-Bandpass INNERHALB von detect_r_peaks().
# Siehe docs/PREPROCESSING.md.


def detect_r_peaks(signal: np.ndarray, sfreq: float) -> np.ndarray:
    """
    Pan-Tompkins QRS-Detektor (vereinfacht): Bandpass 5-15 Hz → Differentiation
    → Squaring → Moving-Window-Integration → adaptive Threshold.
    Robuster gegen T-Wellen und Artefakte als einfaches find_peaks.
    """
    from scipy.signal import butter, filtfilt, find_peaks

    nyq = sfreq / 2

    # 1) Bandpass 5–15 Hz hebt QRS-Komplex hervor, dämpft T-Wellen und Baseline
    b, a = butter(2, [5 / nyq, 15 / nyq], btype="band")
    filtered = filtfilt(b, a, signal)

    # 2) Differentiation (betont Flanken)
    diff = np.diff(filtered, prepend=filtered[0])

    # 3) Squaring (alle positiv, nichtlinear verstärkt)
    squared = diff ** 2

    # 4) Moving-Window-Integration (150 ms Fenster)
    win = max(1, int(sfreq * 0.150))
    integrated = np.convolve(squared, np.ones(win) / win, mode="same")

    # 5) Adaptive Threshold + Mindestabstand 300 ms (max ~200 bpm)
    threshold = np.percentile(integrated, 98) * 0.25
    min_dist = int(sfreq * 0.300)
    candidates, _ = find_peaks(integrated, distance=min_dist, height=threshold)

    # 6) Rückschieben: tatsächlicher R-Peak im Originalsignal (±40 ms)
    window = int(sfreq * 0.040)
    refined = []
    for p in candidates:
        lo = max(0, p - window)
        hi = min(len(signal) - 1, p + window)
        refined.append(lo + int(np.argmax(signal[lo : hi + 1])))
    return np.array(refined, dtype=int)


# ── W1: validierte R-Zacken-Detektion (publizierte Algorithmen) ────────────────
def detect_polarity_flip(signal: np.ndarray, sfreq: float, candidates=None,
                         half_win_ms: float = 60.0) -> bool:
    """Robuste Polaritäts-Entscheidung: vergleicht den Median der lokalen Extremwert-BETRÄGE
    (±half_win_ms um jeden Kandidaten-Peak) statt nur des Vorzeichens am Peak-Sample selbst —
    bei biphasischer QRS-Form kann ein Detektor auf einem kleinen positiven Nebenpunkt sitzen,
    während der dominante Ausschlag (z. B. tiefe S-Zacke) deutlich größer und negativ ist
    (gefunden 2026-08-08 an Referenzfall B). `candidates` = grobe Peak-Kandidaten (z. B. aus
    `detect_r_peaks`); wenn None, wird `detect_r_peaks` intern aufgerufen. Gibt True zurück,
    wenn geflippt werden sollte (R-Zacke ist im Rohsignal negativ dominant). Siehe
    [[project_edf_rhythm_screening]] für die Herleitung und den zugehörigen Nachverfeinerungs-
    Bug in `refine_peaks`/`detect_r_peaks`, den dieser Flip VOR der Verfeinerung vermeidet.

    **Filterung vor der Entscheidung (Fix 2026-11-26).** Bis dahin wurden `max()`
    und `min()` auf dem Signal so verglichen, wie der Aufrufer es übergab. Das machte das
    Ergebnis davon abhängig, ob die aufrufende Stelle VOR oder NACH ihrem Anzeige-Bandpass
    fragte. Ursächlich ist der TIEFPASS-Anteil: hochfrequentes Rauschen erzeugt schmale
    positive Spitzen, die `max()` anheben, während die breitere, echte Auslenkung von der
    Glättung kaum berührt wird. Nachgemessen an `CA1773D9`: roh und nach reinem 0,5-Hz-
    Hochpass bleibt die Entscheidung `False`, schon ein reiner 40-Hz-Tiefpass dreht sie auf
    `True` (max +0,352 → +0,307 mV, min praktisch unverändert). Eine wandernde Grundlinie war
    hier NICHT die Ursache — das war die erste, widerlegte Vermutung. In der App entschieden drei
    Stellen unterschiedlich (`core/shared.py::load_and_prepare` und
    `views/channel_report.py` auf dem Rohsignal, `views/ecg_hrv.py` nach eigener Filterung),
    und dieselbe Aufnahme erschien je nach Seite aufrecht oder invertiert.
    Realer Fall `CA1773D9` (POL X1, nahezu symmetrischer QRS, Verhältnis der Beträge 0,93 —
    die Entscheidung hing an 7 %): roh median(max) +0,352 mV gegen median(min) −0,328 mV
    ⇒ `False`; nach Bandpass +0,318 gegen −0,358 mV ⇒ `True`.
    Die Ensemble-Mittelung über alle Schläge zeigt R, P und T eindeutig negativ — `True` ist
    die richtige Antwort, der ungefilterte Pfad irrte.
    Die Entscheidung wird jetzt IMMER auf einem intern bandpassgefilterten Signal getroffen,
    unabhängig davon, was übergeben wurde. Damit liefert die Funktion für dieselbe Aufnahme
    überall dasselbe Ergebnis. Das zurückgegebene `bool` bezieht sich weiterhin auf das
    übergebene Signal; gefiltert wird nur für die Entscheidung, nie für den Aufrufer.
    Gemessen über alle 92 lokal vorliegenden Aufnahmen mit POL X1: 88 eindeutig, 3 knapp und
    unverändert, **genau eine** (`CA1773D9`) ändert ihr Ergebnis — und zwar zum Richtigen.
    """
    sig = _flip_decision_band(signal, sfreq)
    if candidates is None:
        # Auch die Kandidaten auf dem gefilterten Signal suchen: würden sie auf dem roh
        # übergebenen Signal bestimmt, hinge ihre Lage bei verrauschten Aufnahmen wieder vom
        # Filterzustand des Aufrufers ab — und damit über die Fensterlage erneut das
        # Ergebnis. Nur so ist die Entscheidung wirklich eingangsunabhängig
        # (nachgewiesen in tests/test_polaritaet_konsistenz.py).
        candidates = detect_r_peaks(sig, sfreq)
    if len(candidates) == 0:
        return False
    half_w = int(half_win_ms / 1000.0 * sfreq)
    max_amps, min_amps = [], []
    for p in candidates:
        lo, hi = max(0, p - half_w), min(len(sig), p + half_w)
        seg = sig[lo:hi]
        if len(seg):
            max_amps.append(seg.max()); min_amps.append(seg.min())
    if not max_amps:
        return False
    return bool(abs(np.median(min_amps)) > abs(np.median(max_amps)))


# Band für die Polaritäts-Entscheidung: 0,5–40 Hz, identisch mit dem EKG-Anzeigeband, das die
# App ohnehin überall verwendet (`core/shared.py::load_and_prepare`, `views/ecg_hrv.py`).
# Genau dieselbe Grenze zu nehmen ist der Kern des Fixes: eine Stelle, die bereits gefiltert
# übergibt, und eine, die roh übergibt, kommen dadurch zwangsläufig zum selben Ergebnis.
# Wirksam ist vor allem die obere Grenze (siehe `detect_polarity_flip`); die untere ist
# mitgenommen, damit das Band exakt dem Anzeigeband entspricht.
_FLIP_BAND_HZ = (0.5, 40.0)


def _flip_decision_band(signal: np.ndarray, sfreq: float) -> np.ndarray:
    """Signal für die Polaritäts-Entscheidung ins EKG-Band bringen (s. `detect_polarity_flip`).

    Nur für die Entscheidung — das Ergebnis wird nie an den Aufrufer zurückgegeben, dessen
    Signal bleibt unangetastet.

    Bewusst defensiv: schlägt die Filterung fehl (zu kurzes Signal für `filtfilt`, oder eine
    Abtastrate, bei der die obere Grenze über Nyquist läge), wird das Signal unverändert
    zurückgegeben. Eine etwas schlechtere Entscheidung ist hier besser als eine Ausnahme, die
    eine ganze Seite abstürzen lässt — der Aufrufer hat keinen sinnvollen Weg, darauf zu
    reagieren.
    """
    from scipy.signal import butter, filtfilt

    lo_hz, hi_hz = _FLIP_BAND_HZ
    nyq = sfreq / 2.0
    if nyq <= lo_hz:
        return signal
    try:
        if nyq <= hi_hz:
            # Abtastrate zu niedrig für den Tiefpass — dann wenigstens hochpassfiltern.
            b, a = butter(2, lo_hz / nyq, btype="high")
        else:
            b, a = butter(4, [lo_hz / nyq, hi_hz / nyq], btype="band")
        return filtfilt(b, a, signal)
    except ValueError:
        return signal


def detect_r_peaks_polarity_safe(signal: np.ndarray, sfreq: float) -> tuple:
    """Kompletter, bugfreier Erkennungspfad: grobe Kandidaten (polaritätsunabhängig) → Flip-
    Entscheidung → bei Bedarf flippen → ERST DANACH exakt verfeinern. Vermeidet den Bug, bei
    dem `refine_peaks`/`detect_r_peaks`s interne argmax-Verfeinerung bei invertiertem Kanal
    auf einen Nebenpunkt statt die echte R-Zacke springt (strukturierte statt zufällige
    Zeitfehler → sichtbare Cluster im Tachogramm, siehe [[project_edf_rhythm_screening]]).

    Rückgabe: (signal_polaritaetskorrigiert, peaks, was_flipped).
    """
    candidates = detect_r_peaks(signal, sfreq)
    was_flipped = detect_polarity_flip(signal, sfreq, candidates)
    sig = -signal if was_flipped else signal
    peaks = refine_peaks(sig, candidates, sfreq, win_ms=40.0) if len(candidates) else candidates
    return sig, peaks, was_flipped


def flip_diagnostic(signal: np.ndarray, sfreq: float) -> dict:
    """Diagnose-Hilfsfunktion NUR für die UI-Visualisierung "mit vs. ohne Flip" (User-Anfrage
    2026-08-08) — reproduziert bewusst den alten, fehleranfälligen Pfad (Peak-Erkennung/
    -verfeinerung VOR dem Flip) neben dem korrigierten Pfad, um den Effekt an der konkreten
    Aufnahme sichtbar zu machen. NICHT für die eigentliche Analyse verwenden — dafür
    `detect_r_peaks_polarity_safe()`.

    Rückgabe: {"rr_ohne_ms", "t_ohne_s", "rr_mit_ms", "t_mit_s", "std_ohne", "std_mit",
    "was_flipped"}.
    """
    candidates = detect_r_peaks(signal, sfreq)
    peaks_ohne = refine_peaks(signal, candidates, sfreq, win_ms=40.0) if len(candidates) else candidates
    rr_ohne = np.diff(peaks_ohne) / sfreq * 1000.0
    t_ohne = peaks_ohne[:-1] / sfreq

    sig_mit, peaks_mit, was_flipped = detect_r_peaks_polarity_safe(signal, sfreq)
    rr_mit = np.diff(peaks_mit) / sfreq * 1000.0
    t_mit = peaks_mit[:-1] / sfreq

    return {"rr_ohne_ms": rr_ohne, "t_ohne_s": t_ohne, "rr_mit_ms": rr_mit, "t_mit_s": t_mit,
            "std_ohne": float(np.std(rr_ohne)) if len(rr_ohne) else float("nan"),
            "std_mit": float(np.std(rr_mit)) if len(rr_mit) else float("nan"),
            "was_flipped": was_flipped}


def refine_peaks(signal: np.ndarray, peaks, sfreq: float, win_ms: float = 50.0) -> np.ndarray:
    """Schiebt jede Detektion auf das echte R-Zacken-Maximum im ±win_ms-Fenster.

    Entscheidend für HRV: konsistente Fiducial-Punkte reduzieren Timing-Jitter (sonst
    stark überschätztes RMSSD/pNN50). Wird auf ALLE Detektoren gleich angewandt.
    """
    w = int(sfreq * win_ms / 1000.0)
    out = []
    for p in peaks:
        p = int(p)
        lo, hi = max(0, p - w), min(len(signal), p + w + 1)
        if hi > lo:
            out.append(lo + int(np.argmax(signal[lo:hi])))
    return np.array(sorted(set(out)), dtype=int)


#: Rückgabe von :func:`detect_r_peaks_validated_ex` — trägt neben den Peaks IMMER mit, welcher
#: Detektor tatsächlich gelaufen ist. Ohne diese Information beschriften die Aufrufer das
#: Ergebnis falsch: `detect_r_peaks_validated()` fällt in DREI Fällen still auf den eigenen
#: Detektor zurück (Bibliothek fehlt, Detektor wirft, zu wenige Peaks). Vorher stand dann z. B.
#: „Hamilton 2002 (py-ecg-detectors)" über Zahlen des eigenen Detektors, und die
#: Vergleichsspalten „Standard (eigen)" / „Validiert" im Report zeigten identische Werte,
#: obwohl sie einen Methodenvergleich behaupteten.
@dataclass
class DetectorResult:
    peaks: np.ndarray
    method: str        # tatsächlich gelaufen: "hamilton"/"pan_tompkins"/… oder "eigen"
    fell_back: bool    # True = der angeforderte validierte Detektor lief NICHT
    reason: str = ""   # nur bei fell_back gesetzt, für Anzeige/Diagnose
    coverage_gaps: tuple = ()   # ((start_s, end_s), …) Abschnitte ohne einen einzigen Schlag
    coverage_frac: float = 1.0  # Anteil der Aufnahme mit plausibler Schlagfolge

    @property
    def is_validated(self) -> bool:
        return not self.fell_back

    @property
    def has_coverage_gap(self) -> bool:
        """True, wenn der Detektor über einen längeren Abschnitt gar nichts gefunden hat.

        Das ist der gefährlichere Fehlerfall gegenüber `fell_back`: dort weiß man, dass
        etwas anderes gerechnet wurde. Hier liefert der Detektor ein Ergebnis, das plausibel
        AUSSIEHT und dem ein Drittel der Aufnahme fehlt (nachgewiesen für Hamilton und
        Pan-Tompkins nach einem Amplitudensprung, siehe
        tests/test_ecg_pipeline.py::test_hamilton_und_pan_tompkins_brechen_nach_dem_
        amplitudensprung_ab). Eine HRV-Auswertung darauf wäre falsch, ohne dass es auffiele.
        """
        return bool(self.coverage_gaps)


_VALIDATED_METHODS = ("hamilton", "pan_tompkins", "christov", "engzee", "two_average")


def validated_detectors_available() -> bool:
    """True, wenn py-ecg-detectors installiert ist. Für die Oberfläche gedacht, damit sie
    validierte Detektoren gar nicht erst als wählbar anbietet, statt sie anzubieten und dann
    stillschweigend etwas anderes zu rechnen."""
    try:
        import ecgdetectors  # noqa: F401
        return True
    except Exception:
        return False


#: Ab dieser Lücke ohne einen einzigen Schlag gilt ein Abschnitt als nicht abgedeckt.
#: 10 s sind rund 10–15 Schläge — das ist keine Bradykardie mehr und keine einzelne
#: verpasste R-Zacke, sondern ein ausgefallener Detektor. Bewusst großzügig: eine echte
#: Asystolie dieser Länge wäre ebenfalls ein Befund, den man sehen will.
COVERAGE_GAP_S = 10.0

#: Relative Abweichung zwischen Detektor-Herzfrequenz und der QRS-Rate des Kanalklassifizierers,
#: ab der die Oberfläche warnt.
RATE_MISMATCH_REL = 0.25


def detector_rate_bpm(rr_ms_raw) -> float:
    """Mittlere Herzfrequenz (min^-1) aus den ungereinigten RR-Intervallen des Detektors.

    Rechnet bewusst wie ``core/channel_classifier.py`` (dort: Intervalle ausserhalb
    0,5–1,7 x Median verwerfen, dann 60 / mittleres RR), damit beide Raten vergleichbar sind.
    Der Median allein wäre bei Doppelzählung (abwechselnd kurz/lang) ein Zufallstreffer; der
    Mittelwert über die gefilterten Intervalle gibt die Doppelzählung korrekt als ~2x Rate
    wieder. Nähte und kurze Aussetzer fallen durch den Filter. Gibt 0.0 zurück, wenn zu wenig
    Daten vorliegen.
    """
    rr = np.asarray(rr_ms_raw, dtype=float) / 1000.0
    rr = rr[rr > 0]
    if len(rr) < 5:
        return 0.0
    med = np.median(rr)
    rr = rr[(rr > med * 0.5) & (rr < med * 1.7)]
    if len(rr) < 4 or rr.mean() <= 0:
        return 0.0
    return float(60.0 / rr.mean())


def rate_mismatch(detector_bpm: float, classifier_bpm: float,
                  threshold: float = RATE_MISMATCH_REL) -> bool:
    """True, wenn beide Raten gültig sind und relativ (zur Klassifizierer-Rate) um mehr als
    `threshold` auseinanderliegen. Fehlt eine Rate (<= 0), gibt es keinen Befund — lieber
    kein Hinweis als ein falscher."""
    if detector_bpm <= 0 or classifier_bpm <= 0:
        return False
    return abs(detector_bpm - classifier_bpm) / classifier_bpm > threshold


def coverage_gaps(peaks: np.ndarray, sfreq: float, duration_s: float,
                  min_gap_s: float = COVERAGE_GAP_S):
    """Abschnitte, in denen der Detektor über `min_gap_s` hinweg nichts gefunden hat.

    Geprüft wird auch der Anfang und das Ende der Aufnahme, nicht nur die Abstände zwischen
    Schlägen — genau dort trat der reale Fall auf: die Detektoren hörten bei 409 s auf und
    die letzten 190 s blieben leer, ohne dass zwischen zwei Schlägen je eine Lücke stand.
    """
    if duration_s <= 0:
        return ()
    if len(peaks) == 0:
        return ((0.0, float(duration_s)),)
    t = np.asarray(peaks, dtype=float) / float(sfreq)
    grenzen = np.concatenate(([0.0], t, [float(duration_s)]))
    luecken = []
    for a, b in zip(grenzen[:-1], grenzen[1:]):
        if b - a >= min_gap_s:
            luecken.append((round(float(a), 1), round(float(b), 1)))
    return tuple(luecken)


def _with_coverage(res: "DetectorResult", sfreq: float, duration_s: float) -> "DetectorResult":
    luecken = coverage_gaps(res.peaks, sfreq, duration_s)
    fehlend = sum(b - a for a, b in luecken)
    return DetectorResult(res.peaks, res.method, res.fell_back, res.reason,
                          luecken,
                          round(max(0.0, 1.0 - fehlend / duration_s), 4) if duration_s else 1.0)


def detect_r_peaks_validated_ex(signal: np.ndarray, sfreq: float,
                                method: str = "hamilton") -> DetectorResult:
    """Wie :func:`detect_r_peaks_validated`, gibt aber zusätzlich zurück, welcher Detektor
    wirklich gelaufen ist. Für alles verwenden, was das Ergebnis benennt oder es dem eigenen
    Detektor gegenüberstellt.

    Methoden: 'hamilton' (Hamilton 2002, robust — Default), 'pan_tompkins' (Pan-Tompkins 1985),
    'christov' (Christov 2004), 'engzee' (Engelse-Zeelenberg), 'two_average' (Elgendi 2013).
    """
    dauer_s = len(signal) / float(sfreq) if sfreq else 0.0

    def _fallback(reason: str) -> DetectorResult:
        return _with_coverage(
            DetectorResult(detect_r_peaks(signal, sfreq), "eigen", True, reason),
            sfreq, dauer_s)

    try:
        from ecgdetectors import Detectors
    except Exception:
        return _fallback("py-ecg-detectors ist nicht installiert")

    if method not in _VALIDATED_METHODS:
        return _fallback(f"unbekannte Methode {method!r}")

    det = Detectors(float(sfreq))
    fn = {
        "hamilton": det.hamilton_detector, "pan_tompkins": det.pan_tompkins_detector,
        "christov": det.christov_detector, "engzee": det.engzee_detector,
        "two_average": det.two_average_detector,
    }[method]
    try:
        raw = fn(np.asarray(signal, dtype=float))
    except Exception as exc:
        return _fallback(f"Detektor brach ab ({exc.__class__.__name__})")
    if len(raw) < 3:
        return _fallback(f"nur {len(raw)} R-Zacken erkannt (mind. 3 nötig)")
    return _with_coverage(
        DetectorResult(refine_peaks(signal, raw, sfreq), method, False), sfreq, dauer_s)


def detect_r_peaks_validated(signal: np.ndarray, sfreq: float,
                             method: str = "hamilton") -> np.ndarray:
    """Nur die Peaks — für Aufrufer, die das Ergebnis NICHT nach Methode benennen.
    Wer beschriftet oder vergleicht, nimmt :func:`detect_r_peaks_validated_ex`."""
    return detect_r_peaks_validated_ex(signal, sfreq, method).peaks


#: Untere/obere physiologische Grenze eines RR-Intervalls in ms.
RR_MIN_MS, RR_MAX_MS = 300.0, 2000.0
#: Hampel-Filter: halbes Fenster und Schwelle in robusten Standardabweichungen.
RR_HAMPEL_HALBFENSTER, RR_HAMPEL_K = 5, 3.0
#: Lokaler Medianvergleich: halbes Fenster und zulässige relative Abweichung.
RR_LOKAL_HALBFENSTER, RR_LOKAL_MAX_ABW = 6, 0.25
#: Globaler Medianvergleich: zulässiger Bereich als Vielfaches des Gesamtmedians.
RR_GLOBAL_LO, RR_GLOBAL_HI = 0.5, 1.8
#: Lauflänge identischer RR-Werte, ab der ein Signal-Dropout angenommen wird.
#:
#: Gemessen am 30.12.2026 an 16 echten Aufnahmen: Läufe gleicher RR-Werte entstehen dort
#: durch die **Quantisierung** der Abtastrate, nicht durch Dropout. Bei 200 Hz liegt das
#: RR-Raster bei 5 ms; eine regelmäßige Aufnahme hat dann nur wenige verschiedene Werte
#: (`CA17732P`: 71 Werte auf 1491 Intervallen, 25,2 % gleiche Nachbarn) und die Läufe
#: erreichen höchstens 8, meist 5. Ein echter Dropout — der Detektor erzeugt gleichmäßige
#: Falschzacken — ergibt Läufe von Dutzenden (synthetisch geprüft: 40).
#:
#: Die alte Schwelle von 3 lag mitten im Quantisierungsbereich und verwarf dadurch
#: ausgerechnet die **regelmäßigen** Aufnahmen: bei `CA17732P` 295 von 1491 Intervallen, die
#: allesamt bei 740–850 ms liegen, also am RR-Median von 805 ms. Vorhofflimmern mit hoher
#: Variabilität (111 verschiedene Werte) blieb unberührt — das Kriterium wirkte genau
#: verkehrt herum. Die Schwelle 12 ist an 16 Aufnahmen plausibel, nicht validiert.
RR_DROPOUT_LAUF = 12


def rr_artefaktmaske(rr_ms: np.ndarray) -> np.ndarray:
    """Die **kanonische** Artefaktbereinigung einer RR-Reihe. True = Artefakt.

    Eine Quelle für Anwendung, Reports und Benchmark. Bis 30.12.2026 gab es zwei Ketten
    (Review R8, Punkt 1.12 in `docs/REVIEW_TRACKER.md`): diese Funktion hier — damals
    3-stufig, direkt in `build_rr_series` — für Benchmark, Excel-Korrekturspalte und zwei
    Seiten, und eine 4-stufige in `views/ecg_hrv.py::compute_rr` für Oberfläche, PDF und
    Export. An echten Aufnahmen mit **identischen** R-Zacken wich der RMSSD um bis zu
    13,7 ms ab (`CA17732P`: 10,0 gegen 23,7 ms, also mehr als das Doppelte), und die alte
    Benchmark-Kette verwarf durchweg ein Vielfaches an Intervallen (bis zum Zwölffachen).
    Kanonisch ist die Kette der Anwendung geworden, weil sie alle Hauptausgaben speist.

    Stufen:
      1. physiologisch implausibel (< `RR_MIN_MS`, > `RR_MAX_MS`) — hart ausgeschlossen,
         und zwar **vor** den übrigen Stufen, damit ein Ausreißer die lokalen Mediane und
         die robuste Streuung nicht mitverschiebt.
      2. Hampel-Filter über den gleitenden Median (robuste Streuung, `RR_HAMPEL_K` × MAD).
      3. globaler Medianvergleich (`RR_GLOBAL_LO`–`RR_GLOBAL_HI`), erst ab 10 Intervallen.
      4. lokaler Medianvergleich über die Nachbarn (`RR_LOKAL_MAX_ABW`).
      5. Signal-Dropout: Läufe identischer Werte ab `RR_DROPOUT_LAUF`.

    Das Kriterium der alten Benchmark-Kette (> 20 % vom gleitenden Median über Fenster 5)
    ist bewusst **nicht** übernommen: Bei absoluter Arrhythmie weicht per Definition jeder
    Schlag stark vom Nachbarn ab, weshalb es dort systematisch echte Schläge verwarf
    (Cross-Report-Abgleich 09.08.2026, SDNN +6,6 % an der Vorhofflimmer-Referenzdatei).
    """
    rr = np.asarray(rr_ms, dtype=float)
    n = len(rr)
    artefakt = np.zeros(n, dtype=bool)
    if n == 0:
        return artefakt

    # Stufe 1 — physiologische Grenzen, hart und zuerst
    plausibel = (rr > RR_MIN_MS) & (rr < RR_MAX_MS)
    artefakt |= ~plausibel
    rr1 = rr[plausibel]
    if len(rr1) == 0:
        return artefakt

    behalten = np.ones(len(rr1), dtype=bool)

    # Stufe 2 — Hampel
    for i in range(len(rr1)):
        lo = max(0, i - RR_HAMPEL_HALBFENSTER)
        hi = min(len(rr1), i + RR_HAMPEL_HALBFENSTER + 1)
        fenster = rr1[lo:hi]
        med = np.median(fenster)
        sigma = 1.4826 * np.median(np.abs(fenster - med))
        if sigma > 0 and abs(rr1[i] - med) > RR_HAMPEL_K * sigma:
            behalten[i] = False

    # Stufe 3 — globaler Medianvergleich (nur bei genug Intervallen aussagekräftig)
    if len(rr1) > 10:
        global_median = np.median(rr1[behalten] if behalten.any() else rr1)
        behalten &= (rr1 > global_median * RR_GLOBAL_LO) & (rr1 < global_median * RR_GLOBAL_HI)

    # Stufe 4 — lokaler Medianvergleich über die Nachbarn (ohne den Wert selbst)
    for i in range(len(rr1)):
        lo = max(0, i - RR_LOKAL_HALBFENSTER)
        hi = min(len(rr1), i + RR_LOKAL_HALBFENSTER + 1)
        nachbarn = np.concatenate([rr1[lo:i], rr1[i + 1:hi]])
        if len(nachbarn) < 3:
            continue
        lokal_med = np.median(nachbarn)
        if lokal_med > 0 and abs(rr1[i] - lokal_med) / lokal_med > RR_LOKAL_MAX_ABW:
            behalten[i] = False

    # Stufe 5 — Signal-Dropout: lange Läufe identischer Werte
    start = 0
    for i in range(1, len(rr1) + 1):
        if i == len(rr1) or rr1[i] != rr1[i - 1]:
            if i - start >= RR_DROPOUT_LAUF:
                behalten[start:i] = False
            start = i

    artefakt[np.where(plausibel)[0][~behalten]] = True
    return artefakt


def build_rr_series(r_peaks: np.ndarray, sfreq: float) -> Optional[RRSeries]:
    """Erstellt eine RRSeries mit Artefakt-Maske aus R-Peak-Indizes.

    Bereinigt wird über :func:`rr_artefaktmaske` — dieselbe Kette wie in Oberfläche, PDF
    und Export. Vor dem 30.12.2026 rechnete diese Funktion eine eigene, strengere Kette;
    siehe die Begründung dort.
    """
    if len(r_peaks) < 3:
        return None

    rr_ms   = np.diff(r_peaks).astype(float) / sfreq * 1000
    times_s = r_peaks[:-1].astype(float) / sfreq
    return RRSeries(rr_ms=rr_ms, rr_times_s=times_s, artifact_mask=rr_artefaktmaske(rr_ms))


def compute_hrv_time_domain(rr_ms: np.ndarray) -> dict:
    """Compute standard time-domain HRV metrics."""
    if len(rr_ms) < 5:
        return {}

    successive_diff = np.diff(rr_ms)

    mean_rr = float(np.mean(rr_ms))
    sdnn    = float(np.std(rr_ms, ddof=1))
    # NN50: Absolutzahl aufeinanderfolgender NN-Intervalle mit Differenz > 50 ms.
    # NeuroFax gibt sowohl Absolutzahl (RR50) als auch Prozent (pNN50) aus.
    nn50    = int(np.sum(np.abs(successive_diff) > 50))
    # CV% = Variationskoeffizient direkt aus der RR-Zeitreihe (SDNN/mean_RR × 100).
    # Direkt aus float-Werten gerechnet, damit sich keine Rundungsfehler aus den
    # bereits gerundeten Anzeigewerten SDNN und mean_RR aufsummieren.
    cv_pct  = (sdnn / mean_rr * 100.0) if mean_rr > 0 else 0.0
    # pNN20 (Schwelle 20 ms) — sensitiver als pNN50 bei geringer Variabilität.
    nn20    = int(np.sum(np.abs(successive_diff) > 20))
    # Poincaré-Deskriptoren: SD1 (kurzfristig/vagal), SD2 (langfristig).
    sdsd    = float(np.std(successive_diff, ddof=1)) if len(successive_diff) > 1 else 0.0
    sd1     = float(np.sqrt(0.5) * sdsd)
    sd2     = float(np.sqrt(max(2.0 * sdnn**2 - 0.5 * sdsd**2, 0.0)))

    return {
        "mean_rr_ms": round(mean_rr, 1),
        "mean_hr_bpm": round(60000 / mean_rr, 1),
        "sdnn_ms": round(sdnn, 1),
        "cv_pct": round(cv_pct, 2),
        "rmssd_ms": round(float(np.sqrt(np.mean(successive_diff**2))), 1),
        "pnn50_pct": round(float(nn50 / len(successive_diff) * 100), 1),
        "nn50_count": nn50,
        "pnn20_pct": round(float(nn20 / len(successive_diff) * 100), 1),
        "sd1_ms": round(sd1, 1),
        "sd2_ms": round(sd2, 1),
        "sd2_sd1_ratio": round(sd2 / sd1, 2) if sd1 > 0 else None,
        "min_rr_ms": round(float(np.min(rr_ms)), 1),
        "max_rr_ms": round(float(np.max(rr_ms)), 1),
        "n_beats": len(rr_ms) + 1,
    }


def dfa_alpha1(rr_ms: np.ndarray, scale_min: int = 4, scale_max: int = 16):
    """Detrended Fluctuation Analysis — Kurzzeit-Skalenexponent α₁ (Peng et al. 1995).

    Misst die **fraktale Korrelationsstruktur** der RR-Reihe, nicht ihre Größe:
      α₁ ≈ 1.0  → gesunde 1/f-Dynamik („pink noise"), langreichweitig korreliert
      α₁ → 0.5  → unkorreliertes weißes Rauschen (Verlust der Korrelation:
                  Fatigue, autonome Dysregulation, hohe Belastung)
      α₁ → 1.5  → Brown'sches Rauschen (integriertes weißes Rauschen)

    Ablauf: (1) integriertes Profil y(k)=Σ(RR−mean); (2) in nicht überlappende
    Fenster der Länge n zerlegen; (3) je Fenster linearen Trend abziehen, RMS bilden;
    (4) F(n)=RMS über alle Fenster; (5) α₁ = Steigung von log F(n) über log n
    im Skalenbereich 4–16 Schläge.

    Rückgabe: dict(alpha1, scales, F) oder None (zu wenige Schläge).
    """
    x = np.asarray(rr_ms, dtype=float)
    N = len(x)
    if N < max(30, scale_max * 2):
        return None
    y = np.cumsum(x - x.mean())
    scales, F = [], []
    for n in range(scale_min, scale_max + 1):
        n_win = N // n
        if n_win < 1:
            continue
        t = np.arange(n)
        var_list = []
        for w in range(n_win):
            seg = y[w * n:(w + 1) * n]
            coef = np.polyfit(t, seg, 1)
            trend = np.polyval(coef, t)
            var_list.append(np.mean((seg - trend) ** 2))
        if var_list:
            F.append(float(np.sqrt(np.mean(var_list))))
            scales.append(n)
    if len(F) < 4:
        return None
    logn = np.log10(scales)
    logF = np.log10(F)
    alpha1 = float(np.polyfit(logn, logF, 1)[0])
    return {"alpha1": alpha1, "scales": np.array(scales), "F": np.array(F)}


def edr_from_ecg(ecg: np.ndarray, r_peaks: np.ndarray, fs: float,
                 resp_band=(0.1, 0.5), fs_interp: float = 4.0):
    """ECG-Derived Respiration (EDR) aus der R-Zacken-Amplituden-Modulation.

    Die Atmung verschiebt die elektrische Herzachse (Zwerchfell-/Thoraxbewegung) →
    die **R-Zacken-Amplitude** schwankt mit dem Atemzyklus. Aus dieser Modulation
    lässt sich ein Atemsignal rekonstruieren — auch wenn die respiratorische
    Sinusarrhythmie (RSA/HF-Peak) schwach ist. Einkanal-Ansatz (Moody et al. 1985).

    Ablauf: R-Amplituden je Schlag → PCHIP-Interpolation auf gleichmäßiges Raster →
    Bandpass 0.1–0.5 Hz (6–30 /min) → dominante Frequenz (Welch) = Atemfrequenz.

    Rückgabe: dict(t, edr, resp_freq_hz, resp_rate_bpm, quality, amp_t, amp) oder None.
    """
    from scipy.interpolate import PchipInterpolator
    from scipy.signal import butter, filtfilt, welch

    r_peaks = np.asarray(r_peaks)
    if len(r_peaks) < 8:
        return None
    amps = np.asarray(ecg, dtype=float)[r_peaks]
    t = r_peaks / fs
    if t[-1] - t[0] < 20:                      # < 20 s → Atemfrequenz nicht robust
        return None

    t_even = np.arange(t[0], t[-1], 1.0 / fs_interp)
    if len(t_even) < 32:
        return None
    edr = PchipInterpolator(t, amps)(t_even)
    edr = edr - edr.mean()

    nyq = fs_interp / 2.0
    try:
        b, a = butter(2, [resp_band[0] / nyq, min(resp_band[1] / nyq, 0.99)], btype="band")
        edr_bp = filtfilt(b, a, edr)
    except Exception:
        logging.getLogger(__name__).warning("Fehler abgefangen, Ersatzwert verwendet", exc_info=True)
        edr_bp = edr

    nperseg = int(min(len(edr_bp), fs_interp * 60))
    freqs, psd = welch(edr_bp, fs=fs_interp, nperseg=nperseg)
    band = (freqs >= resp_band[0]) & (freqs <= resp_band[1])
    if band.sum() < 2:
        return None
    fpk = float(freqs[band][np.argmax(psd[band])])
    # Qualität: spektrale Konzentration am Gipfel (Peak vs. Median im Atemband)
    _med = float(np.median(psd[band])) or 1e-30
    quality = float(np.max(psd[band]) / _med)

    return {
        "t": t_even, "edr": edr_bp,
        "resp_freq_hz": fpk, "resp_rate_bpm": fpk * 60.0,
        "quality": quality,
        "amp_t": t, "amp": amps - amps.mean(),
    }


def dfa_alpha12(rr_ms: np.ndarray, scales1=(4, 16), scales2=(16, 64), overlap: float = 0.5):
    """DFA mit **überlappenden** Fenstern und BEIDEN Skalensteigungen (G6, Goldstandard).

    Ergänzt `dfa_alpha1` (nicht überlappend, nur α₁) — diese bleibt Default in den
    bestehenden Seiten. Hier:
      α₁ = Kurzzeit-Steigung (4–16 Schläge)  · vagale/schnelle Regulation
      α₂ = Langzeit-Steigung (16–64 Schläge) · langsame/sympathische & humorale Anteile
    Überlappende Fenster (50 %) verbessern die Statistik je Skala (Peng 1995; Standard-DFA).

    Rückgabe: {alpha1, alpha2, scales, F} oder None (zu kurze Reihe; α₂ braucht ~≥256 Schläge).
    """
    x = np.asarray(rr_ms, dtype=float)
    n_beats = len(x)
    if n_beats < 32:
        return None
    y = np.cumsum(x - x.mean())

    def _F(n: int) -> float:
        step = max(1, int(round(n * (1.0 - overlap))))
        idx = np.arange(n)
        res = []
        for s in range(0, n_beats - n + 1, step):
            seg = y[s:s + n]
            p = np.polyfit(idx, seg, 1)
            res.append(np.mean((seg - np.polyval(p, idx)) ** 2))
        return float(np.sqrt(np.mean(res))) if res else float("nan")

    scales = sorted(set(list(range(scales1[0], scales1[1] + 1)) +
                        list(range(scales2[0], scales2[1] + 1, 2))))
    scales = [n for n in scales if n <= n_beats // 4]
    if len(scales) < 4:
        return None
    F = {n: _F(n) for n in scales}

    def _slope(lo, hi):
        ns = [n for n in scales if lo <= n <= hi and F[n] == F[n] and F[n] > 0]
        if len(ns) < 3:
            return float("nan")
        return float(np.polyfit(np.log10(ns), np.log10([F[n] for n in ns]), 1)[0])

    return {"alpha1": _slope(*scales1), "alpha2": _slope(*scales2),
            "scales": scales, "F": [F[n] for n in scales]}


def rr_aus_datei(path, channel):
    """R-Zacken und bereinigte RR-Reihe aus einer EDF-Datei — der gemeinsame Einstieg.

    Stand bis zum 30.12.2026 als `views/ecg_hrv.py::compute_rr` in der Oberflächenschicht,
    obwohl der Rumpf streamlit-frei ist; `views/ecg_hrv.py` hält jetzt nur noch den
    zwischengespeicherten Mantel. Oberfläche, PDF, Excel und beide Reports nutzen diese
    Funktion, der Benchmark dieselbe Bereinigung über :func:`build_rr_series`.

    R-Peak-Erkennung via QRS-Band-Detektor (Pan-Tompkins, 5–15 Hz) mit
    Fiducial-Refinement auf den echten R-Zacken-Scheitel. Präzisere R-Timing-
    Bestimmung als eine Betragssignal-Schwelle → korrektes RMSSD/pNN50.
    Danach die kanonische Artefakt-Bereinigung der RR-Reihe
    (`analysis.ecg.rr_artefaktmaske` — dieselbe Kette wie Reports und Benchmark)."""
    from core.loader import load_edf
    import warnings; warnings.filterwarnings("ignore")
    _raw = load_edf(path, preload=True)
    _data, _ = _raw[:]
    _idx = _raw.ch_names.index(channel)
    fs = _raw.info["sfreq"]
    sig = _data[_idx].copy().astype(np.float64)
    sig -= sig.mean()

    # Polaritäts-Flip + Nachverfeinerung über den gemeinsamen, getesteten Helfer (analysis/ecg.py
    # — auch von views/rhythm_screening.py genutzt, damit beide Pfade konsistent bleiben).
    # Hintergrund (User-Fund 2026-08-08, siehe [[project_edf_rhythm_screening]]): die interne
    # argmax-Verfeinerung von detect_r_peaks() springt bei invertiertem Kanal (z. B. POL X1 in
    # diesem Aufnahmesystem — systematische Konvention, kein Einzelfall) NICHT zufällig, sondern
    # STRUKTURIERT neben die echte R-Zacke (auf Nebenpunkte wie T-Wellen-Anflanken) — sichtbar
    # als mehrere parallele Bänder im Tachogramm/Poincaré statt einer glatten Verteilung.
    sig, peaks, was_flipped = detect_r_peaks_polarity_safe(sig, fs)

    # Anzeigesignal (0.5–40 Hz) — nur für Amplitude & Polarität der Peaks. Auf dem bereits
    # korrekt orientierten `sig` berechnet, damit ▲/▼-Marker konsistent zur Polarität sind.
    from scipy.signal import butter, filtfilt
    nyq = fs / 2
    b, a = butter(4, [0.5/nyq, min(40/nyq, 0.99)], btype="band")
    sig_f = filtfilt(b, a, sig)

    # Polarität & Amplitude der Peaks aus dem Anzeigesignal (für ▲/▼ und Referenz)
    if len(peaks):
        polarities  = np.sign(sig_f[peaks])
        peak_amps   = np.abs(sig_f[peaks])
        peak_ref    = float(np.median(peak_amps))
    else:
        polarities  = np.array([], dtype=float)
        peak_ref    = 0.0
    threshold = peak_ref  # informativer Referenzwert (median R-Amplitude) für UI

    # Bereinigung über die kanonische Kette in analysis/ecg.py — EINE Quelle für
    # Oberfläche, PDF, Export, Reports und Benchmark (Review R8, Punkt 1.12). Bis zum
    # 30.12.2026 stand die vierstufige Logik hier als lokale Closure, während
    # `analysis.ecg.build_rr_series` eine zweite, strengere Kette rechnete; an identischen
    # R-Zacken wich der RMSSD dadurch um bis zu 13,7 ms ab.
    rr = np.diff(peaks) / fs * 1000
    mask1 = (rr > RR_MIN_MS) & (rr < RR_MAX_MS)
    artefakt = rr_artefaktmaske(rr)
    # `rr_ms_raw`/`removed_mask` beziehen sich auf die physiologisch plausiblen Intervalle:
    # implausible sind keine „entfernten Artefakte", sondern gar keine Herzschläge.
    final_mask = ~artefakt[mask1]

    peaks_s1     = peaks[:-1][mask1]
    rr_stage1    = rr[mask1]
    rr_clean     = rr_stage1[final_mask]
    peaks_clean  = peaks_s1[final_mask]
    n_removed    = int((~final_mask).sum())

    return {
        "peaks": peaks, "peaks_valid": peaks_clean, "polarities": polarities,
        "rr_ms": rr_clean, "rr_ms_raw": rr_stage1,
        "times": peaks_clean / fs, "times_raw": peaks_s1 / fs,
        "removed_mask": ~final_mask, "fs": fs,
        "threshold_mv": threshold * 1000, "peak_ref_mv": peak_ref * 1000,
        "n_peaks_total": len(peaks), "n_removed": n_removed, "was_flipped": was_flipped,
        # Abdeckung: Abschnitte, in denen ÜBERHAUPT kein Schlag gefunden wurde. Das ist der
        # gefährlichste Fehlerfall der ganzen HRV-Kette, weil das Ergebnis plausibel aussieht
        # (siehe analysis/ecg.py::coverage_gaps).
        "coverage_gaps": coverage_gaps(peaks, fs, len(sig) / fs),
    }
