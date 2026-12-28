#!/usr/bin/env python3
"""River-SAR 2.1: strojenie parametrów WYŁĄCZNIE na sprawach uczących.

Uruchomienie z katalogu repozytorium przez python3 tools/train.py --help

Skrypt nie ma dostępu do wyników spraw kontrolnych testu 2.0 ani do nowych spraw: korzysta z
`rsar2/dane.zbior_uczacy_v2()`, które oddaje tylko sprawy uczące. Różnice wobec wersji 2.0:

1. Funkcja wiarygodności jest przedziałowa: prawdopodobieństwo, że odległość leży między x/1,2 a x·1,2
   (opisy prasowe podają odległość z dokładnością rzędu 20%). Dzięki temu można w niej uwzględnić
   przegrody i ograniczenie prędkości, które mają w rozkładzie skoki. W wersji 2.0 parametry
   dopasowano bez przegród, a przegrody dokładano w prognozie, więc skracały rozkład drugi raz.
2. Nowy parametr κ: pochylenie rozkładu szerokiego (`model21.py`).
3. Rozkład czasu do odnalezienia ma dwa garby (`model21.py`).

Stałe (skuteczność przegród, u_max, zapas czasu, granica 1 °C) są przepisane z wersji 2.0.
"""
from __future__ import annotations

from datetime import date

import hashlib
import json
import math
import multiprocessing as mp
import os
import sys

for _zmienna in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_zmienna, "1")  # liczą procesy robocze; dodatkowe wątki bibliotek tylko by je spowalniały

import numpy as np  # noqa: E402
from scipy.optimize import minimize  # noqa: E402

TU = os.path.dirname(os.path.abspath(__file__))
RSAR2 = os.path.join(os.path.dirname(TU), "rsar2")
sys.path[:0] = [TU, RSAR2]
import dopasuj as D20  # noqa: E402  (wersja 2.0: tablice spraw, stałe, punkty odniesienia)
import model21 as M  # noqa: E402
import ocena as O  # noqa: E402
from dane import zbior_uczacy_v2, plik_wyniku  # noqa: E402

PLIK_PARAMETROW = plik_wyniku("parametry21.json")
DATA_STROJENIA = date.today().isoformat()
DOKLADNOSC_ZAPISU = 1.2              # odległość x oznacza przedział od x/1,2 do x·1,2
LN_G = math.log(DOKLADNOSC_ZAPISU)
R_ZAPORA, R_JAZ, U_MAX_MS = D20.R_ZAPORA, D20.R_JAZ, D20.U_MAX_MS
TW_MIN_C, ZAPAS_CZASU_DANE_DOBY, T_MIN_DANE_DOBY = D20.TW_MIN_C, D20.ZAPAS_CZASU_DANE_DOBY, D20.T_MIN_DANE_DOBY

STARTY = [s + [0.1] for s in D20.STARTY]
GRANICE = list(D20.GRANICE) + [(-1.5, 1.5)]
KARA_KAPPA = 0.5                     # słaba kara: 0,5 · (κ/0,5)²
STARTY_CZASU = [[-1.0, -2.0, -0.3, 1.8, 0.1, -0.1, 0.04], [0.0, -1.5, 0.0, 2.2, -0.2, -0.1, 0.04], [-0.8, -0.4, 0.4, 2.5, -0.3, -0.2, 0.08]]
GRANICE_CZASU = [(-5, 5), (-5, 1.5), (-1.6, 1), (0, 6), (-1.6, 1), (-0.5, 0.3), (-0.6, 0.6)]
KARA_U1 = 0.2                        # słaba kara: 0,5 · (u1/0,2)²
KARY_OPIS = D20.KARY_OPIS + " + 0,5·(κ/0,5)²; rozkład czasu: 0,5·(u1/0,2)²"


def macierze_przegrod(d):
    """Przegrody wszystkich spraw jako dwie macierze: odległości (brak = nieskończoność) i skuteczności."""
    k = max(1, max(len(v) for v in d["przegrody"]))
    odl, sku = np.full((len(d["x"]), k), np.inf), np.zeros((len(d["x"]), k))
    for i, lista in enumerate(d["przegrody"]):
        for j, (dkm, r) in enumerate(D20.przegrody_r(lista)):
            odl[i, j], sku[i, j] = dkm, r
    return odl, sku


