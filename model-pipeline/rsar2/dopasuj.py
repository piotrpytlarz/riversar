#!/usr/bin/env python3
"""River-SAR 2.0: strojenie parametrów WYŁĄCZNIE na sprawach uczących.

Uruchomienie z katalogu repozytorium przez python3 tools/train.py --help

Skrypt nie ma dostępu do wyników spraw kontrolnych: korzysta z `dane.zbior_uczacy_v2()`,
które oddaje tylko sprawy uczące. Co robi:

1. Dopasowuje 10 parametrów rozkładu metodą największej wiarygodności (z bardzo słabymi
   karami, które tylko chronią optymalizator przed zdegenerowanymi rozwiązaniami).
2. Dopasowuje rozkład czasu do odnalezienia (potrzebny tylko wtedy, gdy czas nie jest znany).
3. Liczy sprawdzian z odkładaniem całych rzek (każda sprawa jest przewidywana przez model,
   który nie widział żadnej sprawy z jej rzeki) i zapisuje go w pliku parametrów. Sprawdzian
   obejmuje trzy pytania: czas odnalezienia znany, czas nieznany (dzień wejścia) i sprawa
   otwarta po t dobach (ciała dotąd nie odnaleziono; oceniane są sprawy z dłuższym czasem).
4. Losuje całe rzeki 500 razy, żeby podać niepewność każdego parametru.

Skuteczność przegród (`r_zapora`, `r_jaz`) i ograniczenie `u_max` nie są tu dopasowywane:
wybrano je na tych samych sprawach uczących z krótkiej siatki wartości (opis w PROTOKOL.md)
i wpisano niżej jako stałe.
"""
from __future__ import annotations

from datetime import date

import hashlib
import json
import math
import os
import sys

import numpy as np
from scipy.optimize import minimize

TU = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TU)
import model as M  # noqa: E402
import ocena as O  # noqa: E402
from dane import zbior_uczacy_v2, plik_wyniku  # noqa: E402

PLIK_PARAMETROW = plik_wyniku("parametry.json")

# Stałe wybrane na sprawach uczących poza optymalizatorem (siatka wartości, PROTOKOL.md pkt 4)
DATA_ZAMROZENIA = date.today().isoformat()
R_ZAPORA = 0.85
R_JAZ = 0.15
U_MAX_MS = 2.0               # ograniczenie fizyczne: górna granica prędkości wody
TW_MIN_C = 1.0               # woda zimniejsza niż 1 °C liczona jak 1 °C
# Zapas w ograniczeniu fizycznym: czas zapisany w sprawie bywa zaokrąglony do doby. Ten sam zapas
# obowiązuje, gdy czas jest uśredniany (czas nieznany, sprawa otwarta): bez niego sprawdzian na sprawach
# uczących wypadał nieco gorzej (CRPS 11,21 wobec 11,14 km), bo dopasowany rozkład czasu ma za ciężki
# lewy ogon i ograniczenie ucinało odnalezienia, które w danych są.
ZAPAS_CZASU_DANE_DOBY = 1.0
T_MIN_DANE_DOBY = 0.02       # najkrótszy czas w zbiorze liczony jak pół godziny

STARTY = [
    [math.log(0.2), math.log(0.7), -2.0, 3.0, math.log(18.0), math.log(0.3), math.log(0.3), math.log(5.2), 0.4, math.log(0.6)],
    [math.log(0.2), math.log(0.7), -1.5, 3.0, math.log(25.0), math.log(0.4), math.log(0.5), math.log(4.5), 0.2, math.log(0.8)],
    [math.log(0.15), math.log(0.6), -2.5, 4.0, math.log(14.0), math.log(0.2), math.log(0.2), math.log(6.0), 0.8, math.log(0.4)],
]
GRANICE = [
    (-4, 1), (math.log(0.25), math.log(2.5)), (-6, 3), (-3, 8), (math.log(2.0), math.log(200.0)), (math.log(0.1), math.log(2.0)),
    (-3.0, 1.5), (math.log(1.0), math.log(9.0)), (-1.0, 3.0), (math.log(0.15), math.log(2.0)),
]
KARY_OPIS = (
    "0,5·((ln σL − ln 0,8)/1,5)² + 0,5·(β/2)² + 0,5·((ln s − ln 0,4)/1,5)² + 0,5·(logit w0/4)² + 0,5·(logit w1/4)²"
)


