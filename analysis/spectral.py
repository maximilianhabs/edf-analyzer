"""Spektrale Grundrechnungen — die Schicht unter der Oberfläche.

Diese Funktionen lagen bis 2026-08-12 in `views/eeg_spectrum.py`, also in der UI-Schicht.
Das war nicht bloss unordentlich: `analysis/report_export.py` und `analysis/glory_report.py`
importierten sie von dort — die Analyseschicht hing damit an der Oberfläche, und ein Lauf
ohne Streamlit (CLI, Batch, fremdes Notebook) war unmöglich.

Beim Herausziehen hat sich gezeigt, wie oberflächlich die Verflechtung war: **keine einzige
dieser Funktionen benutzt Streamlit**. Es war reine Signalverarbeitung in der falschen Datei.
Entsprechend ist hier nichts umgeschrieben, nur verschoben — die Zeilen sind identisch, und
die Sektionswerte des Reports wurden vor und nach dem Verschieben verglichen.

`views/eeg_spectrum.py` importiert die Namen weiterhin, damit dortiger Code unverändert
bleibt; wer neu schreibt, nimmt sie von hier.

Regel für dieses Verzeichnis: `analysis/` darf nichts aus `views/` importieren und nichts
über Streamlit wissen. `tools/check_layering.py` prüft das.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import butter, filtfilt
from scipy.signal.windows import dpss

#: Obergrenze des Ausgabebandes. Delta beginnt bei 1 Hz — bewusst, siehe
#: docs/PREPROCESSING.md (Schwitz-/Driftartefakte unterhalb 1 Hz).
FREQ_MAX = 30.0


def _highpass(sig: np.ndarray, fs: float, cutoff: float = 1.0) -> np.ndarray:
    """1 Hz Hochpassfilter — entfernt DC-Drift und Bewegungsartefakte."""
    nyq = fs / 2
    b, a = butter(4, cutoff / nyq, btype="high")
    return filtfilt(b, a, sig)


def bandflaeche(freqs, psd, lo, hi):
    """Leistung im Band [lo, hi) — Summe über die Bins, jeder mit seiner Bin-Breite.

    **Nicht** `np.trapezoid` über die maskierte Teilmenge. Die Trapezregel gewichtet den
    ersten und letzten Stützpunkt nur **halb**; schneidet man ein Band aus dem Spektrum
    heraus, sind das die beiden Randbins des Bandes, und deren halbe Leistung fehlt. Die
    Bänder teilen sich ihre Grenzen, also fehlt sie in der Summe zweimal.

    Gemessen am 29.12.2026 (Review R8, Punkt 1.13 in `docs/REVIEW_TRACKER.md`): Ein reiner
    20-µV-Sinus genau auf einer Bandgrenze (4, 8 oder 13 Hz) ergab 116,7 statt 200 µV²,
    also **41,7 % zu wenig**. Über alle Bins zusammen stimmte die Gesamtleistung dagegen —
    der Fehler entsteht erst beim Aufteilen, und genau deshalb fällt er in keiner
    Gesamtprobe auf. An realistischem 1/f-plus-Alpha-Signal verschieben sich die relativen
    Bandanteile um rund zwei Prozentpunkte, Delta am stärksten (steile 1/f-Flanke an beiden
    Rändern).

    `np.gradient` liefert die Bin-Breite auch bei ungleichmäßigem Frequenzraster (Mittel der
    Nachbarabstände); bei gleichmäßigem Raster ist das exakt `df`, die Formel also dieselbe
    wie `np.sum(psd[m]) * df`.
    """
    maske = (freqs >= lo) & (freqs < hi)
    if maske.sum() < 1 or len(freqs) < 2:
        return 0.0
    breiten = np.gradient(np.asarray(freqs, dtype=float))
    return float(np.sum(np.asarray(psd, dtype=float)[maske] * breiten[maske]))


def _band_power(freqs, psd, lo, hi):
    """Alter Name von :func:`bandflaeche` — bleibt, weil vielfach importiert."""
    return bandflaeche(freqs, psd, lo, hi)


def _peak_freq(freqs, psd, lo, hi):
    """Gipfelfrequenz im Band [lo, hi) — oder NaN, wenn es dort keinen Gipfel GIBT.

    Vorher war das ein `argmax` innerhalb der Bandmaske. Ein argmax liefert immer einen Wert,
    und zwar immer einen aus dem Band: die Funktion konnte ihre eigene Vorauswahl nur
    bestätigen. Gemessen am 29.12.2026 (Review R8, Punkt 1.9 in `docs/REVIEW_TRACKER.md`):
    6-Hz-Theta ohne jedes Alpha ergab „8,00 Hz", eine Nulllinie ebenso, weißes Rauschen
    „12,00 Hz" — der gefährlichste Fall, weil eine plausible Zahl niemandem auffällt.

    Geprüft wird hier nur, was für JEDES Band gilt: es muss überhaupt Leistung geben, und die
    Stelle muss ein **lokales Maximum im gesamten Spektrum** sein. Im gesamten, nicht nur
    innerhalb der Maske — sonst scheitert ein echtes verlangsamtes Alpha bei genau 8,0 Hz am
    Bandrand, während der monoton fallende Ausläufer eines Theta-Gipfels als „Alpha"
    durchginge. Genau daran scheitern Theta, Delta und die Nulllinie.

    Ob ein gefundener Gipfel auch *beurteilbar* ist, hängt vom Band ab und steht deshalb
    nicht hier, sondern in `alpha_peak()`. Diese Funktion wird auch für Delta, Theta und Beta
    benutzt (dominantes Band), wo alphaspezifische Gründe nichts zu suchen haben.
    """
    mask = (freqs >= lo) & (freqs < hi)
    if mask.sum() < 3:
        return float("nan")
    idx = np.where(mask)[0]
    i = int(idx[int(np.argmax(psd[mask]))])
    spitze = float(psd[i])
    if not np.isfinite(spitze) or spitze <= 0:
        return float("nan")                      # Nulllinie, leeres oder kaputtes Spektrum
    if i == 0 or i == len(psd) - 1:
        return float("nan")                      # Randbin: keine Nachbarn zum Vergleichen
    if not (psd[i - 1] <= spitze and psd[i + 1] <= spitze):
        return float("nan")                      # kein lokales Maximum, nur ein Ausläufer
    return float(freqs[i])


#: Anteil der Leistung über 25 Hz, ab dem eine Spur als hochfrequent gestört gilt.
EMG_GRENZE_PCT = 5.0
#: Verhältnis Alpha- zu Theta-Leistung, unter dem die Aufnahme als verlangsamt gilt.
ALPHA_THETA_GRENZE = 0.5
#: Streuung der Gipfelfrequenz über die Epochen (Hz), bis zu der die Lage als gut gilt.
ALPHA_SD_GUT, ALPHA_SD_MAESSIG = 0.6, 1.5


def alpha_peak(freqs, psd, sig=None, fs=None, lo=8.0, hi=13.0) -> dict:
    """Alpha-Gipfel mit Gütemaß statt eines harten Ja/Nein.

    Hintergrund (Gegenlesen durch den Nutzer, 29.12.2026, acht echte Aufnahmen): eine Schwelle
    auf der **Gipfelhöhe** kann das nicht leisten. Der Nutzer vergibt einen Alpha-Peak bei
    einer Prominenz von 1,60 und verwirft bei 1,27 — die Bereiche überlappen, eine Zahl
    dazwischen gibt es nicht. Auch die Streuung über die Epochen trennt nicht allein
    (1,10 bei „ja" gegen 1,14 bei „nein").

    Was trennt, sind die Gründe, die der Nutzer selbst nennt: „viel EMG-Artefakt, keine
    schönen Frequenzen" und „sehr verlangsamtes EEG". Beide sind messbar und beide betreffen
    nicht den Gipfel, sondern die Aufnahme:

    * **hochfrequente Störung** — Anteil 25–45 Hz an 1–45 Hz über `EMG_GRENZE_PCT`. Gemessen:
      die als EMG-gestört beurteilte Aufnahme liegt bei 12,9 %, alle übrigen bei 0,7 bis
      2,7 %. Dasselbe Kriterium fängt weißes Rauschen (17 %) — über eine physikalische
      Eigenschaft statt über eine gesetzte Gipfelhöhe.
    * **Verlangsamung** — Alpha/Theta unter `ALPHA_THETA_GRENZE`. Die als verlangsamt
      beurteilte Aufnahme liegt bei 0,34, alle als „Alpha vorhanden" beurteilten bei ≥ 0,73.

    Bleibt ein Gipfel übrig, wird er **gemeldet und bewertet**, nicht verworfen. Das Gütemaß
    ist die Streuung der epochenweisen Gipfelfrequenz, sofern `sig`/`fs` vorliegen — die vom
    Nutzer gewünschte „Standardabweichung". `sig` sollte die **Einzelkanäle als Liste** sein
    (O1 und O2), nicht deren Spannungsmittel: sonst erbt das Gütemaß die Phasenauslöschung
    aus Review-Punkt 1.10. Sie bildet sein Urteil ab: die beiden Aufnahmen,
    die er „lehrbuchartig" bzw. „verlässlich" nannte, liegen bei 0,39 und 0,42 Hz; die, die er
    „schwer darstellbar" nannte, bei 1,10 bis 1,28 Hz.

    Rückgabe: {"hz", "guete": "gut"|"maessig"|"unsicher"|"nicht_beurteilbar"|"kein",
               "grund", "sd_hz", "n_epochen", "emg_pct", "alpha_theta", "alpha_pct"}
    """
    aus = {"hz": float("nan"), "guete": "kein", "grund": "", "sd_hz": float("nan"),
           "n_epochen": 0, "emg_pct": float("nan"), "alpha_theta": float("nan"),
           "alpha_pct": float("nan")}
    hz = _peak_freq(freqs, psd, lo, hi)
    if hz != hz:
        aus["grund"] = "kein lokales Maximum im Alphaband"
        return aus
    aus["hz"] = hz

    gesamt = _band_power(freqs, psd, 1, 30)
    if gesamt <= 0:
        aus["grund"] = "keine Leistung"
        return aus
    aus["emg_pct"] = 100.0 * _band_power(freqs, psd, 25, 45) / max(
        _band_power(freqs, psd, 1, 45), 1e-20)
    theta = 100.0 * _band_power(freqs, psd, 4, 8) / gesamt
    aus["alpha_pct"] = 100.0 * _band_power(freqs, psd, lo, hi) / gesamt
    aus["alpha_theta"] = aus["alpha_pct"] / max(theta, 0.01)

    if aus["emg_pct"] > EMG_GRENZE_PCT:
        aus["guete"] = "nicht_beurteilbar"
        aus["grund"] = (f"hochfrequente Störung: {aus['emg_pct']:.0f} % der Leistung über "
                        f"25 Hz (Grenze {EMG_GRENZE_PCT:.0f} %)")
        return aus
    if aus["alpha_theta"] < ALPHA_THETA_GRENZE:
        aus["guete"] = "kein"
        aus["grund"] = (f"verlangsamte Grundaktivität: Alpha/Theta {aus['alpha_theta']:.2f} "
                        f"(Grenze {ALPHA_THETA_GRENZE:.1f})")
        return aus

    if sig is not None and fs:
        lagen = _epochen_gipfel(sig, fs, lo, hi)
        aus["n_epochen"] = len(lagen)
        if len(lagen) >= 5:
            aus["sd_hz"] = float(np.std(lagen))
            aus["hz"] = float(np.median(lagen))
    sd = aus["sd_hz"]
    if sd != sd:
        aus["guete"] = "maessig"
        aus["grund"] = "Lage über die Epochen nicht geprüft"
    elif sd <= ALPHA_SD_GUT:
        aus["guete"] = "gut"
        aus["grund"] = f"Lage stabil (SD {sd:.2f} Hz über {aus['n_epochen']} Epochen)"
    elif sd <= ALPHA_SD_MAESSIG:
        aus["guete"] = "maessig"
        aus["grund"] = f"Lage schwankt (SD {sd:.2f} Hz über {aus['n_epochen']} Epochen)"
    else:
        aus["guete"] = "unsicher"
        aus["grund"] = f"Lage instabil (SD {sd:.2f} Hz über {aus['n_epochen']} Epochen)"
    return aus


def psd_mittel(signale, fs, **kw):
    """PSD mehrerer Kanäle mitteln — **nicht** deren Zeitsignale.

    Der Unterschied ist kein Feinschliff, sondern entscheidet über die Zahl. Mittelt man
    erst die Spannungen, löschen sich gegenphasige Anteile aus: zwei 10-Hz-Signale mit je
    20 µV ergeben bei 180° Phasenversatz eine Alpha-Bandleistung von **0 statt 200 µV²**
    (gemessen 29.12.2026, Review R8 Punkt 1.10). Mittelt man die Leistungsspektren, bleibt
    sie bei 200 µV², unabhängig vom Phasenversatz — und genau das ist gemeint, wenn von der
    „posterioren Alpha-Leistung aus O1 und O2" die Rede ist.

    `signale` darf ein einzelnes Signal oder eine Liste von Kanalsignalen sein; `None`
    -Einträge entfallen. Rückgabe wie `_compute_psd`: `(freqs, psd)` oder `(None, None)`.
    """
    if signale is None:
        return None, None
    if not isinstance(signale, (list, tuple)):
        signale = [signale]
    psds, freqs = [], None
    for s in signale:
        if s is None:
            continue
        f, p = _compute_psd(s, fs, **kw)
        if f is None:
            continue
        freqs = f
        psds.append(p)
    if not psds:
        return None, None
    return freqs, np.mean(psds, axis=0)


def _epochen_gipfel(sig, fs, lo=8.0, hi=13.0, laenge=4.0, schritt=2.0, amp_grenze=150.0):
    """Gipfelfrequenz je 4-s-Epoche — Grundlage des Gütemaßes.

    Epochen über `amp_grenze` µV bleiben draußen, und es zählen nur Epochen mit einem echten
    lokalen Maximum: eine Epoche ohne Gipfel soll die Streuung nicht auffüllen.

    `sig` darf eine Liste von Kanalsignalen sein (z. B. O1 und O2). Dann wird je Epoche über
    die **Spektren** der Kanäle gemittelt, nicht über deren Spannungen — siehe `psd_mittel`.
    Eine Epoche fällt heraus, sobald sie in einem der Kanäle zu amplitudenstark ist.
    """
    kanaele = list(sig) if isinstance(sig, (list, tuple)) else [sig]
    kanaele = [k for k in kanaele if k is not None]
    if not kanaele:
        return np.asarray([], dtype=float)
    n = int(laenge * fs)
    laenge_min = min(len(k) for k in kanaele)
    lagen = []
    for start in range(0, max(1, laenge_min - n), max(1, int(schritt * fs))):
        fenster_je_kanal = [k[start:start + n] for k in kanaele]
        if any(len(w) < n for w in fenster_je_kanal):
            break
        if any(float(np.percentile(np.abs(w), 99)) > amp_grenze for w in fenster_je_kanal):
            continue
        f_e, p_e = psd_mittel(fenster_je_kanal, fs, amp_thresh_uv=9999.0)
        if p_e is None:
            continue
        hz = _peak_freq(f_e, p_e, lo, hi)
        if hz == hz:
            lagen.append(hz)
    return np.asarray(lagen, dtype=float)


def _spectral_edge(freqs, psd, pct):
    """Spektrale Edge-Frequenz: Frequenz, unter der pct der Gesamtleistung liegt.

    pct=0.95 → SEF95 (Vigilanz-/Sedierungs-/Enzephalopathie-Marker), pct=0.50 →
    Medianfrequenz. Sinkt bei Verlangsamung. Berechnet über das Analyseband (1–30 Hz)
    per kumulierter Leistung mit linearer Interpolation zwischen den Bins.
    """
    if len(freqs) < 2:
        return float("nan")
    cum = np.cumsum(psd)
    tot = cum[-1]
    if tot <= 0:
        return float("nan")
    cum = cum / tot
    idx = int(np.searchsorted(cum, pct))
    if idx == 0:
        return float(freqs[0])
    if idx >= len(freqs):
        return float(freqs[-1])
    # lineare Interpolation zwischen idx-1 und idx für Sub-Bin-Genauigkeit
    c0, c1 = cum[idx - 1], cum[idx]
    f0, f1 = freqs[idx - 1], freqs[idx]
    if c1 == c0:
        return float(f1)
    return float(f0 + (pct - c0) / (c1 - c0) * (f1 - f0))


def _peak_freq_cog(freqs, psd, lo, hi):
    """Alpha-Peak per Schwerpunkt (Center of Gravity / Individual Alpha Frequency).

    Robuster als roher argmax: bei bimodalem Alpha (z.B. Gipfel bei 9 und 11 Hz)
    springt argmax instabil, der Schwerpunkt liefert einen stabilen Mittelwert.

    Vor der Schwerpunktbildung wird eine **lineare Baseline** zwischen den
    Bandrändern abgezogen (Näherung des 1/f-Untergrunds + Theta-Ausläufer),
    damit die absteigende Flanke des Theta-Bandes den Schwerpunkt nicht
    künstlich nach unten zieht (Klimesch, Individual Alpha Frequency).

    CoG = Σ(fᵢ·Pᵢ) / Σ(Pᵢ)  über das (baseline-korrigierte) Alpha-Band.
    """
    mask = (freqs >= lo) & (freqs < hi)
    if mask.sum() < 3:
        return float("nan")
    f = freqs[mask]
    p = psd[mask].astype(float).copy()
    # 1/f-/Theta-Untergrund als Gerade zwischen den Bandrändern approximieren
    baseline = np.linspace(p[0], p[-1], len(p))
    p = p - baseline
    p[p < 0] = 0.0
    if p.sum() <= 0:
        return float("nan")
    return float(np.sum(f * p) / np.sum(p))


def _epoch_starts(n: int, nperseg: int):
    """Startindizes überlappender Epochen (50 % Überlapp)."""
    step = nperseg // 2
    return list(range(0, n - nperseg + 1, step))


def epoch_seconds(fs: float, n_samples: int) -> float:
    """Tatsächliche Epochenlänge von `_compute_psd` in Sekunden (Ziel 4 s, max. 1024 Punkte)."""
    return min(int(fs * 4), n_samples // 2, 1024) / fs


def _compute_psd(sig, fs, nperseg=None, multitaper=False, amp_thresh_uv=9999.0):
    """Leistungsspektraldichte (Welch oder Multitaper), epochenweise gemittelt.

    Artefaktbehandlung: Epochen, deren Peak-to-Peak-Amplitude > amp_thresh_uv liegt,
    werden **komplett aus dem Mittel weggelassen** (statt per linearer Brücke
    interpoliert — das erzeugte Steigungssprünge und spektrales Splatter). Bleibt keine
    saubere Epoche übrig, gibt es kein Spektrum (`None, None`), der Aufrufer zeigt „—".
    Bis 2026-10-02 wurden dann stillschweigend alle Epochen verwendet: Aus einem komplett
    verworfenen Abschnitt entstanden unauffällig aussehende Kennwerte (Review R7).

    Epochenlänge: Ziel 4 s, aber höchstens 1024 Punkte (bei 500 Hz also 2,05 s); siehe
    `epoch_seconds`.
    """
    nperseg = nperseg or min(int(fs * 4), len(sig) // 2, 1024)
    if nperseg < 64:
        return None, None

    starts = _epoch_starts(len(sig), nperseg)
    if not starts:
        return None, None

    # Saubere Epochen selektieren (ptp <= Schwelle). Keine saubere Epoche → kein Spektrum.
    clean_starts = [i for i in starts if np.ptp(sig[i:i + nperseg]) <= amp_thresh_uv]
    if not clean_starts:
        return None, None

    freqs = np.fft.rfftfreq(nperseg, d=1.0 / fs)
    # Einseitiges Spektrum: positive Frequenzen ×2, außer DC und (bei gerader Länge) Nyquist.
    # Gilt für Welch UND Multitaper. Bis 2026-10-02 fehlte der Faktor beim Multitaper, die
    # absolute Leistung war dort halbiert (Review R7; relative Anteile waren nicht betroffen).
    scale_2s = np.full(len(freqs), 2.0)
    scale_2s[0] = 1.0
    if nperseg % 2 == 0:
        scale_2s[-1] = 1.0

    if multitaper:
        # Thomson (1982) DPSS — NW=3, K=5 gut für Alpha-Detektion (bandwidth ≈ 1.5 Hz)
        NW, K = 3, 5
        tapers, eigs = dpss(nperseg, NW, K, return_ratios=True)
        psds = []
        for i in clean_starts:
            epoch = sig[i:i + nperseg]
            epoch = epoch - epoch.mean()
            ep_psd = np.zeros(len(freqs))
            w_sum = 0.0
            for taper, eig in zip(tapers, eigs):
                if eig < 0.9:
                    continue
                tapered = epoch * taper
                fft_coeffs = np.fft.rfft(tapered)
                ep_psd += eig * scale_2s * (np.abs(fft_coeffs) ** 2) / (fs * np.sum(taper ** 2))
                w_sum += eig
            if w_sum > 0:
                psds.append(ep_psd / w_sum)
    else:
        # Welch, epochenweise (Hann-Fenster, Density-Skalierung wie scipy.welch)
        win = np.hanning(nperseg)
        U = np.sum(win ** 2)                       # Fensterleistung
        psds = []
        for i in clean_starts:
            epoch = sig[i:i + nperseg]
            epoch = epoch - epoch.mean()           # detrend='constant'
            X = np.fft.rfft(epoch * win)
            psds.append(scale_2s * (np.abs(X) ** 2) / (fs * U))

    if not psds:
        return None, None
    psd = np.mean(psds, axis=0)

    mask = (freqs >= 1.0) & (freqs <= FREQ_MAX)
    return freqs[mask], psd[mask]