def cdf_spraw(p, x, d, idx, odl, sku):
    """Pełna dystrybuanta (z ograniczeniem i przegrodami) przy znanym czasie, dla wielu spraw naraz."""
    t, tw, q = d["t"][idx], d["tw"][idx], d["q"][idx]
    f = M.cdf_podstawowa(p, x, t, tw, q, TW_MIN_C)
    xm = 86.4 * U_MAX_MS * (np.maximum(t, M.T_MIN_DOBY) + ZAPAS_CZASU_DANE_DOBY)
    f = np.where(x >= xm, 1.0, f / np.maximum(M.cdf_podstawowa(p, xm, t, tw, q, TW_MIN_C), 1e-300))
    return 1.0 - (1.0 - f) * np.prod(np.where(x[:, None] >= odl[idx], 1.0 - sku[idx], 1.0), axis=1)


def minus_log_wiarygodnosc(th, d, idx, odl, sku):
    p = M.rozpakuj(th)
    x = d["x"][idx]
    g = (cdf_spraw(p, x * DOKLADNOSC_ZAPISU, d, idx, odl, sku) - cdf_spraw(p, x / DOKLADNOSC_ZAPISU, d, idx, odl, sku)) / (2 * LN_G)
    kara = (
        0.5 * ((th[1] - math.log(0.8)) / 1.5) ** 2 + 0.5 * (th[8] / 2.0) ** 2 + 0.5 * ((th[5] - math.log(0.4)) / 1.5) ** 2
        + 0.5 * (th[2] / 4.0) ** 2 + 0.5 * (th[3] / 4.0) ** 2 + 0.5 * (th[10] / KARA_KAPPA) ** 2
    )
    return float(-np.sum(d["w"][idx] * np.log(np.maximum(g, 1e-300))) + kara)


def _najlepszy(funkcja, starty, granice, argumenty):
    wyniki = [minimize(funkcja, np.array(s, dtype=float), args=argumenty, method="L-BFGS-B", bounds=granice, options={"maxiter": 800}) for s in starty]
    r = min(wyniki, key=lambda w: w.fun)
    return r.x, float(r.fun)


def dopasuj(d, idx, dodatkowe=()):
    odl, sku = macierze_przegrod(d)
    return _najlepszy(minus_log_wiarygodnosc, list(dodatkowe) + STARTY, GRANICE, (d, idx, odl, sku))


def _minus_log_czasu(v, y, dtw, w):
    pi = 1.0 / (1.0 + np.exp(-(v[0] + v[6] * dtw)))
    s1, s2 = math.exp(v[2]), math.exp(v[4])
    g = pi * M.M20._phi((y - v[1]) / s1) / s1 + (1.0 - pi) * M.M20._phi((y - v[3] - v[5] * dtw) / s2) / s2
    return float(-np.sum(w * np.log(g + 1e-300)) + 0.5 * (v[6] / KARA_U1) ** 2)


def dopasuj_czas(d, idx, dodatkowe=()):
    v, f = _najlepszy(_minus_log_czasu, list(dodatkowe) + STARTY_CZASU, GRANICE_CZASU, (np.log(d["t"][idx]), d["tw"][idx] - 12.0, d["w"][idx]))
    return {"u0": float(v[0]), "u1": float(v[6]), "m1": float(v[1]), "s1": math.exp(v[2]), "m2": float(v[3]), "c2": float(v[5]), "s2": math.exp(v[4])}, [float(c) for c in v], f


def wiersz(p, pt, d, i, tryb, t_od=0.0):
    """Miary jednej sprawy; tryb: "czas_znany", "bez_czasu" albo "otwarta" (po t_od dobach bez odnalezienia)."""
    prz = D20.przegrody_r(d["przegrody"][i])
    if tryb == "czas_znany":
        F = lambda x: M.cdf(p, x, d["t"][i], d["tw"][i], d["q"][i], prz, U_MAX_MS, TW_MIN_C, ZAPAS_CZASU_DANE_DOBY)  # noqa: E731
    else:
        F = lambda x: M.cdf_bez_czasu(p, pt, x, d["tw"][i], d["q"][i], prz, U_MAX_MS, TW_MIN_C, ZAPAS_CZASU_DANE_DOBY, t_od=t_od)  # noqa: E731
    siatka = np.array(F(O.SIATKA), dtype=float)
    siatka[0] = 0.0
    return O.wiersz_sprawy(float(d["x"][i]), siatka, np.array(F(np.array(O.PROGI_SKONCZONE)), dtype=float), {q: M.kwantyl(F, q) for q in O.POZIOMY})


# ---------- zadania dla procesów roboczych ----------

_D = None


def _dane():
    global _D
    if _D is None:
        zbior = zbior_uczacy_v2()
        assert all(s["rola"] == "uczaca" for s in zbior), "strojenie wolno robić tylko na sprawach uczących"
        _D = D20.tablice(zbior)
    return _D


