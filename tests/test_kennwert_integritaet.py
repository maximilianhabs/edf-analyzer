"""Nagelt fest, dass ein ausgegebener Kennwert auch wirklich gemessen ist.

Anlass: externes Review 29.12.2026, alle Befunde nachgemessen (siehe
[[project_edf_nebenbefunde]]). Gemeinsamer Nenner aller fünf Befunde ist nicht ein
Rechenfehler, sondern eine Zahl, die ausgegeben und benotet wird, ohne dass die Vorbedingung
geprüft ist: ein Alpha-Peak ohne Alpha, eine Leistung aus gegenphasig ausgelöschten Kanälen,
eine HRV aus einer Aufnahme, in der sie nicht definiert ist.

Mehrere Tests sind bewusst `xfail(strict=True)`: der Befund ist bestätigt, aber noch nicht
behoben. Wird er behoben, schlägt der Test als XPASS fehl — das ist der Hinweis, die
Markierung zu entfernen, nicht ein Fehlalarm.

Alle Signale sind synthetisch mit festem Seed (keine Patientendaten).
"""
import ast
import os
import sys
import warnings

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
warnings.filterwarnings("ignore")

from analysis.spectral import (  # noqa: E402
    _band_power, _compute_psd, _peak_freq, alpha_peak,
)

ROOT = os.path.join(os.path.dirname(__file__), "..")
FS, DAUER, AMPL = 256.0, 60.0, 20.0
T = np.arange(int(FS * DAUER)) / FS


def _psd(sig):
    return _compute_psd(sig, FS, amp_thresh_uv=9999.0)


# ── Befund A: Alpha-Peak bestätigt seine eigene Vorauswahl (behoben 29.12.2026) ──────────
# Vorher nahm `_peak_freq` argmax INNERHALB der 8–13-Hz-Maske und konnte daher nie etwas
# außerhalb liefern — ohne Alpha im Signal war das Ergebnis trotzdem eine plausible Zahl.

OHNE_ALPHA = [
    ("Theta 6 Hz, kein Alpha", AMPL * np.sin(2 * np.pi * 6 * T)),
    ("Delta 3 Hz (Enzephalopathie)", AMPL * np.sin(2 * np.pi * 3 * T)),
    ("Nulllinie", np.zeros_like(T)),
    ("weisses Rauschen", np.random.default_rng(7).normal(0, AMPL, T.size)),
]


def _mit_1f_untergrund(seed, alpha_uv=0.0, alpha_hz=10.0):
    """1/f-Hintergrund wie echtes EEG, optional mit Alpha-Buckel darauf."""
    r = np.random.default_rng(seed)
    spektrum = np.fft.rfft(r.normal(0, 1, T.size))
    frq = np.fft.rfftfreq(T.size, 1 / FS)
    spektrum[1:] /= frq[1:] ** 0.9
    x = np.fft.irfft(spektrum, T.size)
    x *= 15 / x.std()
    if alpha_uv:
        x = x + alpha_uv * np.sin(2 * np.pi * alpha_hz * T)
    return x


@pytest.mark.parametrize("name,sig", OHNE_ALPHA)
def test_ohne_alpha_wird_kein_gipfel_gemeldet(name, sig):
    """Kein Alpha im Signal → kein verwertbarer Gipfel, auf welchem Weg auch immer.

    Theta, Delta und die Nulllinie scheitern strukturell (kein lokales Maximum). Weißes
    Rauschen hat sehr wohl lokale Maxima und fällt über die hochfrequente Störung — ein
    physikalisches Merkmal des Rauschens, keine gesetzte Gipfelhöhe.
    """
    f, p = _psd(sig)
    r = alpha_peak(f, p, sig=sig, fs=FS)
    assert r["guete"] in ("kein", "nicht_beurteilbar"), f"{name}: {r}"


@pytest.mark.parametrize("name,sig", OHNE_ALPHA)
def test_ohne_alpha_wird_auch_keine_note_vergeben(name, sig):
    """Die Kette bis zur Benotung, nicht nur die Messfunktion."""
    f, p = _psd(sig)
    r = alpha_peak(f, p, sig=sig, fs=FS)
    benotbar = r["guete"] in ("gut", "maessig")
    assert not benotbar, f"{name} würde benotet: {r}"


