"""Rauschsperre der P-Wellen-Stufe (Stufe②b).

Hintergrund: Eine niedrige P-Kohärenz hatte zwei nicht unterscheidbare Ursachen — fehlende,
zeitlich an das QRS gekoppelte Vorhofaktivität (der gesuchte Befund) oder eine Spur, die in
ihren niederamplitudigen Anteilen überhaupt nichts Reproduzierbares zeigt. Im zweiten Fall
hätte `combine_with_pwave()` den Vorhofflimmern-Verdacht fälschlich verstärkt. Entschieden wird
das jetzt über die Kohärenz im ST-Kontrollfenster, das bei JEDEM Rhythmus fest an das QRS
gekoppelt ist, weil es zur Kammererregung gehört.

Messwerte, an denen die Schwelle hängt (16 reale POL-X1-Aufnahmen, nur NN-Schläge):
    Vergleichsgruppe (n=15): P-Fenster Median 0,97 | Kontrollfenster Median 0,96
    CA1772WV breach.edf:     P 0,24 | Kontrolle 0,97  -> echter, P-spezifischer Befund
    CA1773EA arr.edf:        P 0,37 | Kontrolle 0,49  -> Spur zu verrauscht, keine Aussage
"""
from __future__ import annotations

import math

import pytest

from analysis.p_wave_analysis import (COH_VISIBLE, CONTROL_COH_MIN, noise_limited)
from analysis.rhythm_screening import combine_with_pwave

NAN = float("nan")


# ── noise_limited ───────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("p_koh, kontrolle, erwartet", [
    # Der Anlassfall: beide Fenster brechen ein -> rauschbegrenzt, keine Aussage über den Vorhof.
    (0.37, 0.49, True),
    # Der Gegenfall: P-Fenster bricht ein, Kontrollfenster ist sauber -> echter Befund.
    (0.24, 0.97, False),
    # Vergleichsgruppe: beides sauber -> nichts zu sperren.
    (0.97, 0.96, False),
    # P-Welle sichtbar, Kontrollfenster trotzdem schwach: die Sperre greift NICHT, weil über
    # die P-Welle bereits eine positive Aussage vorliegt, die nichts zu entwerten hätte.
    (0.80, 0.30, False),
])
def test_rauschsperre_trennt_befund_von_signalqualitaet(p_koh, kontrolle, erwartet):
    """Die Sperre darf nur greifen, wenn die niedrige P-Kohärenz plausibel von der Spur kommt
    und nicht vom Vorhof — sonst würde sie echte Vorhofflimmern-Hinweise verschlucken."""
    assert noise_limited(p_koh, kontrolle) is erwartet


def test_sperre_greift_genau_an_den_dokumentierten_schwellen():
    """Verankert die Schwellen gegen stilles Verschieben: gesperrt wird unterhalb von
    COH_VISIBLE im P-Fenster UND unterhalb von CONTROL_COH_MIN im Kontrollfenster."""
    eps = 1e-9
    assert noise_limited(COH_VISIBLE - eps, CONTROL_COH_MIN - eps) is True
    # Genau auf der Schwelle gilt die P-Welle als sichtbar -> nichts zu sperren.
    assert noise_limited(COH_VISIBLE, CONTROL_COH_MIN - eps) is False
    # Kontrollfenster genau auf der Schwelle -> Spur gilt als belastbar, Befund echt.
    assert noise_limited(COH_VISIBLE - eps, CONTROL_COH_MIN) is False


@pytest.mark.parametrize("p_koh, kontrolle", [(NAN, 0.5), (0.3, NAN), (NAN, NAN)])
def test_fehlende_werte_sperren_nicht_und_stuerzen_nicht_ab(p_koh, kontrolle):
    """Ohne Messwert gibt es keinen Grund, etwas zu sperren — und einen Absturz schon gar
    nicht. Ein NaN im Kontrollfenster darf nicht dazu führen, dass ein echter Befund
    stillschweigend entwertet wird."""
    assert noise_limited(p_koh, kontrolle) is False


# ── Zusammenspiel mit der Vorhofflimmern-Confidence ─────────────────────────────────────────

def _rhythmus(confidence="verdacht"):
    return {"verdict": "afib_verdaechtig", "confidence": confidence}


def test_rauschbegrenzter_befund_hebt_die_sicherheitsstufe_nicht_an():
    """Der eigentliche Zweck der Änderung. Vorher hätte eine verrauschte Spur den
    Vorhofflimmern-Verdacht verstärkt, obwohl sie nichts über den Vorhof sagt."""
    out = combine_with_pwave(_rhythmus("verdacht"), 0.37, 20, pwave_median_control=0.49)
    assert out["confidence"] == "verdacht"
    assert out["pwave_noise_limited"] is True
    assert out["pwave_contradiction"] is False
    assert "Kontrollfenster" in out["pwave_note"]


def test_echter_befund_hebt_die_sicherheitsstufe_weiterhin_an():
    """Gegenprobe: die Sperre darf die bestehende, erwünschte Logik nicht lahmlegen."""
    out = combine_with_pwave(_rhythmus("verdacht"), 0.24, 20, pwave_median_control=0.97)
    assert out["confidence"] == "wahrscheinlich"
    assert out["pwave_noise_limited"] is False


def test_sichtbare_pwelle_senkt_die_sicherheitsstufe_weiterhin():
    """Der Widerspruchsfall (P-Welle sichtbar trotz Vorhofflimmern-Verdacht) bleibt
    unberührt — hier soll gesenkt und widersprochen werden."""
    out = combine_with_pwave(_rhythmus("wahrscheinlich"), 0.95, 20, pwave_median_control=0.96)
    assert out["confidence"] == "verdacht"
    assert out["pwave_contradiction"] is True
    assert out["pwave_noise_limited"] is False


def test_ohne_kontrollwert_verhaelt_sich_alles_wie_vorher():
    """Abwärtskompatibilität: Aufrufer, die `pwave_median_control` nicht übergeben, dürfen
    keine stille Verhaltensänderung bekommen."""
    ohne = combine_with_pwave(_rhythmus("verdacht"), 0.24, 20)
    assert ohne["confidence"] == "wahrscheinlich"
    assert ohne["pwave_noise_limited"] is False


def test_kein_afib_verdacht_bleibt_unberuehrt():
    """Die Stufe greift ausschließlich bei bestehendem Vorhofflimmern-Verdacht ein."""
    out = combine_with_pwave({"verdict": "ektopie_richtung", "confidence": None}, 0.37, 20,
                             pwave_median_control=0.49)
    assert out["pwave_note"] is None
    assert out["pwave_noise_limited"] is False


def test_zu_wenige_fenster_schlagen_die_sperre_nicht_aus():
    """Bei zu wenigen auswertbaren Fenstern gilt weiterhin der bestehende Vorbehalt, und die
    Confidence bleibt unverändert — die Rauschsperre darf diesen Pfad nicht überschreiben."""
    out = combine_with_pwave(_rhythmus("verdacht"), 0.37, 1, pwave_median_control=0.49)
    assert out["confidence"] == "verdacht"
    assert "Zu wenige" in out["pwave_note"]


def test_note_ist_immer_ein_text_wenn_etwas_entschieden_wurde():
    """Jede Entscheidung dieser Stufe muss in der Oberfläche begründbar sein."""
    for p, c in [(0.37, 0.49), (0.24, 0.97), (0.95, 0.96), (0.50, 0.95)]:
        out = combine_with_pwave(_rhythmus(), p, 20, pwave_median_control=c)
        assert isinstance(out["pwave_note"], str) and out["pwave_note"]
        assert not math.isnan(p)