def zadanie_rzeki(argumenty):
    """Odłożenie jednej rzeki: parametry obu wersji dopasowane bez żadnej jej sprawy."""
    rzeka, th21, vc, th20 = argumenty
    d = _dane()
    ucz = np.arange(len(d["x"]))[d["rzeka"] != rzeka]
    return rzeka, (
        M.rozpakuj(dopasuj(d, ucz, [th21])[0]), dopasuj_czas(d, ucz, [vc])[0],
        M.M20.rozpakuj(D20.dopasuj(d, ucz, dodatkowe_starty=[np.array(th20)])[0]), D20.dopasuj_czas(d, ucz),
    )


def zadanie_sprawy(argumenty):
    """Miary jednej sprawy dla obu wersji, w trzech pytaniach; parametry dopasowane bez jej rzeki."""
    i, (p, pt, p0, pt0) = argumenty
    d = _dane()
    w = {"czas_znany": (wiersz(p, pt, d, i, "czas_znany"), D20.wiersz(p0, pt0, d, i, True)),
         "bez_czasu": (wiersz(p, pt, d, i, "bez_czasu"), D20.wiersz(p0, pt0, d, i, False))}
    for t_od in O.OTWARTE_DOBY:
        if d["t"][i] > t_od:
            w[f"{t_od:g}"] = (wiersz(p, pt, d, i, "otwarta", t_od), D20.wiersz(p0, pt0, d, i, False, True, t_od))
    return i, w


def zadanie_losowania(argumenty):
    idx, th21, vc = argumenty
    d = _dane()
    return M.rozpakuj(dopasuj(d, idx, [th21])[0]), dopasuj_czas(d, idx, [vc])[0]


def roznice(d, ktore, a, b):
    """Średnia różnica a minus b w CRPS i punktacji logarytmicznej, z 95% przedziałem z losowania całych rzek."""
    wart = {k: O.tablica(a, pole) - O.tablica(b, pole) for k, pole in (("crps_km", "crps"), ("punktacja_log_bit", "logs"))}
    prz = O.przedzialy_rzekami(wart, d["w"][ktore], d["rzeka"][ktore], ile=4000)
    return {k: [round(float(np.average(v, weights=d["w"][ktore])), 3), round(prz[k][0], 3), round(prz[k][1], 3)] for k, v in wart.items()}


def streszczenie(wiersze, wagi):
    s = O.streszczenie(wiersze, wagi)
    s["do_q25_proc"] = round(100 * float(np.average([w["pit"] <= 0.25 for w in wiersze], weights=wagi)), 1)
    return s


