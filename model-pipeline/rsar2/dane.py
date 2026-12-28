"""Publiczny interfejs do przygotowanych danych liczbowych River-SAR.

Plik ma jedną rolę. Funkcja treningowa odrzuca zbiory kontrolne.
Wiersz nie wymaga danych osobowych, dat, współrzędnych ani nazw rzek.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
POLA = {"id", "rzeka", "t_doby", "tw_c", "q_m3s", "dx_km", "waga", "przegrody"}


def plik_wyniku(name):
    run = os.environ.get("RIVERSAR_RUN", "local")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", run):
        raise ValueError("Niepoprawna nazwa przebiegu")
    return str(ROOT / "runs" / run / name)


def liczba(x, klucz):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError(f"{klucz} wymaga skończonej liczby")
    return float(x)


def wczytaj(path, rola):
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    if rola not in ("uczaca", "kontrolna") or obj.get("rola") != rola:
        raise ValueError(f"Wymagany osobny zbiór o roli {rola}")
    if set(obj) != {"rola", "wiersze"} or not isinstance(obj["wiersze"], list) or not obj["wiersze"]:
        raise ValueError("Podaj rolę i niepustą listę wierszy")
    out, seen = [], set()
    for i, row in enumerate(obj["wiersze"], 1):
        if not isinstance(row, dict) or set(row) != POLA:
            raise ValueError(f"Wiersz {i} wymaga pól {sorted(POLA)}")
        for key in ("id", "rzeka"):
            if not isinstance(row[key], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", row[key]):
                raise ValueError(f"Wiersz {i} wymaga krótkiego kodu w polu {key}")
        if row["id"] in seen:
            raise ValueError(f"Powtórzony identyfikator w wierszu {i}")
        seen.add(row["id"])
        t, tw, q, dx, w = [liczba(row[k], k) for k in ("t_doby","tw_c","q_m3s","dx_km","waga")]
        if t < 0 or q <= 0 or dx < 0 or w <= 0:
            raise ValueError(f"Niewłaściwa wartość czasu, przepływu, odległości lub wagi w wierszu {i}")
        bars = []
        if not isinstance(row["przegrody"], list):
            raise ValueError("Przegrody muszą być listą")
        for pair in row["przegrody"]:
            if not isinstance(pair, list) or len(pair) != 2 or pair[1] not in ("jaz","zapora"):
                raise ValueError(f"Błędna przegroda w wierszu {i}")
            distance = liczba(pair[0], "odległość przegrody")
            if distance <= 0:
                raise ValueError("Odległość od przegrody musi być dodatnia")
            bars.append((distance, pair[1]))
        out.append({"id": row["id"], "rola": rola, "rzeka": row["rzeka"], "waga": w,
                    "dx_km": max(dx, 0.05) if rola == "uczaca" else dx,
                    "wejscia": {"t_doby": t, "tw_c": tw, "q_m3s": q, "przegrody": sorted(bars)}})
    return out


def zbior_uczacy_v2():
    if "RIVERSAR_TRAIN" not in os.environ:
        raise ValueError("Użyj tools/train.py z oddzielnym plikiem uczącym")
    return wczytaj(os.environ["RIVERSAR_TRAIN"], "uczaca")