@pytest.mark.parametrize("name,sig,erwartet", [
    ("echtes Alpha 10 Hz", AMPL * np.sin(2 * np.pi * 10 * T), 10.0),
    # Verlangsamtes Alpha liegt GENAU auf der Bandgrenze. Deshalb prüft die Gipfelbedingung
    # im gesamten Spektrum und nicht nur innerhalb der Maske — sonst wäre dieser klinisch
    # wichtige Fall nicht mehr messbar.
    ("verlangsamtes Alpha 8 Hz", AMPL * np.sin(2 * np.pi * 8 * T), 8.0),
    ("Alpha 8,5 Hz in 1/f", _mit_1f_untergrund(1, 12.0, 8.5), 8.5),
    ("schwaches Alpha in 1/f", _mit_1f_untergrund(4, 4.0, 10.0), 10.0),
    ("sehr schwaches Alpha (2 µV)", _mit_1f_untergrund(5, 2.0, 10.0), 10.0),
])
def test_echtes_alpha_wird_weiterhin_gefunden(name, sig, erwartet):
    """Gegenprobe: die Prüfung darf kein echtes Alpha schlucken — derselbe Fehler andersherum.

    Genau daran ist die erste Fassung gescheitert: eine Schwelle auf der Gipfelhöhe (5,0)
    hätte fünf von acht real beurteilten Aufnahmen verworfen, die der Nutzer als Alpha liest.
    """
    f, p = _psd(sig)
    r = alpha_peak(f, p, sig=sig, fs=FS)
    assert r["guete"] in ("gut", "maessig", "unsicher"), f"{name}: {r}"
    assert r["hz"] == pytest.approx(erwartet, abs=0.5), f"{name}: {r['hz']}"


def test_gemeldeter_gipfel_liegt_im_band():
    """Wird einer gemeldet, stammt er aus dem Band — das war nie das Problem."""
    f, p = _psd(AMPL * np.sin(2 * np.pi * 10 * T))
    assert 8.0 <= _peak_freq(f, p, 8, 13) <= 13.0


@pytest.mark.parametrize("seed", range(6))
def test_rauschen_ergibt_ueber_viele_realisierungen_keinen_gipfel(seed):
    """Eine feste Realisierung könnte Glück sein — die Kriterien müssen über viele halten."""
    rausch = np.random.default_rng(100 + seed).normal(0, AMPL, T.size)
    f, p = _psd(rausch)
    assert alpha_peak(f, p, sig=rausch, fs=FS)["guete"] in ("kein", "nicht_beurteilbar")
    untergrund = _mit_1f_untergrund(200 + seed)
    f, p = _psd(untergrund)
    assert alpha_peak(f, p, sig=untergrund, fs=FS)["guete"] in ("kein", "nicht_beurteilbar")


def test_guetemass_folgt_der_stabilitaet_der_lage():
    """Das Gütemaß ist die Streuung der epochenweisen Lage, nicht die Gipfelhöhe.

    An acht echten Aufnahmen gegengelesen (Nutzer, 29.12.2026): die beiden, die er
    „lehrbuchartig" und „verlässlich" nannte, liegen bei SD 0,27 und 0,35 Hz; die, die er
    „schwer darstellbar" nannte, bei 1,08 bis 1,22 Hz. Eine Schwelle auf der GIPFELHÖHE
    konnte sein Urteil nicht abbilden — er vergibt einen Peak bei Prominenz 1,60 und
    verwirft bei 1,27.
    """
    stabil = AMPL * np.sin(2 * np.pi * 10 * T) + _mit_1f_untergrund(11)
    f, p = _psd(stabil)
    assert alpha_peak(f, p, sig=stabil, fs=FS)["guete"] == "gut"
    # Wandernde Lage: 9 Hz in der ersten, 12 Hz in der zweiten Haelfte.
    halb = T.size // 2
    wandernd = _mit_1f_untergrund(12)
    wandernd[:halb] += AMPL * np.sin(2 * np.pi * 9 * T[:halb])
    wandernd[halb:] += AMPL * np.sin(2 * np.pi * 12 * T[halb:])
    f, p = _psd(wandernd)
    r = alpha_peak(f, p, sig=wandernd, fs=FS)
    assert r["guete"] in ("maessig", "unsicher"), r
    assert r["sd_hz"] > 0.6, r


