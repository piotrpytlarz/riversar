"""Rebuild both reference tables in a temporary directory and test the JavaScript there."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import shutil

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as work:
    tmp = Path(work)
    for folder in ("model-pipeline", "dist/assets", "tests", "parameters"):
        shutil.copytree(root / folder, tmp / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for script, engine in [("rsar2/eksportuj.py", "rsar-engine.js"), ("rsar21/eksportuj21.py", "rsar-engine-2.1.js")]:
        # Temporary inputs for the original exporters. Restore only the public
        # training label embedded in the engine, never an individual case list.
        version, filename = ("2.0", "parametry.json") if engine == "rsar-engine.js" else ("2.1", "parametry21.json")
        params = json.loads((tmp / "parameters" / f"{version}.json").read_text(encoding="utf-8"))
        text = (tmp / "dist/assets" / engine).read_text(encoding="utf-8")
        block = json.JSONDecoder().raw_decode(text.split("const FROZEN = ", 1)[1])[0]
        params["strojenie"]["zbior"] = block["strojenie"]["zbior"]
        path = tmp / "model-pipeline" / Path(script).parent / filename
        path.write_text(json.dumps(params, ensure_ascii=False), encoding="utf-8")
        subprocess.run([sys.executable, "model-pipeline/" + script], cwd=tmp, check=True)
        filename = Path("dist/assets") / engine
        if (root / filename).read_bytes() != (tmp / filename).read_bytes():
            raise SystemExit(f"Engine and parameters differ: {engine}")
    for path in (root / "tests").glob("engine*.test.mjs"):
        subprocess.run(["node", "--test", "tests/" + path.name], cwd=tmp, check=True)
    print("Both engines match the Python reference calculations.")