def main():
    d = _dane()
    n = np.arange(len(d["x"]))
    th, nll = dopasuj(d, n)
    pt, vc, nll_czasu = dopasuj_czas(d, n)
    th20 = json.load(open(plik_wyniku("parametry.json"), encoding="utf-8"))["strojenie"]["wektor"]
    rzeki = sorted(set(d["rzeka"].tolist()))
    with mp.get_context("spawn").Pool(min(8, os.cpu_count() or 1)) as pula:
        bez_rzeki = dict(pula.map(zadanie_rzeki, [(r, th.tolist(), vc, th20) for r in rzeki], chunksize=1))
        wiersze = dict(pula.map(zadanie_sprawy, [(int(i), bez_rzeki[d["rzeka"][i]]) for i in n], chunksize=1))
        losowe = pula.map(zadanie_losowania, [(idx, th.tolist(), vc) for idx in O.losowania_rzek(d["rzeka"], 500, 20261225)], chunksize=5)

    odn, odn_t = D20.wiersze_odniesien(d)
    spr = {}
    for tryb, bez_modelu in (("czas_znany", odn_t), ("bez_czasu", odn)):
        a, b = [wiersze[i][tryb][0] for i in n], [wiersze[i][tryb][1] for i in n]
        spr[tryb] = {"model_2_1": streszczenie(a, d["w"]), "model_2_0": streszczenie(b, d["w"]), "bez_modelu": O.streszczenie(bez_modelu, d["w"]),
                     "roznice_wobec_bez_modelu": roznice(d, n, a, bez_modelu), "roznice_wobec_2_0": roznice(d, n, a, b)}
    otwarte = {}
    for t_od in O.OTWARTE_DOBY:
        ktore, klucz = n[d["t"] > t_od], f"{t_od:g}"
        a, b = [wiersze[i][klucz][0] for i in ktore], [wiersze[i][klucz][1] for i in ktore]
        emp = []
        for i in ktore:                   # rozkład odległości z pozostałych rzek wśród spraw z dłuższym czasem
            u = n[(d["rzeka"] != d["rzeka"][i]) & (d["t"] > t_od)]
            emp.append(O.wiersz_sprawy(float(d["x"][i]), *O.odniesienie_empiryczne(d["x"][u], d["w"][u])))
        otwarte[klucz] = {"n_rzek": len(set(d["rzeka"][ktore].tolist())), "model_2_1": streszczenie(a, d["w"][ktore]), "model_2_0": streszczenie(b, d["w"][ktore]),
                          "bez_modelu": O.streszczenie(emp, d["w"][ktore]), "roznice_wobec_bez_modelu": roznice(d, ktore, a, emp), "roznice_wobec_2_0": roznice(d, ktore, a, b)}

    wynik = {
        "wersja": "rsar-2.1",
        "data_strojenia": DATA_STROJENIA,
        "opis": "Rozkład odległości odnalezienia w dół rzeki. Parametry dopasowane wyłącznie na sprawach uczących.",
        "stale": {
            "q0_m3s": M.M20.Q0, "x_min_km": M.M20.X_MIN_KM, "b_min_odstep_ln": M.M20.B_MIN_ODSTEP, "kappa_zero": M.KAPPA_ZERO,
            "tw_min_c": TW_MIN_C, "t_min_doby": M.T_MIN_DOBY, "u_max_ms": U_MAX_MS, "r_zapora": R_ZAPORA, "r_jaz": R_JAZ,
            "calka_czasu_n": M.CZAS_N, "calka_czasu_z_max": M.CZAS_Z_MAX, "calka_czasu_z_zapas": M.CZAS_Z_ZAPAS,
            "zapas_czasu_dane_doby": ZAPAS_CZASU_DANE_DOBY, "t_min_dane_doby": T_MIN_DANE_DOBY, "dokladnosc_zapisu": DOKLADNOSC_ZAPISU,
        },
        "parametry": {k: round(v, 6) for k, v in M.rozpakuj(th).items()},
        "czas": {k: round(v, 6) for k, v in pt.items()},
        "niepewnosc_95": {"parametry": D20.przedzialy([a for a, _ in losowe]), "czas": D20.przedzialy([b for _, b in losowe]), "metoda": "500 losowań całych rzek ze zwracaniem"},
        "strojenie": {
            "zbior": "własna próba użytkownika",
            "n_spraw": len(n), "n_rzek": len(rzeki), "suma_wag": float(d["w"].sum()),
            "zakres": {"t_doby": [float(d["t"].min()), float(d["t"].max())], "tw_c": [float(d["tw"].min()), float(d["tw"].max())], "q_m3s": [float(d["q"].min()), float(d["q"].max())]},
            "ids": d["id"],
            "minus_log_wiarygodnosc": round(nll, 4), "minus_log_wiarygodnosc_czasu": round(nll_czasu, 4), "kary": KARY_OPIS,
            "wektor": [round(float(v), 6) for v in th], "wektor_czasu": [round(v, 6) for v in vc],
        },
        "sprawdzian_na_uczacych": {
            "metoda": "odkładanie całych rzek: sprawę przewiduje model, który nie widział żadnej sprawy z jej rzeki; obie wersje na tych samych podziałach",
            "opis_roznic": "wartość ujemna = wersja 2.1 lepsza; [oszacowanie, dół 95%, góra 95%], losowanie całych rzek",
            **spr,
            "sprawa_otwarta": otwarte,
        },
    }
    with open(PLIK_PARAMETROW, "w", encoding="utf-8") as fh:
        json.dump(wynik, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("zapisano", PLIK_PARAMETROW, "sha256:", hashlib.sha256(open(PLIK_PARAMETROW, "rb").read()).hexdigest())
    print("parametry:", wynik["parametry"])
    print("czas:", wynik["czas"])
    for tryb in ("czas_znany", "bez_czasu"):
        s = spr[tryb]
        print(tryb, "| 2.1:", *[s["model_2_1"][k] for k in ("crps_km", "punktacja_log_bit", "pokrycie_50", "pokrycie_80", "pokrycie_90")], "| 2.0:", *[s["model_2_0"][k] for k in ("crps_km", "punktacja_log_bit", "pokrycie_50", "pokrycie_80", "pokrycie_90")], "| 2.1−2.0:", s["roznice_wobec_2_0"], "| 2.1−bez modelu:", s["roznice_wobec_bez_modelu"])
    for k, s in otwarte.items():
        a, b = s["model_2_1"], s["model_2_0"]
        print(f"po {k:>4} d  n={a['n']:3d} | do q25/50/75/90: 2.1 {a['do_q25_proc']}/{a['do_q50_proc']}/{a['do_q75_proc']}/{a['do_q90_proc']}  2.0 {b['do_q25_proc']}/{b['do_q50_proc']}/{b['do_q75_proc']}/{b['do_q90_proc']} | 2.1−2.0 {s['roznice_wobec_2_0']} | 2.1−bez modelu {s['roznice_wobec_bez_modelu']}")


if __name__ == "__main__":
    main()
