"""Public Python interface for the two reference implementations, downstream only."""
from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = {"2.0": ("rsar2", ""), "2.1": ("rsar21", "21")}
LEVELS = dict(q05=.05, q10=.10, q25=.25, med=.50, q75=.75, q90=.90, q95=.95)


def _number(x):
    return type(x) in (float, int) and math.isfinite(x)


class RiverSAR:
    """Load published parameters by default, or read a file produced by tools/train.py."""

    def __init__(self, version="2.0", parameters=None):
        if version not in SOURCES:
            raise ValueError("version: 2.0 or 2.1")
        folder, tag = SOURCES[version]
        src = ROOT / "model-pipeline" / folder
        spec = importlib.util.spec_from_file_location("rsar" + tag, src / f"model{tag}.py")
        self.model = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.model)
        filename = Path(parameters) if parameters is not None else ROOT / "parameters" / f"{version}.json"
        data = json.loads(filename.read_text(encoding="utf-8"))
        if data["wersja"] != "rsar-" + version:
            raise ValueError("Parameter version mismatch")
        self.version = version
        self.params, self.clock, self.constants = data["parametry"], data["czas"], data["stale"]

    def distribution(self, *, twC, qM3s, tDays=None, notFoundDays=None, barriers=(), timeSlackDays=0):
        """Return the downstream CDF. Input units are deg C, m³/s, days, km."""
        if not _number(twC) or not _number(qM3s) or qM3s <= 0:
            raise ValueError("Expected a finite temperature and positive discharge")
        if tDays is not None and notFoundDays is not None:
            raise ValueError("tDays and notFoundDays are mutually exclusive")
        for t in (tDays, notFoundDays, timeSlackDays):
            if t is not None and (not _number(t) or t < 0):
                raise ValueError("Time must be finite and nonnegative")
        if timeSlackDays is None:
            raise ValueError("Missing timeSlackDays")
        st = self.constants
        b = []
        for barrier in barriers:
            kind = barrier["type"]
            if kind not in ("jaz", "zapora"):
                raise ValueError("Unknown barrier")
            distance, r = barrier["dKm"], barrier.get("r", st["r_" + kind])
            if not _number(distance) or distance <= 0 or not _number(r) or not 0 <= r <= 1:
                raise ValueError("Invalid barrier")
            b.append((distance, r))
        args = (twC, qM3s, sorted(b), st["u_max_ms"], st["tw_min_c"], timeSlackDays)
        if tDays is not None:
            return lambda x: self.model.cdf(self.params, x, tDays, *args)
        return lambda x: self.model.cdf_bez_czasu(
            self.params, self.clock, x, *args, t_od=notFoundDays or 0.0)

    def forecast(self, **inputs):
        """Return the seven quantiles in km, using the same keys as JS forecast(...).q."""
        cdf = self.distribution(**inputs)
        return {key: float(self.model.kwantyl(cdf, level)) for key, level in LEVELS.items()}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--version", choices=SOURCES, default="2.0")
    parser.add_argument("--parameters", type=Path)
    args = parser.parse_args()
    model = RiverSAR(args.version, args.parameters)
    inputs = json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(model.forecast(**inputs), indent=2, allow_nan=False))
