# River-SAR

[Polish documentation](../README.md) · [Validation summary](../validation/summary.json) · [Maps](https://riversar.org/mapy/)

River-SAR estimates the distribution of downstream distance from water entry to eventual body recovery, conditional on cases ending in recovery. It does not estimate a person's current location, survival, detection probability or the likelihood of recovery. No quantile justifies ending a search or excluding a section of a river.

The live calculator uses **2.0**. Version **2.1** is an experimental alternative. With Node.js 22 or later, from the repository root, run

```sh
node tools/predict.mjs examples/open.json
node tools/predict.mjs examples/open.json 2.1
node --test tests/*.test.mjs
```

Use water temperature in degrees Celsius (`twC`), discharge in cubic metres per second (`qM3s`) and optional barriers with a downstream distance in kilometres (`dKm`) and type (`jaz` for a weir or `zapora` for a dam). Give either elapsed days without recovery (`notFoundDays`) or the known time to recovery (`tDays`). Omit both to integrate over all possible recovery times. Output quantiles refer to kilometres along the channel.

Both versions used 112 training cases from 33 rivers. The original 2.0 holdout contained 109 cases. In a subsequent comparison on 148 new cases, 106 remained eligible after one day without recovery. Weighted coverage up to the predicted median was 58.6% for 2.0 and 69.5% for 2.1, against a 50% target.

## Latest blind validation

A separate seven-country evaluation compared 2.0 and research candidate 2.2e in 137 new cases on 76 rivers. The primary analysis concerned 91 cases on 48 rivers with no recovery in the first day. Weighted coverage of the predicted median was 51.1% for 2.0 and 43.2% for 2.2e. The paired CRPS difference was +0.271 km (95% interval −0.351 to +1.034). The prespecified decision rule retained 2.0. The evidence includes a descriptive drop in reservoir CRPS from 2.260 to 0.720 km in only 10 cases. See the [aggregate publication](https://riversar.org/assets/data/validation.json).

## Reproducibility and privacy

This repository provides the JavaScript and Python implementations of versions 2.0 and 2.1, their inference parameters, training and scoring code, synthetic examples, protocol summaries and aggregate metrics. All calculations on synthetic examples run locally. The individual records, maps and lists of training identifiers are withheld. Public tests verify agreement with the numerical reference outputs. They cannot reconstruct a withheld evaluation from summary statistics. No software license has been assigned to this research release.
