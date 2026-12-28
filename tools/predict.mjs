// Command line interface. Accept only numerical model inputs, without case metadata.
import fs from "node:fs";
import {createRequire} from "node:module";
const require = createRequire(import.meta.url);
const usage = "node tools/predict.mjs <input.json|-> [2.0|2.1] [down|up]";
const [path, version = "2.0", direction = "down", ...rest] = process.argv.slice(2);
if (path === "--help") {
  console.log(usage);
  process.exit(0);
}
function check(x) {
  const up = direction === "up";
  const bars = up ? "barriersUp" : "barriers";
  const fields = ["twC", "qM3s", "tDays", "timeSlackDays", bars, up ? "maxUpKm" : "notFoundDays"];
  if (!x || typeof x !== "object" || Object.keys(x).some(k => !fields.includes(k))) {
    throw Error("Podaj obiekt z polami modelu właściwymi dla kierunku.");
  }
  if (!Number.isFinite(x.twC) || !Number.isFinite(x.qM3s) || x.qM3s <= 0) {
    throw Error("Wymagane są temperatura twC i dodatni przepływ qM3s.");
  }
  for (const k of ["tDays", "notFoundDays", "timeSlackDays", "maxUpKm"]) {
    if (k === "tDays" && x[k] === null) continue;
    if (k in x && (!Number.isFinite(x[k]) || x[k] < 0 || (k === "maxUpKm" && x[k] === 0))) {
      throw Error("Niepoprawna wartość " + k);
    }
  }
  if (bars in x && !Array.isArray(x[bars])) throw Error("Przegrody muszą być listą.");
  for (const b of x[bars] ?? []) {
    if (!b || !Number.isFinite(b.dKm) || b.dKm <= 0 || !["jaz", "zapora"].includes(b.type) ||
        Object.keys(b).some(k => !["type", "dKm", "r"].includes(k)) ||
        ("r" in b && (!Number.isFinite(b.r) || b.r < 0 || b.r > 1))) {
      throw Error("Niepoprawna przegroda. Podaj dKm > 0, typ jaz albo zapora i opcjonalnie r od 0 do 1.");
    }
  }
}
try {
  if (!path || rest.length || !["2.0", "2.1"].includes(version) || !["down", "up"].includes(direction)) {
    throw Error(usage);
  }
  const engine = require(version === "2.0" ? "../dist/assets/rsar-engine.js" : "../dist/assets/rsar-engine-2.1.js");
  const input = JSON.parse(fs.readFileSync(path === "-" ? 0 : path, "utf8"));
  check(input);
  const d = direction === "down" ? engine.forecast(input) : engine.backward(input);
  const unseen = [];
  for (const [k, field] of [["twC", "tw_c"], ["qM3s", "q_m3s"], ["tDays", "t_doby"]]) {
    const [lo, hi] = engine.PARAMS.strojenie.zakres[field];
    if (input[k] != null && (input[k] < lo || input[k] > hi)) unseen.push(k);
  }
  if (!Object.values(d.q).every(Number.isFinite)) throw Error("Brak poprawnego wyniku liczbowego.");
  console.log(JSON.stringify({version: d.engineVersion, direction, unit: "km", input: d.input,
    q: d.q, barriers: d.barriers, wideShare: d.wideShare, outsideTrainingRange: unseen,
    ...(direction === "up" ? {maxUpKm: input.maxUpKm ?? null, beyondTop: d.beyondTop} : {})}, null, 2));
} catch (error) {
  console.error(error instanceof SyntaxError ? "Niepoprawny JSON." : error.message);
  process.exitCode = 1;
}
