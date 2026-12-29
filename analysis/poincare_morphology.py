"""
Poincaré-Morphologie — Stufe ②c: die FORM der Punktwolke als eigene Evidenzquelle.

Warum eine eigene Stufe? CosEn (`analysis/rhythm_screening.py`) misst, WIE unregelmäßig eine
RR-Serie ist, nicht WIE sie unregelmäßig ist. Zwei völlig verschiedene Rhythmen können
denselben CosEn-Wert erzeugen: häufige Extrasystolen auf sonst regelmäßigem Grundrhythmus und
echtes Vorhofflimmern. Im Poincaré-Plot (RR_n gegen RR_n+1) sehen sie dagegen verschieden aus,
und zwar aus einem mechanistischen Grund:

**Extrasystole mit Pause** erzeugt pro Ereignis GENAU DREI Punkte außerhalb der Hauptwolke,
immer an denselben drei Stellen:
    1. (normal, kurz)  — der vorzeitige Schlag setzt ein  → unterhalb der Diagonale, ~6 Uhr
    2. (kurz,   lang)  — Extrasystole, dann Pause          → oben links,          ~10 Uhr
    3. (lang,   normal)— nach der Pause zurück zum Takt    → rechts,              ~3 Uhr
Der Grundrhythmus bleibt dazwischen regelmäßig, also bleibt eine dichte Zentralwolke stehen.
Ergebnis: Zentralwolke plus drei diskrete, zentrifugale Arme — der Eindruck eines Propellers.

**Vorhofflimmern** hat keinen Grundrhythmus, von dem abgewichen wird. Es gibt keine Zentral-
wolke und keine ausgezeichneten Richtungen, sondern eine breite, ungerichtete Wolke, die auch
die Felder (kurz, kurz) und (lang, lang) füllt — Felder, die isolierte Extrasystolen praktisch
leer lassen, weil auf eine Pause kein zweiter vorzeitiger Schlag folgt.

Umgesetzt ist das als Feldzählung in einem 3×3-Raster relativ zum Median-RR, wie sie auch die
Lorenz-Plot-Detektoren implantierbarer Monitore verwenden (Sarkar, Ritscher, Mehra: „A Detector
for a Chronic Implantable Atrial Tachyarrhythmia Monitor", IEEE TBME 2008;55(3):1219-1224 —
Methodik dem Titel/Abstract entnommen, Volltext nicht eingesehen; die hier verwendeten Grenzen
und Schwellen sind EIGENE, an den Fixtures kalibrierte Werte, keine aus der Arbeit zitierten).

Zur Formenlehre allgemein: die Einteilung in „comet", „torpedo", „fan" und „complex" geht auf
Woo MA et al., Am Heart J 1992;123(3):704-710 zurück (bibliographisch belegt, Volltext nicht
eingesehen). Gesunde zeigen dort den schmalen „comet"; breite und komplexe Formen gehen mit
Herzinsuffizienz und schlechterer Prognose einher. Diese Klassifikation ist hier NICHT
implementiert — sie trennt nicht die Frage, die hier zu trennen ist.

WICHTIG — Screening-Marker, keine Diagnose. Die Form ist ein Indiz; die Literatur trennt
SVES und VES ausdrücklich NICHT über die Form allein, sondern über die Einzelschlag-Merkmale
(QRS-Breite, Art der Pause) — das macht Stufe ③ (`analysis/ectopy_detection.py`).
"""
from __future__ import annotations

import logging

import numpy as np

# Grenzen des 3×3-Rasters als Vielfache des Median-RR. Ein Intervall gilt als „kurz" unter
# SHORT, als „lang" über LONG, sonst als „normal". ±15 % ist weiter als die normale
# Atemschwankung eines Erwachsenen (typisch unter 10 %) und enger als eine Extrasystole
# (typisch 25-45 % zu kurz) — an den Fixtures geprüft, siehe Modul-Tests.
SHORT = 0.85
LONG = 1.15

