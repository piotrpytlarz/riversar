import json
import sys
import subprocess
import unittest

from riversar import RiverSAR, ROOT
sys.path.insert(0, str(ROOT / "model-pipeline" / "rsar2"))
from dane import wczytaj
from tools.evaluate import evaluate


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


class TestModel(unittest.TestCase):
    def test_examples(self):
        for version in ("2.0", "2.1"):
            model = RiverSAR(version)
            for name in ("examples/open.json", "examples/known.json"):
                with self.subTest(version=version, name=name):
                    js = subprocess.check_output(["node", "tools/predict.mjs", name, version], cwd=ROOT)
                    result = model.forecast(**read(name))
                    for key, value in json.loads(js)["q"].items():
                        self.assertAlmostEqual(result[key], value, delta=value*1e-9)

    def test_rejects_bad_inputs(self):
        for extra in [dict(tDays=1,notFoundDays=1), dict(notFoundDays=-1), dict(tDays=float("nan")),
                      dict(barriers=[{"type":"jaz","dKm":0}])]:
            with self.assertRaises(ValueError):
                RiverSAR().forecast(twC=12, qM3s=300, **extra)
        with self.assertRaises(TypeError):
            RiverSAR().forecast(twC=12, qM3s=300, dx_km=1)

    def test_separation(self):
        with self.assertRaises(ValueError):
            wczytaj(ROOT / "examples/test.json", "uczaca")
        a = wczytaj(ROOT / "examples/train.json", "uczaca")
        b = wczytaj(ROOT / "examples/test.json", "kontrolna")
        for key in ["id","rzeka"]:
            self.assertTrue({r[key] for r in a}.isdisjoint({r[key] for r in b}))

    def test_strictly_later(self):
        cases = wczytaj(ROOT / "examples/test.json", "kontrolna")[:4]
        cases[2]["wejscia"]["t_doby"] = 1
        self.assertEqual(evaluate(RiverSAR(), cases, 1)["n"], 1)
        self.assertEqual(evaluate(RiverSAR(), cases, None)["n"], 4)

    def test_published_results(self):
        result = read("validation/summary.json")
        self.assertEqual(result["kontrola_20"]["n"], 109)
        self.assertEqual(result["nowe"]["n"], 148)
        for version, share in [("2.0",58.6), ("2.1",69.5)]:
            group = result["nowe"]["sprawa_otwarta"][version]["1"]
            self.assertEqual(group["n"], 106)
            self.assertEqual(group["model"]["do_q50_proc"], share)

if __name__ == "__main__":
    unittest.main()
