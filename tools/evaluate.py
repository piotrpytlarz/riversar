"""Evaluate two versions on a separate, user-supplied test set. No source cases required."""
from pathlib import Path
import argparse
import json
import sys
import math

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "model-pipeline" / "rsar2")]
from riversar import RiverSAR, SOURCES
from dane import wczytaj
import ocena as metrics


def evaluate(model, rows, day):
    scores, weights = [], []
    for row in rows:
        obs = row["wejscia"]
        if day is not None and obs["t_doby"] <= day:
            continue
        time = {"notFoundDays": day} if day is not None else {"tDays": max(obs["t_doby"], .02)}
        cdf = model.distribution(twC=obs["tw_c"], qM3s=obs["q_m3s"], **time,
                                 timeSlackDays=model.constants["zapas_czasu_dane_doby"],
                                 barriers=[{"dKm": d, "type": t} for d, t in obs["przegrody"]])
        grid = np.asarray(cdf(metrics.SIATKA), dtype=float)
        grid[0] = 0.0
        limits = np.array(metrics.PROGI_SKONCZONE)
        quantiles = {p: model.model.kwantyl(cdf, p) for p in metrics.POZIOMY}
        scores.append(metrics.wiersz_sprawy(row["dx_km"], grid, cdf(limits), quantiles,
                                            cdf(np.nextafter(limits, -np.inf))))
        weights.append(row["waga"])
    if not scores:
        raise ValueError("No observations after the specified day")
    return metrics.streszczenie(scores, weights)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", type=Path)
    parser.add_argument("--parameters", type=Path, help="directory produced by train.py")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--day", type=float, default=1.0, help="days without recovery, default 1")
    choice.add_argument("--known", action="store_true", help="retrospective mode with known recovery time")
    args = parser.parse_args()
    if not math.isfinite(args.day) or args.day < 0:
        parser.error("--day must be finite and nonnegative")
    rows = wczytaj(args.test, "kontrolna")
    result = {"mode": "known" if args.known else "open", "day": None if args.known else args.day}
    for ver, (_, suffix) in SOURCES.items():
        path = args.parameters / f"parametry{suffix}.json" if args.parameters else None
        result[ver] = evaluate(RiverSAR(ver, path), rows, result["day"])
    print(json.dumps(result, indent=2, allow_nan=False))