def test_hochfrequente_stoerung_macht_die_lage_nicht_beurteilbar():
    """„Viel EMG-Artefakt, keine schönen Frequenzen" — die Begründung des Nutzers, gemessen.

    Die so beurteilte Aufnahme liegt bei 12,9 % Leistung über 25 Hz, alle übrigen bei
    0,7 bis 2,7 %.
    """
    emg = _mit_1f_untergrund(13, 6.0, 10.0) + np.random.default_rng(3).normal(0, 9.0, T.size)
    f, p = _psd(emg)
    r = alpha_peak(f, p, sig=emg, fs=FS)
    assert r["guete"] == "nicht_beurteilbar", r
    assert r["emg_pct"] > 5.0, r


def test_verlangsamte_aufnahme_bekommt_keinen_alpha_peak():
    """„Sehr verlangsamtes EEG, da sollte kein Peak detektiert werden" — ebenfalls gemessen.

    Die so beurteilte Aufnahme liegt bei Alpha/Theta 0,34, alle als Alpha gelesenen ≥ 0,73.
    """
    langsam = _mit_1f_untergrund(14) + 3 * AMPL * np.sin(2 * np.pi * 5.5 * T)
    f, p = _psd(langsam)
    r = alpha_peak(f, p, sig=langsam, fs=FS)
    assert r["guete"] == "kein", r
    assert r["alpha_theta"] < 0.5, r


@pytest.mark.parametrize("name,sig,hat_alpha", [
    ("echtes Alpha 10 Hz", AMPL * np.sin(2 * np.pi * 10 * T), True),
    ("Theta 6 Hz", AMPL * np.sin(2 * np.pi * 6 * T), False),
    ("Delta 3 Hz", AMPL * np.sin(2 * np.pi * 3 * T), False),
    ("Nulllinie", np.zeros_like(T), False),
])
def test_alpha_bandleistung_trennt_die_faelle_ebenfalls(name, sig, hat_alpha):
    """Zweiter, unabhängiger Beleg — nicht das Kriterium, aber eine Gegenprobe dazu.

    Weißes Rauschen fehlt hier bewusst: es hat echte Leistung im Alphaband (~16 %) und ist
    allein über die Leistung nicht auszuschließen. Genau deshalb entscheidet die Prominenz.
    """
    f, p = _psd(sig)
    anteil = _band_power(f, p, 8, 13) / max(_band_power(f, p, 1, 45), 1e-12)
    assert (anteil > 0.5) is hat_alpha, f"{name}: Anteil {anteil:.3f}"


# ── Befund B: App mittelte Leistungsspektren, der Report mittelte Spannungen ─────────────
# Behoben 29.12.2026: alle spektralen Kennwerte laufen jetzt über `analysis.spectral.
# psd_mittel` bzw. `views.report._compute_bandpower` mit Kanalliste. `d["post"]` bleibt als
# gemitteltes ZEITsignal bestehen (Rohkurve, Fensterwahl, nichtlineare Zeitbereichsmaße).

def _leistung_app(o1, o2):
    """views/eeg_spectrum.py::_fft_figure — PSDs mitteln (dort ausdrücklich so begründet)."""
    return float(np.mean([_band_power(*_psd(s), 8, 13) for s in (o1, o2)]))


def _leistung_report(o1, o2):
    """Der Weg, den die Reports gehen: analysis.spectral.psd_mittel über die Einzelkanäle."""
    from analysis.spectral import psd_mittel
    return _band_power(*psd_mittel([o1, o2], FS, amp_thresh_uv=9999.0), 8, 13)


