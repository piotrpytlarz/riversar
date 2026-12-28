#!/usr/bin/env python3
"""River-SAR 2.0: przenosi zamrożone parametry do silnika strony i zapisuje wzorzec zgodności.

Uruchomienie:  python3 eksportuj.py

1. Wpisuje blok PARAMETRY w `dist/assets/rsar-engine.js` na podstawie `parametry.json`
   (jedno źródło liczb: plik parametrów; silnik strony ma jego kopię, test pilnuje równości).
2. Zapisuje `tests/engine-wzorzec.json`: wartości dystrybuanty i kwantyli policzone wzorcową
   implementacją w Pythonie (`model.py`) dla siatki warunków. Test `tests/engine.test.mjs`
   porównuje z nimi silnik strony.

Skrypt nie czyta żadnej sprawy.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

TU = os.path.dirname(os.path.abspath(__file__))
PROJEKT = os.path.dirname(os.path.dirname(TU))
sys.path.insert(0, TU)
import model as M  # noqa: E402

PLIK_PARAMETROW = os.path.join(TU, "parametry.json")
PLIK_SILNIKA = os.path.join(PROJEKT, "dist", "assets", "rsar-engine.js")
PLIK_WZORCA = os.path.join(PROJEKT, "tests", "engine-wzorzec.json")
ZNACZNIK_START = "  /* PARAMETRY-START */\n"
ZNACZNIK_KONIEC = "  /* PARAMETRY-KONIEC */\n"

X_WZORCA = [0.02, 0.05, 0.1, 0.2, 0.33, 0.5, 1.0, 2.0, 3.5, 5.0, 10.0, 20.0, 35.0, 50.0, 80.0, 120.0, 200.0, 400.0, 1000.0]
POZIOMY = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]


def blok_parametrow(par):
    """To, czego potrzebuje silnik i tabela parametrów na stronie (bez listy spraw i bez sprawdzianu)."""
    zamrozone = {
        "wersja": par["wersja"],
        "data_strojenia": par["data_strojenia"],
        "stale": par["stale"],
        "parametry": par["parametry"],
        "czas": par["czas"],
        "niepewnosc_95": par["niepewnosc_95"],
        "strojenie": {k: par["strojenie"][k] for k in ("zbior", "n_spraw", "n_rzek", "suma_wag", "zakres")},
    }
    tekst = json.dumps(zamrozone, ensure_ascii=False, indent=2)
    tekst = "\n".join("  " + w if i else w for i, w in enumerate(tekst.split("\n")))
    return "  const FROZEN = " + tekst + ";\n"


def wpisz_do_silnika(par):
    src = open(PLIK_SILNIKA, encoding="utf-8").read()
    a, b = src.index(ZNACZNIK_START) + len(ZNACZNIK_START), src.index(ZNACZNIK_KONIEC)
    nowe = src[:a] + blok_parametrow(par) + src[b:]
    if nowe != src:
        open(PLIK_SILNIKA, "w", encoding="utf-8").write(nowe)
    return nowe != src


def przypadki_wzorca():
    """Siatka warunków: czas (także nieznany), temperatura, przepływ, przegrody, zapas czasu.

    Druga część siatki: sprawa otwarta (czas nieznany, ale wiadomo, że minęło t_od dób bez odnalezienia).
    """
    przegrody = [
        [],
        [(3.5, "jaz")],
        [(0.6, "jaz"), (12.0, "zapora"), (40.0, "jaz")],
        [(158.9, "zapora")],
    ]
    out = []
    i = 0
    for t in [None, 0.02, 0.25, 1.0, 2.0, 4.0, 10.0, 30.0, 120.0, 480.0]:
        for tw in [0.3, 4.0, 12.0, 19.2, 26.0]:
            for q in [3.0, 65.0, 300.0, 683.0, 6000.0]:
                prz = przegrody[i % len(przegrody)]
                zapas = [0.0, 1.0][(i // len(przegrody)) % 2]
                i += 1
                out.append({"t_doby": t, "t_od": None, "tw_c": tw, "q_m3s": q, "przegrody": prz, "zapas_czasu": zapas})
    for t_od in [0.004, 0.25, 0.9, 3.0, 7.0, 30.0, 400.0]:
        for tw in [0.3, 4.0, 12.0, 19.2, 26.0]:
            for q in [3.0, 65.0, 300.0, 683.0, 6000.0]:
                prz = przegrody[i % len(przegrody)]
                zapas = [0.0, 1.0][(i // len(przegrody)) % 2]
                i += 1
                out.append({"t_doby": None, "t_od": t_od, "tw_c": tw, "q_m3s": q, "przegrody": prz, "zapas_czasu": zapas})
    return out


def policz(par, c):
    p, pt, st = par["parametry"], par["czas"], par["stale"]
    prz = [(d, st["r_zapora"] if typ == "zapora" else st["r_jaz"]) for d, typ in c["przegrody"]]
    if c["t_doby"] is None and c["t_od"]:
        F = lambda x: M.cdf_bez_czasu(p, pt, x, c["tw_c"], c["q_m3s"], prz, st["u_max_ms"], st["tw_min_c"], c["zapas_czasu"], t_od=c["t_od"])  # noqa: E731
        udzial = M.udzial_szerokiego_otwarte(p, pt, c["tw_c"], c["t_od"], st["tw_min_c"])
    elif c["t_doby"] is None:
        F = lambda x: M.cdf_bez_czasu(p, pt, x, c["tw_c"], c["q_m3s"], prz, st["u_max_ms"], st["tw_min_c"], c["zapas_czasu"])  # noqa: E731
        udzial = M.udzial_szerokiego_bez_czasu(p, pt, c["tw_c"], st["tw_min_c"])
    else:
        F = lambda x: M.cdf(p, x, c["t_doby"], c["tw_c"], c["q_m3s"], prz, st["u_max_ms"], st["tw_min_c"], c["zapas_czasu"])  # noqa: E731
        udzial = float(M.waga_szerokiego(p, c["t_doby"], c["tw_c"], st["tw_min_c"]))
    return {
        **c,
        "przegrody": [[d, typ] for d, typ in c["przegrody"]],
        "cdf": [float(v) for v in np.atleast_1d(F(np.array(X_WZORCA)))],
        "kwantyle": [M.kwantyl(F, q) for q in POZIOMY],
        "udzial_szerokiego": udzial,
    }


def main():
    par = json.load(open(PLIK_PARAMETROW, encoding="utf-8"))
    zmieniono = wpisz_do_silnika(par)
    print("silnik strony:", "wpisano parametry" if zmieniono else "parametry bez zmian")
    wzorzec = {
        "opis": "Wartości wzorcowe z model-pipeline/rsar2/model.py (Python). Zapisuje eksportuj.py; nie zmieniać ręcznie.",
        "wersja": par["wersja"],
        "x_km": X_WZORCA,
        "poziomy": POZIOMY,
        "norm_cdf": [[float(u), float(M.ndtr(u))] for u in [-38.0, -12.5, -8.0, -7.2, -7.0, -5.0, -3.3, -1.0, -0.4, 0.0, 0.2, 1.7, 4.0, 7.07, 7.08, 9.0]],
        "przypadki": [policz(par, c) for c in przypadki_wzorca()],
    }
    with open(PLIK_WZORCA, "w", encoding="utf-8") as fh:
        json.dump(wzorzec, fh, ensure_ascii=False)
        fh.write("\n")
    print("wzorzec zgodności:", len(wzorzec["przypadki"]), "przypadków ->", os.path.relpath(PLIK_WZORCA, PROJEKT))


if __name__ == "__main__":
    main()
