"""Poincaré-Morphologie (Stufe 2c): Form der RR-Punktwolke und HRV-Verwertbarkeit.

Hintergrund: CosEn misst nur, WIE unregelmäßig eine RR-Serie ist. Gehäufte Extrasystolen auf
regelmäßigem Grundrhythmus und Vorhofflimmern können denselben CosEn-Wert liefern, sehen im
Poincaré-Plot aber verschieden aus: Extrasystolen setzen je Ereignis genau drei Punkte in drei
feste Felder (Propeller um eine Zentralwolke), Vorhofflimmern erzeugt eine ungerichtete Wolke
ohne Zentrum. Diese Tests nageln diese Unterscheidung und die Schwellen dahinter fest.

Alle RR-Serien sind synthetisch und mit festem Seed erzeugt (keine Patientendaten).
"""
import os
import sys
import warnings

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
warnings.filterwarnings("ignore")

from analysis.poincare_morphology import (  # noqa: E402
    MIN_INTERVALS,
    cell_counts,
    describe,
    hrv_validity,
)


# ── Synthetische Serien ──────────────────────────────────────────────────────────────────

def _grundrhythmus(n: int, basis_ms: float, rauschen_ms: float, seed: int) -> np.ndarray:
    """Regelmäßiger Grundrhythmus mit gleichverteiltem Rauschen von ± `rauschen_ms`."""
    rng = np.random.default_rng(seed)
    return basis_ms + rng.uniform(-rauschen_ms, rauschen_ms, n)


def _mit_extrasystolen(n_schlaege: int, abstand: int, basis_ms: float = 750.0,
                       kurz_ms: float = 450.0, lang_ms: float = 980.0,
                       seed: int = 1) -> np.ndarray:
    """Grundrhythmus, in dem alle `abstand` Intervalle ein Paar (kurz, lang) eingefügt wird.

    Jede Extrasystole besteht aus einem vorzeitigen Intervall direkt gefolgt von der Pause;
    danach läuft der Grundrhythmus normal weiter.
    """
    rng = np.random.default_rng(seed)
    out: list[float] = []
    while len(out) < n_schlaege:
        out.extend(basis_ms + rng.uniform(-15, 15, abstand - 2))
        out.append(kurz_ms + rng.uniform(-10, 10))
        out.append(lang_ms + rng.uniform(-10, 10))
    return np.array(out[:n_schlaege])


def _sinus_mit_atmung(n: int, basis_ms: float = 850.0, seed: int = 2) -> np.ndarray:
    """Normaler Sinusrhythmus: ±4 % Atemschwankung (Periode ~4 Schläge) plus wenig Rauschen."""
    rng = np.random.default_rng(seed)
    atmung = 0.04 * basis_ms * np.sin(2 * np.pi * np.arange(n) / 4.0)
    return basis_ms + atmung + rng.normal(0.0, 3.0, n)


def _einzelne_extrasystolen(n: int, positionen: list[int], seed: int = 3) -> np.ndarray:
    """Sinusrhythmus mit isolierten Extrasystolen (kurz, lang) an den gegebenen Positionen."""
    rr = _sinus_mit_atmung(n, seed=seed)
    for p in positionen:
        rr[p] = 450.0
        rr[p + 1] = 1000.0
    return rr


# ── 1. Propeller-Muster ──────────────────────────────────────────────────────────────────

def test_propeller_wird_als_zentral_mit_armen_erkannt():
    """Extrasystole alle 6 Schläge auf Grundrhythmus muss als Propeller erkannt werden.

    Das ist die Kernunterscheidung der Stufe: Zentralwolke plus gerichtete Arme spricht für
    gehäufte Extrasystolen und gegen Vorhofflimmern, obwohl CosEn beide gleich bewertet.
    """
    res = describe(_mit_extrasystolen(120, abstand=6))
    assert res["pattern"] == "zentral_mit_armen"
    assert res["arm_fraction"] > 0.8
    assert res["arm_balance"] > 0.8
    assert res["diffuse_fraction"] < 0.1


def test_propeller_arme_sind_gleich_besetzt():
    """Jede Extrasystole setzt genau einen Punkt in jedes der drei Ektopie-Felder.

    Das ist der mechanistische Kern: bei reiner Ektopie müssen die drei Arme (6, 10 und
    3 Uhr) deshalb gleich viele Punkte tragen. Eine ungerichtete Wolke tut das nicht.
    """
    res = describe(_mit_extrasystolen(120, abstand=6))
    ns = [arm["n"] for arm in res["arms"]]
    assert len(ns) == 3
    assert min(ns) >= 15            # 120 Intervalle / 6 = 20 Extrasystolen
    assert max(ns) - min(ns) <= 1   # nahezu gleich (Serienrand kann einen Punkt kosten)
    assert [arm["richtung"] for arm in res["arms"]] == ["~6 Uhr", "~10 Uhr", "~3 Uhr"]