# Ab diesem Anteil der Außenpunkte in den drei Ektopie-Feldern gilt das Muster als gerichtet.
ARM_FRACTION_MIN = 0.70
# Die drei Arme müssen ähnlich stark besetzt sein (kleinster/größter Arm). Jede einzelne
# Extrasystole setzt zwangsläufig GENAU EINEN Punkt in JEDES der drei Felder — bei reiner
# Ektopie müssen die drei Zahlen deshalb nahezu gleich sein. Das ist das trennscharfe Merkmal:
# eine ungerichtete Wolke besetzt dieselben Felder zufällig und damit ungleich.
ARM_BALANCE_MIN = 0.50
# So groß muss die Zentralwolke mindestens sein, damit „Grundrhythmus plus Ausreißer" gilt.
CENTRAL_FRACTION_MIN = 0.30
# Oberhalb dieser Zentralwolke ist ein Grundrhythmus erkennbar, also keine diffuse Wolke.
CENTRAL_FRACTION_DIFFUSE_MAX = 0.60
# Ab diesem Anteil der Außenpunkte in kurz→kurz / lang→lang wird es ungerichtet.
DIFFUSE_FRACTION_MIN = 0.10
# Die Arme müssen auch gegenüber ALLEN Punkten ins Gewicht fallen, sonst ist es eine schmale
# Wolke mit ein paar Ausreißern (die zufällig in den Ektopie-Feldern liegen können).
ARM_SHARE_OF_ALL_MIN = 0.03
# Mindestzahl Außenpunkte, unter der über die Form nichts gesagt wird.
MIN_OUTER_POINTS = 12
# Mindestzahl RR-Intervalle insgesamt.
MIN_INTERVALS = 30

# Die drei Felder, die eine Extrasystole mit Pause besetzt (x-Klasse, y-Klasse).
ECTOPY_CELLS = (("normal", "kurz"), ("kurz", "lang"), ("lang", "normal"))
# Felder, die isolierte Extrasystolen praktisch leer lassen, Vorhofflimmern aber füllt.
DIFFUSE_CELLS = (("kurz", "kurz"), ("lang", "lang"))


def classify_intervals(rr_ms: np.ndarray, median_rr: float) -> np.ndarray:
    """Jedes Intervall als "kurz"/"normal"/"lang" relativ zum Median."""
    out = np.full(len(rr_ms), "normal", dtype=object)
    out[rr_ms < SHORT * median_rr] = "kurz"
    out[rr_ms > LONG * median_rr] = "lang"
    return out


def cell_counts(rr_ms: np.ndarray) -> dict:
    """Besetzung des 3×3-Rasters. Rückgabe: {(x_klasse, y_klasse): anzahl} plus "median_rr"."""
    rr_ms = np.asarray(rr_ms, dtype=float)
    median_rr = float(np.median(rr_ms))
    cls = classify_intervals(rr_ms, median_rr)
    counts: dict = {}
    for a, b in zip(cls[:-1], cls[1:]):
        counts[(a, b)] = counts.get((a, b), 0) + 1
    return {"cells": counts, "median_rr": median_rr, "n_pairs": max(len(rr_ms) - 1, 0)}