@pytest.mark.parametrize("grad", [45, 90, 135, 180])
def test_report_und_app_melden_dieselbe_alpha_leistung(grad):
    """Befund B, behoben. Gemessen vor dem Fix (Spannungsmittel im Report): 45° → 200/170,7,
    90° → 200/100, 135° → 200/29,3, 180° → 200/0 µV². Jetzt phasenunabhängig 200/200."""
    o1 = AMPL * np.sin(2 * np.pi * 10 * T)
    o2 = AMPL * np.sin(2 * np.pi * 10 * T + np.deg2rad(grad))
    app, rep = _leistung_app(o1, o2), _leistung_report(o1, o2)
    assert rep == pytest.approx(app, rel=0.02), f"{grad}°: App {app:.1f}, Report {rep:.1f}"


def test_report_und_app_stimmen_bei_gleichphasigen_kanaelen_ueberein():
    """Gleichphasig stimmte auch vorher überein — der Fehler war allein die Phase."""
    o1 = AMPL * np.sin(2 * np.pi * 10 * T)
    assert _leistung_report(o1, o1.copy()) == pytest.approx(_leistung_app(o1, o1.copy()), rel=0.02)


def test_gegenphasige_kanaele_loeschen_sich_nicht_mehr_aus():
    """Der entscheidende Fall. Das Spannungsmittel steht als Gegenprobe daneben: es ergibt
    weiterhin ~0 — nicht weil der Code falsch wäre, sondern weil Phasenauslöschung ein
    physikalischer Effekt ist, dem man nur durch die Reihenfolge der Mittelung entgeht."""
    o1 = AMPL * np.sin(2 * np.pi * 10 * T)
    assert _leistung_report(o1, -o1) == pytest.approx(AMPL ** 2 / 2, rel=0.05)
    assert _band_power(*_psd((o1 + (-o1)) / 2), 8, 13) < 1.0


def _edf_mit_gegenphasigem_okziput(ziel, grad=180):
    """Kleine echte EDF-Datei: O1 und O2 gegenphasig, F3/F4 gleichphasig schwächer.

    Nachgebaute Hilfsfunktionen können am echten Weg vorbeigehen — deshalb hier eine Datei
    und der Aufruf der Report-Funktion selbst.
    """
    pyedflib = pytest.importorskip("pyedflib")
    namen = ["O1", "O2", "F3", "F4"]
    o1 = AMPL * np.sin(2 * np.pi * 10 * T)
    daten = [o1, AMPL * np.sin(2 * np.pi * 10 * T + np.deg2rad(grad)),
             5.0 * np.sin(2 * np.pi * 10 * T), 5.0 * np.sin(2 * np.pi * 10 * T)]
    w = pyedflib.EdfWriter(str(ziel), len(namen), file_type=pyedflib.FILETYPE_EDFPLUS)
    try:
        w.setSignalHeaders([{"label": n, "dimension": "uV", "sample_frequency": FS,
                             "physical_min": -500.0, "physical_max": 500.0,
                             "digital_min": -32768, "digital_max": 32767,
                             "transducer": "", "prefilter": ""} for n in namen])
        w.writeSamples([d.copy() for d in daten])
    finally:
        w.close()
    return {"data": np.array([d * 1e-6 for d in daten]), "sfreq": FS, "duration_s": DAUER,
            "eeg_map": {n: i for i, n in enumerate(namen)},
            "ch_idx": {n: i for i, n in enumerate(namen)}, "ecg_channels": []}


def test_report_pfad_verliert_bei_gegenphasigem_okziput_keine_alpha_leistung(tmp_path):
    """Über die echte Report-Funktion, nicht über Hilfsfunktionen: `_eeg_metrics` liefert die
    Werte für PDF und Excel. Vor dem Fix war die absolute Alpha-Leistung posterior ~0 µV² und
    der relative Alphaanteil fiel entsprechend zusammen."""
    from analysis.report_export import _eeg_metrics
    ziel = tmp_path / "gegenphasig.edf"
    edf = _edf_mit_gegenphasigem_okziput(ziel)
    m = _eeg_metrics(edf, str(ziel))
    assert m["abs_post"]["Alpha"] == pytest.approx(AMPL ** 2 / 2, rel=0.1), m["abs_post"]
    assert m["rel_post"]["Alpha"] > 90.0, m["rel_post"]