# ── 2. Diffuse Wolke ─────────────────────────────────────────────────────────────────────

def test_diffuse_wolke_vorhofflimmerartig_wird_als_diffus_erkannt():
    """Unabhängige RR-Werte ohne Grundrhythmus müssen als diffus gelten.

    Bei unabhängigen Ziehungen folgt auf ein kurzes Intervall mit derselben Wahrscheinlichkeit
    wieder ein kurzes wie ein langes; die Felder kurz→kurz und lang→lang füllen sich also
    zwangsläufig. Eine isolierte Extrasystole lässt sie leer, weil auf die Pause kein zweiter
    vorzeitiger Schlag folgt und auf das kurze Intervall immer die Pause. Genau diese
    Felder trennen Vorhofflimmern von Ektopie.
    """
    rr = np.random.default_rng(10).uniform(400, 1100, 300)
    res = describe(rr)
    assert res["pattern"] == "diffus"
    assert res["central_fraction"] < 0.3
    assert res["diffuse_fraction"] > 0.1


# ── 3. und 4. Schmale Wolke ──────────────────────────────────────────────────────────────

def test_normaler_sinusrhythmus_ist_schmal():
    """Atemschwankung von ±4 % liegt innerhalb des ±15-%-Zentrums: schmale Wolke."""
    res = describe(_sinus_mit_atmung(200))
    assert res["pattern"] == "schmal"
    assert res["central_fraction"] > 0.95


def test_einzelne_ausreisser_kippen_das_urteil_nicht():
    """Wenige Extrasystolen in langer Serie dürfen kein Propellermuster ergeben.

    Vier Extrasystolen setzen 12 Außenpunkte (genau MIN_OUTER_POINTS), alle in den
    Ektopie-Feldern und perfekt balanciert. Ohne die Schwelle ARM_SHARE_OF_ALL_MIN würde das
    als Propeller gelten. In 600 Intervallen sind es nur 2 % aller Punkte, also bleibt es
    schmal. Dieser Test sichert genau diese Schwelle ab.
    """
    rr = _einzelne_extrasystolen(600, positionen=[100, 230, 360, 490])
    res = describe(rr)
    assert res["n_outer"] == 12     # sonst würde die MIN_OUTER-Schwelle greifen, nicht ARM_SHARE
    assert res["arm_fraction"] == pytest.approx(1.0)
    assert res["pattern"] == "schmal"


def test_dieselben_extrasystolen_in_kurzer_serie_sind_ein_muster():
    """Gegenprobe zu den Ausreißern: dieselben vier Extrasystolen in 100 Intervallen zählen.

    Zeigt, dass es der Anteil an allen Punkten ist, der das Urteil trägt, und nicht die
    Zahl der Extrasystolen allein.
    """
    rr = _einzelne_extrasystolen(100, positionen=[10, 35, 60, 85])
    assert describe(rr)["pattern"] == "zentral_mit_armen"


# ── 5. Zu kurze und defekte Serien ───────────────────────────────────────────────────────

@pytest.mark.parametrize("n", [5, MIN_INTERVALS - 1])
def test_zu_kurze_serie_ist_unbestimmt_mit_hinweis(n):
    """Unter MIN_INTERVALS darf nichts über die Form behauptet werden, aber ein Grund fehlt nie."""
    res = describe(_sinus_mit_atmung(n))
    assert res["pattern"] == "unbestimmt"
    assert isinstance(res["note"], str) and res["note"].strip()


def test_genau_min_intervals_wird_beurteilt():
    """Grenzfall: bei exakt MIN_INTERVALS Intervallen greift die Längenprüfung nicht mehr."""
    assert describe(_sinus_mit_atmung(MIN_INTERVALS))["pattern"] == "schmal"


def test_leere_serie_stuerzt_nicht_ab():
    """Eine leere RR-Liste (z. B. EKG ohne erkannte Schläge) darf die Oberfläche nicht brechen."""
    res = describe(np.array([]))
    assert res["pattern"] == "unbestimmt"
    assert res["n_pairs"] == 0
    assert res["note"]


def test_serie_mit_nullwert_stuerzt_nicht_ab():
    """Ein Nullintervall (Detektionsfehler) macht den Median unbrauchbar: unbestimmt statt Absturz."""
    rr = _sinus_mit_atmung(100)
    rr[50] = 0.0
    res = describe(rr)
    assert res["pattern"] == "unbestimmt"
    assert res["note"]