def describe(rr_ms: np.ndarray) -> dict:
    """Beschreibt die Form der Punktwolke.

    Rückgabe:
        pattern        — "zentral_mit_armen" | "diffus" | "schmal" | "unbestimmt"
        arm_fraction   — Anteil der Außenpunkte in den drei Ektopie-Feldern
        diffuse_fraction — Anteil der Außenpunkte in (kurz,kurz) und (lang,lang)
        central_fraction — Anteil aller Punkte in der Zentralwolke (normal, normal)
        arms           — je Ektopie-Feld die Zahl der Punkte und die Uhrzeit-Richtung
        n_outer, n_pairs, median_rr
        note           — Klartext für die Oberfläche
    """
    rr_ms = np.asarray(rr_ms, dtype=float)
    base = {"pattern": "unbestimmt", "arm_fraction": float("nan"),
            "diffuse_fraction": float("nan"), "central_fraction": float("nan"),
            "arm_balance": float("nan"),
            "arms": [], "n_outer": 0, "n_pairs": max(len(rr_ms) - 1, 0),
            "median_rr": float("nan"), "note": ""}
    if len(rr_ms) < MIN_INTERVALS or np.any(rr_ms <= 0):
        base["note"] = (f"Zu wenige Intervalle ({len(rr_ms)}) für eine Formbeurteilung "
                        f"(mindestens {MIN_INTERVALS}).")
        return base

    cc = cell_counts(rr_ms)
    cells, n_pairs, median_rr = cc["cells"], cc["n_pairs"], cc["median_rr"]
    n_central = cells.get(("normal", "normal"), 0)
    n_outer = n_pairs - n_central
    n_arm = sum(cells.get(c, 0) for c in ECTOPY_CELLS)
    n_diffuse = sum(cells.get(c, 0) for c in DIFFUSE_CELLS)

    base.update({"n_outer": n_outer, "n_pairs": n_pairs, "median_rr": median_rr,
                 "central_fraction": n_central / n_pairs if n_pairs else float("nan")})

    if n_outer < MIN_OUTER_POINTS:
        base["pattern"] = "schmal"
        base["note"] = (f"Schmale Punktwolke — {n_outer} von {n_pairs} Punkten liegen außerhalb "
                        f"des Zentrums (±{(1 - SHORT) * 100:.0f} % um {median_rr:.0f} ms). Kein "
                        "Hinweis auf gehäufte Extrasystolen oder Vorhofflimmern in der Form.")
        return base

    arm_frac = n_arm / n_outer
    arm_ns = [cells.get(c, 0) for c in ECTOPY_CELLS]
    arm_balance = (min(arm_ns) / max(arm_ns)) if max(arm_ns) else 0.0
    diffuse_frac = n_diffuse / n_outer
    base.update({"arm_fraction": arm_frac, "diffuse_fraction": diffuse_frac,
                 "arm_balance": arm_balance,
                 "arms": [{"cell": f"{x}→{y}", "n": cells.get((x, y), 0),
                           "richtung": richtung}
                          for (x, y), richtung in zip(ECTOPY_CELLS,
                                                      ("~6 Uhr", "~10 Uhr", "~3 Uhr"))]})

    if n_arm / n_pairs < ARM_SHARE_OF_ALL_MIN:
        base["pattern"] = "schmal"
        base["note"] = (
            f"Schmale Punktwolke mit einzelnen Ausreißern — {n_arm} von {n_pairs} Punkten "
            f"({n_arm / n_pairs * 100:.1f} %) liegen in den Ektopie-Feldern, zu wenig für ein "
            "Muster. Kein Hinweis auf gehäufte Extrasystolen oder Vorhofflimmern in der Form.")
        return base

    if (arm_frac >= ARM_FRACTION_MIN and arm_balance >= ARM_BALANCE_MIN
            and base["central_fraction"] >= CENTRAL_FRACTION_MIN):
        base["pattern"] = "zentral_mit_armen"
        base["note"] = (
            f"Zentrale Punktwolke ({base['central_fraction'] * 100:.0f} % der Punkte) mit "
            f"gerichteten Armen: {arm_frac * 100:.0f} % der {n_outer} Außenpunkte liegen in "
            "genau den drei Feldern, die eine Extrasystole mit nachfolgender Pause besetzt "
            f"(normal→kurz ~6 Uhr mit {arm_ns[0]}, kurz→lang ~10 Uhr mit {arm_ns[1]}, "
            f"lang→normal ~3 Uhr mit {arm_ns[2]} Punkten). Die drei Arme sind nahezu gleich "
            "stark besetzt, wie es sein muss, wenn jede einzelne Extrasystole genau einen Punkt "
            "in jedes der drei Felder setzt. Dieses propeller- oder sternförmige Muster spricht "
            "für einen regelmäßigen Grundrhythmus mit gehäuften Extrasystolen und GEGEN "
            "Vorhofflimmern — dort fehlt die Zentralwolke und die Punkte verteilen sich "
            "ungerichtet und ungleich über alle Felder.")
    elif (diffuse_frac >= DIFFUSE_FRACTION_MIN
          and base["central_fraction"] < CENTRAL_FRACTION_DIFFUSE_MAX):
        base["pattern"] = "diffus"
        base["note"] = (
            f"Diffuse, ungerichtete Punktwolke — nur {base['central_fraction'] * 100:.0f} % der "
            f"Punkte liegen zentral, {base['diffuse_fraction'] * 100:.0f} % der Außenpunkte in "
            "den Feldern kurz→kurz und lang→lang, die isolierte Extrasystolen leer lassen. "
            "Diese Form ist mit Vorhofflimmern vereinbar; ein regelmäßiger Grundrhythmus, von "
            "dem einzelne Schläge abweichen, ist nicht erkennbar.")
    else:
        base["pattern"] = "unbestimmt"
        base["note"] = (
            f"Form nicht eindeutig: Zentralwolke {base['central_fraction'] * 100:.0f} %, "
            f"{arm_frac * 100:.0f} % der Außenpunkte in den Ektopie-Feldern, deren Besetzung "
            f"aber ungleich ist ({arm_ns[0]}/{arm_ns[1]}/{arm_ns[2]}). Weder das gerichtete "
            "Extrasystolen-Muster noch eine durchgehend diffuse Wolke — möglich sind z. B. "
            "einzelne Extrasystolen neben Detektionsfehlern oder ein Wechsel des Rhythmus "
            "innerhalb der Aufnahme.")
    return base