# ── Befund E: Bandgrenzen verlieren Leistung durch trapezoid auf Teilmengen ──────────────
BAENDER = [("Delta", 1, 4), ("Theta", 4, 8), ("Alpha", 8, 13), ("Beta", 13, 30)]


@pytest.mark.parametrize("hz", [3.0, 6.0, 10.0, 20.0])
def test_bandsumme_stimmt_in_bandmitte(hz):
    f, p = _psd(AMPL * np.sin(2 * np.pi * hz * T))
    summe = sum(_band_power(f, p, lo, hi) for _, lo, hi in BAENDER)
    assert summe == pytest.approx(AMPL ** 2 / 2, rel=0.02)


@pytest.mark.parametrize("hz", [4.0, 8.0, 13.0])
def test_bandsumme_stimmt_auch_auf_der_bandgrenze(hz):
    """Befund E, behoben 30.12.2026. Vorher halbierte `np.trapezoid` über die maskierte
    Teilmenge die Randbins: gemessen 116,7 statt 200 µV², also 41,7 % zu wenig, und zwar
    ausgerechnet dort, wo zwei Bänder sich ihre Grenze teilen."""
    f, p = _psd(AMPL * np.sin(2 * np.pi * hz * T))
    summe = sum(_band_power(f, p, lo, hi) for _, lo, hi in BAENDER)
    assert summe == pytest.approx(AMPL ** 2 / 2, rel=0.02)


def test_bandflaeche_ist_die_einzige_quelle_der_bandleistung():
    """Kein Modul darf `np.trapezoid` wieder auf eine maskierte Teilmenge loslassen.

    Struktureller Test, weil der Fehler an acht Stellen gleichzeitig stand: Eine Zahl, die
    nur beim AUFTEILEN falsch wird, fällt in keiner Gesamtprobe auf — die Gesamtleistung
    stimmte die ganze Zeit.
    """
    import pathlib
    treffer = []
    for datei in list(pathlib.Path(ROOT).glob("analysis/*.py")) + list(pathlib.Path(ROOT).glob("views/*.py")):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if "np.trapezoid(" in zeile and not zeile.lstrip().startswith("#"):
                treffer.append(f"{datei.name}:{nr}")
    assert not treffer, "np.trapezoid über Teilmengen zurück: " + ", ".join(treffer)


def test_bandflaeche_vertraegt_ungleichmaessiges_frequenzraster():
    """`np.gradient` liefert auch bei ungleichmäßigem Raster die Bin-Breite — das Lomb-
    Scargle-Spektrum der HRV nutzt denselben Helfer."""
    from analysis.spectral import bandflaeche
    f_gleich = np.linspace(0.0, 10.0, 201)
    p = np.ones_like(f_gleich)
    assert bandflaeche(f_gleich, p, 2.0, 6.0) == pytest.approx(4.0, rel=0.02)
    f_un = np.r_[np.linspace(0.0, 5.0, 51), np.linspace(5.1, 10.0, 150)]
    assert bandflaeche(f_un, np.ones_like(f_un), 2.0, 6.0) == pytest.approx(4.0, rel=0.05)


def test_gesamtleistung_ueber_alle_bins_ist_korrekt():
    """Grenzt die Ursache ein: nicht die PSD ist falsch, nur das Aufteilen."""
    f, p = _psd(AMPL * np.sin(2 * np.pi * 8 * T))
    assert float(np.sum(p) * (f[1] - f[0])) == pytest.approx(AMPL ** 2 / 2, rel=0.02)


# ── Befund D: Benchmark und Anwendung bereinigen RR-Serien verschieden ───────────────────