def tablice(zbior):
    return {
        "id": [s["id"] for s in zbior],
        "x": np.array([s["dx_km"] for s in zbior]),
        "t": np.maximum(np.array([s["wejscia"]["t_doby"] for s in zbior]), T_MIN_DANE_DOBY),
        "tw": np.array([s["wejscia"]["tw_c"] for s in zbior]),
        "q": np.array([s["wejscia"]["q_m3s"] for s in zbior]),
        "w": np.array([s["waga"] for s in zbior]),
        "rzeka": np.array([s["rzeka"] for s in zbior]),
        "przegrody": [s["wejscia"]["przegrody"] for s in zbior],
    }


def minus_log_wiarygodnosc(th, d, idx):
    p = M.rozpakuj(th)
    g = M.gestosc_ln(p, d["x"][idx], d["t"][idx], d["tw"][idx], d["q"][idx], TW_MIN_C)
    kara = (
        0.5 * ((th[1] - math.log(0.8)) / 1.5) ** 2 + 0.5 * (th[8] / 2.0) ** 2 + 0.5 * ((th[5] - math.log(0.4)) / 1.5) ** 2
        + 0.5 * (th[2] / 4.0) ** 2 + 0.5 * (th[3] / 4.0) ** 2
    )
    return float(-np.sum(d["w"][idx] * np.log(g + 1e-300)) + kara)


def dopasuj(d, idx, dodatkowe_starty=()):
    najlepszy = None
    for s0 in list(dodatkowe_starty) + STARTY:
        r = minimize(minus_log_wiarygodnosc, np.array(s0, dtype=float), args=(d, idx), method="L-BFGS-B", bounds=GRANICE, options={"maxiter": 800})
        if najlepszy is None or r.fun < najlepszy.fun:
            najlepszy = r
    return najlepszy.x, float(najlepszy.fun)


def dopasuj_czas(d, idx):
    """ln t ~ N(a0 + a1·(Tw − 12), sT), ważone najmniejsze kwadraty."""
    X = np.column_stack([np.ones(len(idx)), d["tw"][idx] - 12.0])
    y = np.log(d["t"][idx])
    W = d["w"][idx]
    wsp = np.linalg.solve((X * W[:, None]).T @ X, (X * W[:, None]).T @ y)
    reszty = y - X @ wsp
    return {"a0": float(wsp[0]), "a1": float(wsp[1]), "sT": float(math.sqrt(np.sum(W * reszty ** 2) / (W.sum() - 2)))}


def przegrody_r(lista):
    return [(dkm, R_ZAPORA if typ == "zapora" else R_JAZ) for dkm, typ in lista]


def funkcja_cdf(p, pt, d, i, czas_znany=True, z_przegrodami=True, t_od=0.0):
    """Dystrybuanta sprawy i jako funkcja x (skalar albo wektor).

    czas_znany=False: średnia po rozkładzie czasu; t_od > 0 oznacza sprawę otwartą po t_od dobach.
    """
    prz = przegrody_r(d["przegrody"][i]) if z_przegrodami else None
    if czas_znany:
        return lambda x: M.cdf(p, x, d["t"][i], d["tw"][i], d["q"][i], prz, U_MAX_MS, TW_MIN_C, ZAPAS_CZASU_DANE_DOBY)
    return lambda x: M.cdf_bez_czasu(p, pt, x, d["tw"][i], d["q"][i], prz, U_MAX_MS, TW_MIN_C, ZAPAS_CZASU_DANE_DOBY, t_od=t_od)


