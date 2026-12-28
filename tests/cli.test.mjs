import test from "node:test";
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
const root = fileURLToPath(new URL("../", import.meta.url));
const require = createRequire(import.meta.url);
const cli = (args, input = "") => spawnSync(process.execPath, ["tools/predict.mjs", ...args],
  {cwd: root, input, encoding: "utf8"});

test("default version matches the live calculator", () => {
  const d = JSON.parse(cli(["examples/open.json"]).stdout);
  assert.equal(d.version, "rsar-2.0");
  assert.deepEqual(d.q, require("../").forecast(require("../examples/open.json")).q);
  assert.equal(d.q.q75, 12);
});

test("upstream calculations and the experimental version are explicit", () => {
  const d = JSON.parse(cli(["examples/upstream.json", "2.1", "up"]).stdout);
  assert.equal(d.version, "rsar-2.1");
  assert.ok(d.q.q95 <= d.maxUpKm);
  assert.equal(d.direction, "up");
});

test("invalid inputs and outcomes cannot enter the CLI", () => {
  const base = {qM3s: 300, twC: 12};
  for (const extra of [{tDays: 1, notFoundDays: 2}, {qM3s: 0}, {twC: null}, {dx_km: 15},
                       {barriers:[{dKm: 1, type: "lake"}]}, {barriers: [{dKm: -1, type:"jaz"}]}]) {
    const run = cli(["-"], JSON.stringify({...base, ...extra}));
    assert.equal(run.status, 1);
    assert.equal(run.stdout, "");
  }
});

test("extrapolation is flagged", () => {
  const d = JSON.parse(cli(["-"], '{"twC":-1,"qM3s":2}').stdout);
  assert.deepEqual(d.outsideTrainingRange, ["twC","qM3s"]);
});