def test_benchmark_und_anwendung_bereinigen_gleich():
    """Befund D, behoben 30.12.2026: eine Kette statt zweier.

    Vorher nutzte `benchmarks/run_hrv.py` über `build_rr_series` eine 3-stufige Bereinigung
    (20 % vom gleitenden Median), Oberfläche/PDF/Export dagegen die 4-stufige aus
    `compute_rr`. Beide rechnen jetzt über `analysis.ecg.rr_artefaktmaske`.

    Das Signal trifft den Fehlerfall wirklich: ein glatter Sinus reizt das 20-%-Kriterium
    nie, erst 5 % Extrasystolen trennten die Ketten (Benchmark 10,0 %, App 6,5 %).
    """
    from analysis.ecg import build_rr_series, rr_artefaktmaske, rr_aus_datei  # noqa: F401
    rng = np.random.default_rng(3)
    rr = 800 + rng.normal(0, 15, 400)
    for i in range(20, 399, 40):
        rr[i], rr[i + 1] = 500.0, 1100.0
    peaks = np.concatenate([[0], np.cumsum(rr)]) * FS / 1000.0
    serie = build_rr_series(peaks.astype(int), FS)
    assert np.array_equal(serie.artifact_mask, rr_artefaktmaske(serie.rr_ms))


def test_app_und_benchmark_rechnen_dieselbe_funktion():
    """Härter als ein Zahlenvergleich: die Oberfläche darf gar keine eigene Kette mehr haben.

    Ein Zahlenvergleich kann zufällig stimmen; dieser Test fällt, sobald jemand in
    `views/ecg_hrv.py` wieder eine eigene Bereinigung einbaut. Geprüft wird am Quelltext,
    weil die Gefahr eine strukturelle ist: zwei Ketten, die auseinanderlaufen.
    """
    quelle = open(os.path.join(ROOT, "views", "ecg_hrv.py"), encoding="utf-8").read()
    assert "rr_aus_datei" in quelle, "compute_rr soll nur noch der gecachte Mantel sein"
    for verraeter in ("def hampel(", "def local_pct_filter(", "1.4826"):
        assert verraeter not in quelle, f"eigene Bereinigungslogik zurück in views/: {verraeter}"


def test_dropout_stufe_verwirft_kein_quantisiertes_sinussignal():
    """Die alte Dropout-Stufe (3 gleiche Werte in Folge) traf die Quantisierung, nicht den
    Dropout. Gemessen am 30.12.2026 an 16 echten Aufnahmen: bei 200 Hz liegt das RR-Raster
    bei 5 ms, `CA17732P` hat 71 verschiedene RR-Werte auf 1491 Intervallen und 25,2 %
    gleiche Nachbarn — 295 Intervalle galten als „Dropout", alle bei 740–850 ms um den
    RR-Median von 805 ms. Echter Dropout ergibt Läufe von Dutzenden.
    """
    from analysis.ecg import rr_artefaktmaske, RR_DROPOUT_LAUF
    rng = np.random.default_rng(11)
    roh = 800 + rng.normal(0, 12, 600)
    gerastert = np.round(roh / 5.0) * 5.0          # 200 Hz → 5-ms-Raster
    assert (np.diff(gerastert) == 0).mean() > 0.1, "Testsignal trifft den Fehlerfall nicht"
    # Entscheidend ist nicht, dass gar nichts wegfällt (Hampel und Lokalfilter greifen auch
    # bei sauberem Rauschen), sondern dass die RASTERUNG nichts kostet: dasselbe Signal
    # ungerastert muss gleich viel verlieren. Mit der alten Schwelle 3 war das nicht so.
    anteil_roh = float(rr_artefaktmaske(roh).mean())
    anteil_gerastert = float(rr_artefaktmaske(gerastert).mean())
    assert anteil_gerastert == pytest.approx(anteil_roh, abs=0.02), (
        f"gerastert {anteil_gerastert:.1%} gegen ungerastert {anteil_roh:.1%}")

    # Gegenprobe: ein echter Dropout wird weiterhin gefunden.
    mit_dropout = np.r_[gerastert[:300], np.full(RR_DROPOUT_LAUF + 8, 500.0),
                        gerastert[300:]]
    maske = rr_artefaktmaske(mit_dropout)
    assert maske[300:300 + RR_DROPOUT_LAUF + 8].all()


# ── Befund C: die Verwertbarkeitssperre muss in JEDEM Ausgabeweg greifen ─────────────────
# Das ist der einzige Befund mit unmittelbarer Behandlungskonsequenz: ein PDF, das bei
# Vorhofflimmern "SDNN normal" grün färbt, wird Internisten vorgelegt.

