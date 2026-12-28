import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {existsSync, readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {join} from "node:path";

const root = fileURLToPath(new URL("../", import.meta.url));
const read = file => readFileSync(join(root, file));
const expected = {
  "dist/assets/rsar-engine-2.1.js": "1ae1662c675a8c526fda5a4d8ec6abacc8d3c544e102f6d20c387840ba5ec522",
  "dist/assets/rsar-engine.js": "0e9ef1a8cf955ee97e99148402f5827775b83e36ad600b8e4cecf6ce436edf52",
  "docs/kalibracja.svg": "5244c96eaf605cc716811245768f57d47f4642b5f8060df5456f51f7c756c6c5",
  "examples/generate.py": "65c487e057a36c6cd8c3b2308113ff4081fe8d72ea7e27106ce76f68cbcf1f15",
  "examples/known.json": "b3e2f397e414a665066a942fa7a55438cce588bad97c7ab74934f5b2494a0435",
  "examples/open.json": "d552ce2572da312d71db3fdf49afc4edae0fbef66284a07c6f31377560fd5558",
  "examples/test.json": "5aa1b59734c2294b5c28473d2b54fabbc53afae0c333eb268cd781504ca2fd33",
  "examples/train.json": "3ccb994a83fa0b3b57069fe6ecdafacf80d49c709901586adae6aacf903a3708",
  "examples/upstream.json": "a36b687a3dd6e0d3fa62c2926603f4e2ff908494ca45d7d702a4103574d01a76",
  "model-pipeline/rsar2/dane.py": "901dd09aab53ad8b80c1ecd56fb7de7542d843059ad7341f66a9dd26b9b86710",
  "model-pipeline/rsar2/dopasuj.py": "6ca6d98c8dd3f58478eb05a5da9ae5d0f3c33b8ecc99d4c3be454fdefde6531a",
  "model-pipeline/rsar2/eksportuj.py": "55c103875302a7cd708d48c96835c0ba2ce458bfb9cfb2cff79852286fca5582",
  "model-pipeline/rsar2/model.py": "595956c794a35119f1b0ef108bbdeb5be0d4d3a31276455f27b7887705e3278e",
  "model-pipeline/rsar2/ocena.py": "73e425f09b330d181b291132ea83b9f60fbfd7253da99bd82d4c8995e2600ac8",
  "model-pipeline/rsar21/dopasuj21.py": "27723bd3c835278fed2c41ce7fe2689d574b3e80c6ed8191e4f0e92020f852ca",
  "model-pipeline/rsar21/eksportuj21.py": "b56e2de680ac325b9651dc4336f792c6c2bc0259b5d8962cb01ed132a39c6626",
  "model-pipeline/rsar21/model21.py": "1d1e0aeb82b9a592ba5e13ed83658b0e279a32a33560bad2017f7c29ebe92f1b",
  "parameters/2.0.json": "769aa7f15a6d8b109d07da0c5d8d2eee48410e01ea695ad66cc38541b950e5a5",
  "parameters/2.1.json": "410ba69d87eb99fab8c18f5539aafa0a96138400c625c49dcb583b13fe5ab1c6",
  "tests/engine-2.1-wzorzec.json": "1736618984a92089417fa5d48966790595409891e30c4e6842102b5021252972",
  "tests/engine-wzorzec.json": "6c4ad85cb83168ac0f40d47b7de04a1190c2b209c1fc9c90228070a165d27b3d",
  "validation/summary.json": "2a6f61d183baa5905ae7f4ec0742f0379c16a09130df9d74bc6567d7cb3d889c"
};

test("Silniki, kod modelu, wzorce i wydane dane mają zatwierdzone SHA-256", () => {
  for (const [file, hash] of Object.entries(expected)) {
    assert.equal(createHash("sha256").update(read(file)).digest("hex"), hash, file);
  }
});

test("Zestawienie zawiera tylko wyniki zbiorcze", () => {
  const summary = JSON.parse(read("validation/summary.json"));
  for (const key of ["kontrola_20", "nowe"]) {
    for (const results of Object.values(summary[key].sprawa_otwarta)) {
      for (const row of Object.values(results)) assert.ok(row.n >= 10 && row.n_rzek >= 10);
    }
  }
  assert.doesNotMatch(JSON.stringify(summary), /"(?:id|ids|cases|lat|lon|entry|rec|coordinates|wiersze)"\s*:/i);
});

test("Indeks Git odpowiada wykazowi plików publicznych", () => {
  const paths = new Set(read(".gitignore").toString().split("\n")
    .filter(rule => rule.startsWith("!/") && !rule.endsWith("/")).map(rule => rule.slice(2)));
  for (const name of paths) assert.ok(existsSync(join(root, name)), name);
  if (!existsSync(join(root, ".git"))) return;
  const git = args => execFileSync("git", args, {cwd: root, encoding:"utf8"});
  for (const file of git(["ls-files","-z"]).split("\0").filter(Boolean)) {
    assert.ok(paths.has(file), "Plik spoza wykazu publikacji");
    if (expected[file]) {
      const data = execFileSync("git", ["show", ":" + file], {cwd: root, maxBuffer: 8 * 1024 * 1024});
      assert.equal(createHash("sha256").update(data).digest("hex"), expected[file], file);
    }
  }
});