def wiersz(p, pt, d, i, czas_znany=True, z_przegrodami=True, t_od=0.0):
    F = funkcja_cdf(p, pt, d, i, czas_znany, z_przegrodami, t_od)
    f_siatka = np.array(F(O.SIATKA), dtype=float)
    f_siatka[0] = 0.0
    f_progi = np.array(F(np.array(O.PROGI_SKONCZONE)), dtype=float)
    kw = {q: M.kwantyl(F, q) for q in O.POZIOMY}
    return O.wiersz_sprawy(float(d["x"][i]), f_siatka, f_progi, kw)


def dopasowania_rzekami(d, th_pelne):
    """Każda rzeka po kolei odkładana w całości: parametry dopasowane bez niej i indeksy spraw, na których je dopasowano."""
    wszystkie = np.arange(len(d["x"]))
    out = {}
    for r in sorted(set(d["rzeka"].tolist())):
        ucz = wszystkie[d["rzeka"] != r]
        th, _ = dopasuj(d, ucz, dodatkowe_starty=[th_pelne])
        out[r] = (M.rozpakuj(th), dopasuj_czas(d, ucz), ucz)
    return out


def sprawdzian_rzekami(d, dopasowania, czas_znany=True, z_przegrodami=True):
    """Zwraca wiersze miar w kolejności spraw; każdą sprawę przewiduje model dopasowany bez jej rzeki."""
    wiersze = []
    for i in range(len(d["x"])):
        p, pt, _ = dopasowania[d["rzeka"][i]]
        wiersze.append(wiersz(p, pt, d, i, czas_znany, z_przegrodami))
    return wiersze


def sprawdzian_otwarte(d, dopasowania):
    """Sprawa otwarta po t dobach: oceniane są sprawy, w których ciało odnaleziono później niż po t dobach.

    Prognoza nie korzysta z czasu odnalezienia sprawy (uśrednia po czasach dłuższych niż t).
    Punkt odniesienia: rozkład odległości z pozostałych rzek wśród spraw z czasem dłuższym niż t.
    """
    out = {}
    for t_od in O.OTWARTE_DOBY:
        ktore = np.where(d["t"] > t_od)[0]
        w_model, w_emp, emp_rzeki = [], [], {}
        for i in ktore:
            p, pt, ucz = dopasowania[d["rzeka"][i]]
            w_model.append(wiersz(p, pt, d, i, czas_znany=False, z_przegrodami=True, t_od=t_od))
            if d["rzeka"][i] not in emp_rzeki:
                u = ucz[d["t"][ucz] > t_od]
                emp_rzeki[d["rzeka"][i]] = O.odniesienie_empiryczne(d["x"][u], d["w"][u])
            w_emp.append(O.wiersz_sprawy(float(d["x"][i]), *emp_rzeki[d["rzeka"][i]]))
        out[f"{t_od:g}"] = {
            "n_rzek": len(set(d["rzeka"][ktore].tolist())),
            "model": O.streszczenie(w_model, d["w"][ktore]),
            "bez_modelu": O.streszczenie(w_emp, d["w"][ktore]),
        }
    return out


def wiersze_odniesien(d):
    """Te same foldy co w sprawdzianie modelu: rozkład empiryczny odległości z pozostałych rzek.

    Zwraca dwie listy wierszy miar: dla jednego rozkładu wszystkich spraw oraz dla punktu odniesienia
    znającego czas (dwa rozkłady według sumy stopniodób, `ocena.odniesienie_z_czasem`).
    """
    n = len(d["x"])
    jeden, dwa = [None] * n, [None] * n
    wszystkie = np.arange(n)
    add = d["t"] * np.maximum(d["tw"], TW_MIN_C)
    for r in sorted(set(d["rzeka"].tolist())):
        test = wszystkie[d["rzeka"] == r]
        ucz = wszystkie[d["rzeka"] != r]
        emp = O.odniesienie_empiryczne(d["x"][ucz], d["w"][ucz])
        emp_t = O.odniesienie_z_czasem(d["x"][ucz], d["w"][ucz], add[ucz])
        for i in test:
            jeden[i] = O.wiersz_sprawy(float(d["x"][i]), *emp)
            dwa[i] = O.wiersz_sprawy(float(d["x"][i]), *emp_t[bool(add[i] > O.PROG_ADD_ODNIESIENIA)])
    return jeden, dwa