BENOTENDE_MODULE = [
    "analysis/pdf_report.py",
    "analysis/report_export.py",
    "analysis/glory_report.py",
    "views/ecg_hrv.py",
]


@pytest.mark.parametrize("modul", BENOTENDE_MODULE)
def test_jeder_weg_der_hrv_benotet_prueft_auch_die_verwertbarkeit(modul):
    """Wer `grade_hrv` aufruft, muss `hrv_validity` kennen — sonst benotet er ungeprüft."""
    quelle = open(os.path.join(ROOT, modul), encoding="utf-8").read()
    if "grade_hrv" not in quelle:
        pytest.skip(f"{modul} benotet keine HRV")
    assert "hrv_validity" in quelle, (
        f"{modul} ruft grade_hrv auf, prüft aber nie die Verwertbarkeit — "
        "SDNN/RMSSD werden bei Vorhofflimmern als 'normal' ausgegeben")


def test_sperre_wird_nirgends_nur_mit_dem_ausschlussanteil_aufgerufen():
    """`hrv_validity` nimmt rhythm_verdict und ectopy_pct — sie müssen auch ankommen.

    Befund, den das externe Review nicht gefunden hat: der Aufruf lautete
    `hrv_validity(_excl_pct)`. Beide Überstimmungen waren damit toter Code mit grünen Tests.
    Seit dem Fix beschafft `hrv_validity_fuer_aufnahme()` sie zentral; dieser Test verbietet,
    dass eine Aufrufstelle wieder daran vorbeigeht.
    """
    module = BENOTENDE_MODULE + ["analysis/poincare_morphology.py"]
    duenn = []
    for modul in module:
        pfad = os.path.join(ROOT, modul)
        baum = ast.parse(open(pfad, encoding="utf-8").read(), filename=pfad)
        for knoten in ast.walk(baum):
            if not (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name)
                    and knoten.func.id == "hrv_validity"):
                continue
            namen = {kw.arg for kw in knoten.keywords}
            if len(knoten.args) < 3 and not {"rhythm_verdict", "ectopy_pct"} <= namen:
                duenn.append(f"{modul}:{knoten.lineno}")
    assert not duenn, (
        "hrv_validity ohne rhythm_verdict/ectopy_pct aufgerufen in " + ", ".join(duenn)
        + " — die Vorhofflimmer- und Ektopie-Überstimmung sind damit wirkungslos. "
        "Stattdessen hrv_validity_fuer_aufnahme() benutzen.")


def test_gemeinsamer_helfer_beschafft_rhythmus_und_ektopie():
    """Der zentrale Helfer muss beide Gründe wirklich holen, nicht nur durchreichen."""
    from analysis import poincare_morphology as pm
    quelle = open(os.path.join(ROOT, "analysis/poincare_morphology.py"), encoding="utf-8").read()
    assert "classify_afib_risk" in quelle, "Rhythmusverdikt wird nicht beschafft"
    assert "ectopy_summary" in quelle, "Ektopieanteil wird nicht beschafft"
    # Ohne Signal und ohne Pfad bleibt nur der Ausschlussanteil — und das Ergebnis sagt es.
    res = pm.hrv_validity_fuer_aufnahme(100, 95)
    assert res["rhythm_verdict"] is None and res["ectopy_pct"] is None
    assert res["excluded_pct"] == pytest.approx(5.0)


@pytest.mark.parametrize("verdikt,ektopie,erwartet", [
    ("afib_verdaechtig", 2.0, "nicht_verwertbar"),   # Rhythmus überstimmt sauberen Ausschluss
    (None, 18.0, "nicht_verwertbar"),                # Ektopie überstimmt ihn ebenso
    ("sinus", 1.0, "ok"),
])
def test_sperre_greift_auch_bei_niedrigem_ausschlussanteil(verdikt, ektopie, erwartet):
    """Sonst rettet nur der Zufall: an der AFib-Fixture greift sie über 25,3 % Ausschluss."""
    from analysis.poincare_morphology import hrv_validity
    res = hrv_validity(1.0, rhythm_verdict=verdikt, ectopy_pct=ektopie)
    assert res["level"] == erwartet, res