# ── HRV-Verwertbarkeit ───────────────────────────────────────────────────────────────────
# Die Zeit- und Frequenzmaße der HRV sind über NN-Intervalle definiert: Abstände zwischen zwei
# normalen, sinusknoten-getriebenen Schlägen. Eine Extrasystole und ihre Pause sind keine
# NN-Intervalle. Sie müssen entfernt werden, und mit jedem entfernten Intervall wird die Reihe
# lückenhafter. Ab einem gewissen Anteil ist das Ergebnis kein Maß der autonomen Modulation
# mehr, sondern ein Maß dafür, wie die Lücken gefüllt wurden.
#
# Als Obergrenze ist in der Praxis ein Anteil von etwa 5 % korrigierter oder entfernter
# Intervalle verbreitet. Diese 5 % ließen sich bei der Recherche NICHT in einer Primärquelle
# belegen (Task Force ESC/NASPE 1996, Eur Heart J 17:354-381, und Sassi et al., Europace 2015,
# doi:10.1093/europace/euv015 wurden nur bibliographisch bestätigt, die Volltexte nicht
# eingesehen). Der Wert wird hier deshalb als EIGENE, bewusst konservative Konvention gesetzt
# und als solche benannt — nicht als Zitat. Dass HRV bei Vorhofflimmern methodisch nicht valide
# ist, sagt die Oberfläche an anderer Stelle bereits seit längerem.
EXCLUDED_WARN_PCT = 5.0    # darüber: eingeschränkt
EXCLUDED_INVALID_PCT = 15.0  # darüber: nicht verwertbar


def hrv_validity(excluded_pct: float, rhythm_verdict: str | None = None,
                 ectopy_pct: float | None = None) -> dict:
    """Beurteilt, ob HRV-Maße dieser Aufnahme überhaupt interpretierbar sind.

    Rückgabe: {"level": "ok"|"eingeschraenkt"|"nicht_verwertbar", "reasons": [str], "note": str}
    """
    reasons: list[str] = []
    level = "ok"

    if rhythm_verdict == "afib_verdaechtig":
        level = "nicht_verwertbar"
        reasons.append("Verdacht auf Vorhofflimmern — ohne Sinusrhythmus gibt es keine "
                       "NN-Intervalle, über die HRV definiert wäre.")

    if excluded_pct == excluded_pct:  # nicht NaN
        if excluded_pct > EXCLUDED_INVALID_PCT:
            level = "nicht_verwertbar"
            reasons.append(f"{excluded_pct:.0f} % der RR-Intervalle sind ausgeschlossen "
                           f"(Grenze {EXCLUDED_INVALID_PCT:.0f} %). Die verbleibende Reihe ist "
                           "so lückenhaft, dass Zeit- und Frequenzmaße vor allem die Lücken "
                           "abbilden.")
        elif excluded_pct > EXCLUDED_WARN_PCT and level == "ok":
            level = "eingeschraenkt"
            reasons.append(f"{excluded_pct:.0f} % der RR-Intervalle sind ausgeschlossen "
                           f"(unkritisch bis {EXCLUDED_WARN_PCT:.0f} %).")

    if ectopy_pct is not None and ectopy_pct == ectopy_pct:
        if ectopy_pct > EXCLUDED_INVALID_PCT:
            level = "nicht_verwertbar"
            reasons.append(f"{ectopy_pct:.0f} % der Schläge zeigen ein Extrasystolen-Muster. "
                           "Ausgeschlossene Extrasystolen sind KEINE Artefakte, sondern echte "
                           "Schläge — sie fehlen der Reihe trotzdem.")
        elif ectopy_pct > EXCLUDED_WARN_PCT and level == "ok":
            level = "eingeschraenkt"
            reasons.append(f"{ectopy_pct:.0f} % der Schläge zeigen ein Extrasystolen-Muster.")

    note = {"ok": "HRV-Maße sind unter den üblichen Vorbehalten interpretierbar.",
            "eingeschraenkt": "HRV-Maße nur eingeschränkt interpretierbar — bitte zusammen mit "
                              "dem Rhythmusbefund lesen.",
            "nicht_verwertbar": "HRV-Maße dieser Aufnahme sind NICHT verwertbar. Die Zahlen "
                                "werden weiterhin berechnet und angezeigt, dürfen aber nicht "
                                "als Maß der autonomen Regulation gedeutet werden."}[level]
    return {"level": level, "reasons": reasons, "note": note}