def roznice_z_przedzialami(d, pary):
    """pary: nazwa -> (wiersze modelu, wiersze punktu odniesienia). Różnice model minus punkt odniesienia
    w CRPS i punktacji logarytmicznej, z 95% przedziałami z losowania całych rzek."""
    T = O.tablica
    wart = {}
    for nazwa, (m, e) in pary.items():
        wart[nazwa + "|crps_km"] = T(m, "crps") - T(e, "crps")
        wart[nazwa + "|punktacja_log_bit"] = T(m, "logs") - T(e, "logs")
    prz = O.przedzialy_rzekami(wart, d["w"], d["rzeka"])
    out = {}
    for k, v in wart.items():
        nazwa, miara = k.split("|")
        out.setdefault(nazwa, {})[miara] = [round(float(np.average(v, weights=d["w"])), 3), round(prz[k][0], 3), round(prz[k][1], 3)]
    return out


def losowanie_rzek(d, th_pelne, ile=500, ziarno=20261224):
    par, czas = [], []
    for idx in O.losowania_rzek(d["rzeka"], ile, ziarno):
        th, _ = dopasuj(d, idx, dodatkowe_starty=[th_pelne])
        par.append(M.rozpakuj(th))
        czas.append(dopasuj_czas(d, idx))
    return par, czas