# ── 6. Skaleninvarianz ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("erzeuger", [
    lambda: _mit_extrasystolen(120, abstand=6),
    lambda: np.random.default_rng(10).uniform(400, 1100, 300),
    lambda: _sinus_mit_atmung(200),
], ids=["propeller", "diffus", "schmal"])
def test_urteil_ist_unabhaengig_von_der_herzfrequenz(erzeuger):
    """Dieselbe Serie bei 750 und 1200 ms Grundfrequenz muss gleich beurteilt werden.

    Das Raster ist relativ zum Median definiert. Wäre es absolut, würden Bradykardie- und
    Tachykardie-Aufnahmen bei identischer Form verschieden eingestuft.
    """
    rr = erzeuger()
    faktor = 1200.0 / 750.0
    a, b = describe(rr), describe(rr * faktor)
    assert a["pattern"] == b["pattern"]
    for schluessel in ("arm_fraction", "diffuse_fraction", "central_fraction", "arm_balance"):
        if np.isnan(a[schluessel]):
            assert np.isnan(b[schluessel])
        else:
            assert b[schluessel] == pytest.approx(a[schluessel], abs=1e-9)
    assert b["median_rr"] == pytest.approx(a["median_rr"] * faktor)


# ── 7. cell_counts ───────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("rr", [
    _mit_extrasystolen(120, abstand=6),
    np.random.default_rng(10).uniform(400, 1100, 300),
    _sinus_mit_atmung(50),
], ids=["propeller", "diffus", "schmal"])
def test_feldersumme_entspricht_zahl_der_punktepaare(rr):
    """Jedes Intervallpaar muss in genau einem Feld landen, sonst gehen Punkte verloren."""
    cc = cell_counts(rr)
    assert sum(cc["cells"].values()) == cc["n_pairs"] == len(rr) - 1


def test_handgebaute_miniserie_hat_erwartete_feldbesetzung():
    """Handgerechnete Besetzung als Referenz, unabhängig von der Implementierung.

    Median 800 ms, also kurz < 680 und lang > 920. Klassen: N N N K L N N, damit die Paare
    (N,N) (N,N) (N,K) (K,L) (L,N) (N,N): drei Zentrumspunkte und je ein Punkt in den drei
    Ektopie-Feldern.
    """
    cc = cell_counts(np.array([800, 800, 800, 500, 1000, 800, 800], dtype=float))
    assert cc["median_rr"] == 800.0
    assert cc["n_pairs"] == 6
    assert cc["cells"] == {("normal", "normal"): 3, ("normal", "kurz"): 1,
                           ("kurz", "lang"): 1, ("lang", "normal"): 1}


# ── 8. hrv_validity ──────────────────────────────────────────────────────────────────────

def _pruefe_form(res: dict) -> None:
    """Gemeinsame Zusicherung: reasons leer genau bei ok, note immer nicht-leerer String."""
    assert isinstance(res["note"], str) and res["note"].strip()
    if res["level"] == "ok":
        assert res["reasons"] == []
    else:
        assert res["reasons"]


@pytest.mark.parametrize("excluded_pct, erwartet", [
    (2, "ok"),
    (8, "eingeschraenkt"),
    (36, "nicht_verwertbar"),  # echter Messwert der Aufnahme, die diesen Code ausgelöst hat
])
def test_hrv_validity_stufen_nach_ausschlussanteil(excluded_pct, erwartet):
    """Die drei Stufen nach Anteil ausgeschlossener Intervalle (5 % und 15 % Grenze)."""
    res = hrv_validity(excluded_pct)
    assert res["level"] == erwartet
    _pruefe_form(res)


def test_hrv_validity_vorhofflimmern_ueberstimmt_geringen_ausschluss():
    """Bei Flimmerverdacht gibt es keine NN-Intervalle, auch wenn kaum etwas ausgeschlossen wurde."""
    res = hrv_validity(1, rhythm_verdict="afib_verdaechtig")
    assert res["level"] == "nicht_verwertbar"
    _pruefe_form(res)


def test_hrv_validity_extrasystolen_sind_keine_artefakte():
    """Hohe Ektopie macht HRV unbrauchbar, und der Grund muss das Missverständnis ausräumen.

    Wer Extrasystolen für Artefakte hält, übersieht, dass sie echte Schläge sind und der Reihe
    trotz Ausschluss fehlen. Der Hinweistext muss das sagen.
    """
    res = hrv_validity(1, ectopy_pct=18)
    assert res["level"] == "nicht_verwertbar"
    _pruefe_form(res)
    text = " ".join(res["reasons"])
    assert "Extrasystolen" in text
    assert "KEINE Artefakte" in text


def test_hrv_validity_nan_stuerzt_nicht_ab():
    """Fehlt der Ausschlussanteil (NaN), darf nichts brechen und nichts erfunden werden."""
    res = hrv_validity(float("nan"))
    assert res["level"] == "ok"
    _pruefe_form(res)


def test_hrv_validity_nan_blockiert_andere_gruende_nicht():
    """NaN beim Ausschlussanteil darf einen vorliegenden Flimmerverdacht nicht verschlucken."""
    res = hrv_validity(float("nan"), rhythm_verdict="afib_verdaechtig")
    assert res["level"] == "nicht_verwertbar"
    _pruefe_form(res)