def hrv_validity_fuer_aufnahme(n_roh: int, n_sauber: int, *, sig_uv=None, peaks=None,
                               fs: float | None = None, edf_path: str | None = None,
                               channel: str | None = None) -> dict:
    """Verwertbarkeit einer konkreten Aufnahme — EIN Rechenweg für App, PDF und Export.

    `hrv_validity()` kennt drei Gründe, aber nur einer davon (der Ausschlussanteil) liegt an
    den Aufrufstellen schon als Zahl vor. Die beiden anderen — Rhythmusverdikt und
    Ektopieanteil — mussten bisher jede Aufrufstelle selbst beschaffen, und keine tat es:
    der Aufruf lautete überall `hrv_validity(_excl_pct)`, womit die Vorhofflimmer- und die
    Ektopie-Überstimmung toter Code mit grünen Tests waren (Befund 29.12.2026, siehe
    [[project_edf_nebenbefunde]]). Diese Funktion beschafft beide, damit keine Aufrufstelle
    es vergessen kann.

    Entweder `sig_uv`/`peaks`/`fs` übergeben (wer sie ohnehin hat — glory_report), oder
    `edf_path`/`channel` (dann wird hier erkannt, mit demselben polaritätssicheren Helfer wie
    überall sonst). Ohne beides bleibt nur der Ausschlussanteil, und das Ergebnis sagt das.
    """
    excluded_pct = (100.0 * (1.0 - n_sauber / n_roh)) if n_roh else float("nan")

    if sig_uv is None and edf_path and channel:
        try:
            from core.loader import load_edf
            from analysis.ecg import detect_r_peaks_polarity_safe
            _raw = load_edf(edf_path, preload=True)
            _sig = _raw[:][0][_raw.ch_names.index(channel)].astype(float)
            _sig -= _sig.mean()
            fs = float(_raw.info["sfreq"])
            sig_uv, peaks, _ = detect_r_peaks_polarity_safe(_sig, fs)
            sig_uv = sig_uv * 1e6
        except Exception:
            logging.getLogger(__name__).warning(
                "Verwertbarkeitsprüfung: Signal nicht lesbar, nur Ausschlussanteil",
                exc_info=True)
            sig_uv = None

    verdict, ectopy_pct = None, None
    if sig_uv is not None and peaks is not None and fs and len(peaks) > 5:
        try:
            from analysis.rhythm_screening import classify_afib_risk
            verdict = classify_afib_risk(sig_uv, peaks, fs).get("verdict")
        except Exception:
            logging.getLogger(__name__).warning("Rhythmusverdikt nicht bestimmbar",
                                                exc_info=True)
        try:
            from analysis.ectopy_detection import ectopy_summary
            ectopy_pct = ectopy_summary(sig_uv, peaks, fs).get("fraction_pct")
        except Exception:
            logging.getLogger(__name__).warning("Ektopieanteil nicht bestimmbar",
                                                exc_info=True)

    res = hrv_validity(excluded_pct, rhythm_verdict=verdict, ectopy_pct=ectopy_pct)
    res["excluded_pct"] = excluded_pct
    res["rhythm_verdict"] = verdict
    res["ectopy_pct"] = ectopy_pct
    return res
