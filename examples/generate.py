"""Tworzy fikcyjne liczby do sprawdzania kodu. Bez odczytu materiałów źródłowych."""
import json
from pathlib import Path
from random import Random


def sample(role, seed, rivers):
    rng = Random(seed)
    rows = []
    for group in range(rivers):
        for j, t in enumerate((0.08, 0.2, 0.6, 1.5, 2.5, 4, 6, 9, 15, 25, 45, 70, 95)):
            q = round((50 + group * 120) * rng.uniform(.7, 1.4), 2)
            tw = round(rng.uniform(3, 22), 2)
            t = round(t * rng.uniform(.92, 1.08), 3)
            x = rng.lognormvariate(-1.75 if t * tw < 15 else 1.45, 1.4)
            bars = [[7.5, "jaz"], [36, "zapora"]] if group % 3 == 1 else []
            rows.append(dict(id=f"S{seed}_{group:02}_{j:02}", rzeka=f"R{seed}_{group:02}",
                             waga=1, t_doby=t, tw_c=tw, q_m3s=q,
                             dx_km=round(max(.05, min(x, 100)), 3), przegrody=bars))
    return {"rola": role, "wiersze": rows}


if __name__ == "__main__":
    for name, args in [("train", ("uczaca", 11, 8)), ("test", ("kontrolna", 22, 3))]:
        Path(__file__).with_name(name + ".json").write_text(
            json.dumps(sample(*args), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
