"""Fit both versions in a new directory, without overwriting the published model."""
from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import sys
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "model-pipeline"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="training JSON with rola=uczaca")
    parser.add_argument("--run", required=True, help="new directory name under runs/")
    parser.add_argument("--full", action="store_true", help="include leave-one-river-out and 500 bootstrap fits")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run):
        parser.error("Use letters, digits, hyphens or underscores for --run")
    os.environ.update(RIVERSAR_RUN=args.run, RIVERSAR_TRAIN=str(args.data.resolve()),
                      OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    sys.path[:0] = [str(PIPE / "rsar2"), str(PIPE / "rsar21")]
    from dane import zbior_uczacy_v2
    rows = zbior_uczacy_v2()
    if len({s['wejscia']['tw_c'] for s in rows}) < 2 or sum(s['waga'] for s in rows) <= 2:
        parser.error("Time regression requires distinct temperatures and a total weight above two")
    if args.full:
        groups = {r["rzeka"] for r in rows}
        if len({r["rzeka"] for r in rows if r["wejscia"]["t_doby"] > 60}) < 2:
            parser.error("Full validation needs cases lasting over 60 days in at least two river groups")
        for group in groups:
            train = [r for r in rows if r["rzeka"] != group]
            if len({r["wejscia"]["tw_c"] for r in train}) < 2 or sum(r["waga"] for r in train) <= 2:
                parser.error("A leave-one-river-out fold lacks enough data to fit the time model")
    out = ROOT / "runs" / args.run
    if out.exists():
        parser.error("Run already exists, choose another name")
    out.mkdir(parents=True)
    if args.full:
        for path in ["rsar2/dopasuj.py", "rsar21/dopasuj21.py"]:
            subprocess.run([sys.executable, str(PIPE / path)], check=True)
        return
    import numpy as np
    import dopasuj as v20
    import dopasuj21 as v21
    data = v20.tablice(rows)
    idx = np.arange(len(rows))
    for module, name in [(v20, "parametry.json"), (v21, "parametry21.json")]:
        version = "2.0" if module is v20 else "2.1"
        ref = json.loads((ROOT / "parameters" / f"{version}.json").read_text(encoding="utf-8"))
        theta, loss = module.dopasuj(data, idx)
        clock = module.dopasuj_czas(data, idx)
        params = dict(wersja=ref["wersja"], data_strojenia=date.today().isoformat(),
                      opis="Własne dopasowanie bez walidacji i bootstrapu", stale=ref["stale"],
                      parametry=module.M.rozpakuj(theta), czas=clock if module is v20 else clock[0],
                      strojenie={"n_spraw":len(rows), "n_rzek":len(set(data["rzeka"])),
                                 "minus_log_wiarygodnosc":float(loss), "wektor":theta.tolist()})
        target = out / name
        target.write_text(json.dumps(params, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")
        print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()