def przedzialy(lista_slownikow):
    out = {}
    for k in lista_slownikow[0]:
        v = np.array([s[k] for s in lista_slownikow])
        out[k] = [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
    return out


def skrot_pliku(sciezka):
    return hashlib.sha256(open(sciezka, "rb").read()).hexdigest()


def main():
    zbior = zbior_uczacy_v2()
    assert all(s["rola"] == "uczaca" for s in zbior), "strojenie wolno robić tylko na sprawach uczących"
    d = tablice(zbior)
    wszystkie = np.arange(len(zbior))

    th, nll = dopasuj(d, wszystkie)
    p = M.rozpakuj(th)
    pt = dopasuj_czas(d, wszystkie)

    bez_rzeki = dopasowania_rzekami(d, th)
    spr = {
        "czas_znany": sprawdzian_rzekami(d, bez_rzeki, True, True),
        "bez_czasu": sprawdzian_rzekami(d, bez_rzeki, False, True),
        "czas_znany_bez_przegrod": sprawdzian_rzekami(d, bez_rzeki, True, False),
    }
    otwarte = sprawdzian_otwarte(d, bez_rzeki)
    odn, odn_t = wiersze_odniesien(d)
    roznice = roznice_z_przedzialami(d, {
        "czas_znany_wobec_rozkladu_z_czasem": (spr["czas_znany"], odn_t),
        "czas_znany_wobec_rozkladu": (spr["czas_znany"], odn),
        "bez_czasu_wobec_rozkladu": (spr["bez_czasu"], odn),
    })
    par_los, czas_los = losowanie_rzek(d, th)

    wynik = {
        "wersja": "rsar-2.0",
        "data_strojenia": DATA_ZAMROZENIA,
        "opis": "Rozkład odległości odnalezienia w dół rzeki. Parametry dopasowane wyłącznie na sprawach uczących.",
        "stale": {
            "q0_m3s": M.Q0,
            "x_min_km": M.X_MIN_KM,
            "b_min_odstep_ln": M.B_MIN_ODSTEP,
            "tw_min_c": TW_MIN_C,
            "t_min_doby": M.T_MIN_DOBY,
            "u_max_ms": U_MAX_MS,
            "r_zapora": R_ZAPORA,
            "r_jaz": R_JAZ,
            "calka_czasu_n": M.CZAS_N,
            "calka_czasu_z_max": M.CZAS_Z_MAX,
            "calka_czasu_z_zapas": M.CZAS_Z_ZAPAS,
            "zapas_czasu_dane_doby": ZAPAS_CZASU_DANE_DOBY,
            "t_min_dane_doby": T_MIN_DANE_DOBY,
        },
        "parametry": {k: round(v, 6) for k, v in p.items()},
        "czas": {k: round(v, 6) for k, v in pt.items()},
        "niepewnosc_95": {"parametry": przedzialy(par_los), "czas": przedzialy(czas_los), "metoda": "500 losowań całych rzek ze zwracaniem"},
        "strojenie": {
            "zbior": "własna próba użytkownika",
            "n_spraw": len(zbior),
            "n_rzek": len(set(d["rzeka"].tolist())),
            "suma_wag": float(d["w"].sum()),
            # zakres warunków w sprawach uczących: poza nim model liczy bez oparcia w danych
            "zakres": {
                "t_doby": [float(d["t"].min()), float(d["t"].max())],
                "tw_c": [float(d["tw"].min()), float(d["tw"].max())],
                "q_m3s": [float(d["q"].min()), float(d["q"].max())],
            },
            "ids": d["id"],
            "minus_log_wiarygodnosc": round(nll, 4),
            "kary": KARY_OPIS,
            "wektor": [round(float(v), 6) for v in th],
        },
        "sprawdzian_na_uczacych": {
            "metoda": "odkładanie całych rzek: sprawę przewiduje model, który nie widział żadnej sprawy z jej rzeki",
            **{k: O.streszczenie(v, d["w"]) for k, v in spr.items()},
            "bez_modelu": {
                "rozklad_empiryczny": O.streszczenie(odn, d["w"]),
                "rozklad_empiryczny_z_czasem": {"prog_add": O.PROG_ADD_ODNIESIENIA, **O.streszczenie(odn_t, d["w"])},
                "regula_0_km": {"crps_km": round(float(np.average(d["x"], weights=d["w"])), 3)},
            },
            "roznice_95": {
                "opis": "model minus punkt odniesienia; wartość ujemna = model lepszy; [oszacowanie, dół 95%, góra 95%], losowanie całych rzek",
                **roznice,
            },
            "sprawa_otwarta": {
                "opis": "klucz = liczba dób bez odnalezienia; oceniane sprawy z dłuższym czasem odnalezienia; "
                        "bez_modelu = rozkład odległości z pozostałych rzek wśród spraw z dłuższym czasem",
                **otwarte,
            },
        },
    }
    with open(PLIK_PARAMETROW, "w", encoding="utf-8") as fh:
        json.dump(wynik, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("zapisano", PLIK_PARAMETROW, "sha256:", skrot_pliku(PLIK_PARAMETROW))
    print("parametry:", wynik["parametry"])
    print("czas:", wynik["czas"])
    for k in spr:
        print(f"sprawdzian ({k}):", wynik["sprawdzian_na_uczacych"][k])
    print("bez modelu:", wynik["sprawdzian_na_uczacych"]["bez_modelu"])
    print("różnice:", wynik["sprawdzian_na_uczacych"]["roznice_95"])
    for k, v in otwarte.items():
        m, e = v["model"], v["bez_modelu"]
        print(f"sprawa otwarta po {k} d: n={m['n']} | model CRPS {m['crps_km']} log {m['punktacja_log_bit']} do q50/q75/q90 {m['do_q50_proc']}/{m['do_q75_proc']}/{m['do_q90_proc']}"
              f" | bez modelu CRPS {e['crps_km']} log {e['punktacja_log_bit']}")


if __name__ == "__main__":
    main()
