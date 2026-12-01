# Scripts

Utility scripts for the ProteinGym benchmark. Install the Python dependencies
from the repository root first:

```shell
pip install -r requirements.txt
```

## generate_models_list.py

Builds `benchmark/supervised/models.json` and `benchmark/zero_shot/models.json`
from the model cards in `models/models/`. The card is the single source of
truth: its `name` is the model id used in results, its `tags` decide the setting
(`zero-shot` or `supervised`), and the image is always `<model-folder>:latest`.

```shell
python -m scripts.generate_models_list                      # both settings, every model
python -m scripts.generate_models_list --only esm2,pls      # restrict to these folders
python -m scripts.generate_models_list --check --only a,b   # non-zero if those drifted
python -m scripts.generate_models_list --validate           # parse every card, write nothing
```

The committed lists are the demo the pipelines ship with (`blosum62` zero-shot,
`pls` supervised), not the published set: regenerate them with the `--only` you
want to benchmark. [validate-model.yml](../.github/workflows/validate-model.yml)
uses the same flag to synthesise an ephemeral list covering just the models a
pull request touched, which is why submitting a model to
[proteingym-models](https://github.com/ProteinGym/proteingym-models) needs no
change in this repository.

Requires the `models` submodule to be checked out
(`git submodule update --init models`). `scripts/test_generate_models_list.py`
covers the derivation.

## generate_datasets_list.py

Builds `benchmark/supervised/datasets.json` and
`benchmark/zero_shot/datasets.json` from `datasets/splits/*.splits.pgdata`, with
paths relative to the setting folder. Supervised gets one entry per dataset,
split and target; zero-shot gets one per dataset and target, because its scores
ignore the split. Run it from the repository root:

```shell
python scripts/generate_datasets_list.py
```

> [!NOTE]
> An unreadable archive is skipped with a `WARNING:` line on stderr and the
> lists are still written. A partial run exits zero; the run fails only when no
> dataset could be read at all, so check the warnings when a dataset goes
> missing from the benchmark matrix.

## histograms.py

`dataset_histogram(inner_zip, toml.loads(manifest_text))` — the score histograms
the website's dataset pages want in `static/histograms.json`. Nothing generates
that file yet; see [CONTRIBUTING.md](../CONTRIBUTING.md#static-website) for where
this belongs and why it is here. `scripts/test_histograms.py` covers it.

## utils.py

Typer CLI used by the DVC pipelines after metrics are calculated (see
[docs/metric.md](../docs/metric.md)):

- `aggregate` – combines the per-fold metric JSON files of one
  dataset/model/split/target into a single `*_aggregated.json` (mean and
  standard deviation per score mode).
- `generate-csv` – merges all `*_aggregated.json` files into
  `benchmark/<setting>/metrics.csv`, which is not the published
  [benchmark/metrics.csv](../benchmark/metrics.csv) the website reads.

```shell
PYTHONPATH=. python -m scripts.utils generate-csv \
  --metric-dir benchmark/zero_shot/metric \
  --output-path benchmark/zero_shot/metrics.csv \
  --setting zero_shot
```

## Website tests

`normalize.test.ts` and `stats.test.ts` test the website's statistics code in
`src/lib/`. Run them with Node:

```shell
node scripts/normalize.test.ts
node scripts/stats.test.ts
```
