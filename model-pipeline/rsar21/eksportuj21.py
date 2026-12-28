#!/usr/bin/env python3
"""River-SAR 2.1: przenosi zamrożone parametry do silnika strony i zapisuje wzorzec zgodności.

Uruchomienie:  python3 eksportuj21.py

1. Wpisuje blok PARAMETRY w `dist/assets/rsar-engine-2.1.js` na podstawie `parametry21.json`.
2. Zapisuje `tests/engine-2.1-wzorzec.json`: dystrybuanty i kwantyle policzone wzorcową implementacją
   w Pythonie (`model21.py`) dla tej samej siatki warunków co w wersji 2.0. Porównuje z nimi silnik
   strony test `tests/engine-2.1.test.mjs`.

Skrypt nie czyta żadnej sprawy. Układ bloku parametrów i siatkę warunków bierze z `rsar2/eksportuj.py`.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

TU = os.path.dirname(os.path.abspath(__file__))
RSAR2 = os.path.join(os.path.dirname(TU), "rsar2")
PROJEKT = os.path.dirname(os.path.dirname(TU))
sys.path[:0] = [TU, RSAR2]
import eksportuj as E20  # noqa: E402
import model21 as M  # noqa: E402

PLIK_PARAMETROW = os.path.join(TU, "parametry21.json")
PLIK_SILNIKA = os.path.join(PROJEKT, "dist", "assets", "rsar-engine-2.1.js")
PLIK_WZORCA = os.path.join(PROJEKT, "tests", "engine-2.1-wzorzec.json")


def policz(par, c):
    p, pt, st = par["parametry"], par["czas"], par["stale"]
    prz = [(d, st["r_zapora"] if typ == "zapora" else st["r_jaz"]) for d, typ in c["przegrody"]]
    if c["t_doby"] is None:
        t_od = c["t_od"] or 0.0
        F = lambda x: M.cdf_bez_czasu(p, pt, x, c["tw_c"], c["q_m3s"], prz, st["u_max_ms"], st["tw_min_c"], c["zapas_czasu"], t_od=t_od)  # noqa: E731
        udzial = M.udzial_szerokiego_otwarte(p, pt, c["tw_c"], t_od, st["tw_min_c"])
    else:
        F = lambda x: M.cdf(p, x, c["t_doby"], c["tw_c"], c["q_m3s"], prz, st["u_max_ms"], st["tw_min_c"], c["zapas_czasu"])  # noqa: E731
        udzial = float(M.waga_szerokiego(p, c["t_doby"], c["tw_c"], st["tw_min_c"]))
    return {
        **c,
        "przegrody": [[d, typ] for d, typ in c["przegrody"]],
        "cdf": [float(v) for v in np.atleast_1d(F(np.array(E20.X_WZORCA)))],
        "kwantyle": [M.kwantyl(F, q) for q in E20.POZIOMY],
        "udzial_szerokiego": udzial,
    }


def main():
    par = json.load(open(PLIK_PARAMETROW, encoding="utf-8"))
    src = open(PLIK_SILNIKA, encoding="utf-8").read()
    a, b = src.index(E20.ZNACZNIK_START) + len(E20.ZNACZNIK_START), src.index(E20.ZNACZNIK_KONIEC)
    nowe = src[:a] + E20.blok_parametrow(par) + src[b:]
    if nowe != src:
        with open(PLIK_SILNIKA, "w", encoding="utf-8") as fh:
            fh.write(nowe)
    print("silnik strony:", "wpisano parametry" if nowe != src else "parametry bez zmian")
    wzorzec = {
        "opis": "Wartości wzorcowe z model-pipeline/rsar21/model21.py (Python). Zapisuje eksportuj21.py; nie zmieniać ręcznie.",
        "wersja": par["wersja"],
        "x_km": E20.X_WZORCA,
        "poziomy": E20.POZIOMY,
        "przypadki": [policz(par, c) for c in E20.przypadki_wzorca()],
    }
    with open(PLIK_WZORCA, "w", encoding="utf-8") as fh:
        json.dump(wzorzec, fh, ensure_ascii=False)
        fh.write("\n")
    print("wzorzec zgodności:", len(wzorzec["przypadki"]), "przypadków ->", os.path.relpath(PLIK_WZORCA, PROJEKT))


if __name__ == "__main__":
    main()
