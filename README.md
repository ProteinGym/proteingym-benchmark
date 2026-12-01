# ProteinGym Benchmark

This repository holds the DVC pipelines that benchmark the ProteinGym model zoo
and the website that shows model cards, datasets and results.

## Models

The model zoo lives in its own repository,
[proteingym-models](https://github.com/ProteinGym/proteingym-models), mounted
here as a git submodule at [models](models/), with the model folders under
[models/models](models/models/):

```shell
git submodule update --init models      # after cloning
```

Each model is a model card, a container recipe and pinned dependencies, run
through the shared `evedesign-proteingym` entrypoint from
[evedesign](https://github.com/evedesignbio/evedesign), which we use to
standardize model building and scoring.

A model's `README.md` (modelcard) contains:
- Metadata: a YAML front matter section at the top (name, evedesign model class, tags, hyper parameters)
- A Markdown description of the model

See the [proteingym-models README](https://github.com/ProteinGym/proteingym-models#readme)
for the full structure, and [CONTRIBUTING.md](CONTRIBUTING.md) for the
submission policy.

> [!IMPORTANT]
> Submit models to [proteingym-models](https://github.com/ProteinGym/proteingym-models),
> not here. A model submission needs no change in this repository: CI reads the
> model card to work out how to run it.

## Datasets

Datasets are `.pgdata` archives built with
[proteingym-base](https://github.com/ProteinGym/proteingym-base) (see its
[archive guide](https://github.com/ProteinGym/proteingym-base?tab=readme-ov-file#archive-data)).
The full collection is published on Hugging Face at
[ProteinGym](https://huggingface.co/datasets/ProteinGym/ProteinGym2.0).

The [datasets](datasets/) folder holds a few local archives: `original/` contains
plain datasets and `splits/` contains datasets with cross-validation splits
(`*.splits.pgdata`), which the benchmark consumes.

## Benchmark

The benchmark is defined in the [benchmark](benchmark/) folder, with two regimes:

- Supervised: [benchmark/supervised/dvc.yaml](benchmark/supervised/dvc.yaml)
- Zero-shot: [benchmark/zero_shot/dvc.yaml](benchmark/zero_shot/dvc.yaml)

Each folder has a `default.yaml` (output folders, metrics, folds),
a `datasets.json` and a `models.json`. DVC expands them into a matrix, roughly:

```python
for dataset in datasets:
    for model in models:
        for fold in folds:              # supervised only
            create_training_job()       # docker run <image> train ...
            calculate_metric()          # proteingym-base evaluate-subset / evaluate-zero-shot
        aggregate_metrics()             # scripts/utils.py aggregate

generate_metrics_csv()                  # scripts/utils.py generate-csv -> <setting>/metrics.csv
```

### Prerequisites

1. Install the Python environment (see
   [CONTRIBUTING.md](CONTRIBUTING.md#installing-the-pipeline-environment)).
2. Check out the models submodule: `git submodule update --init models`.
3. Generate `datasets.json`.
4. Generate `models.json` from the model cards.
5. Have the model Docker images locally.

Steps 3 and 4 are optional for a first run: the committed `datasets.json` and
`models.json` already hold a demo, the dummy dataset and one model per setting.

#### Generate `datasets.json`

```shell
python scripts/generate_datasets_list.py
```

This reads `datasets/splits/*.splits.pgdata` and writes `datasets.json` in both
`benchmark/supervised` and `benchmark/zero_shot`. Supervised gets one entry per
dataset, split and target; zero-shot gets one per dataset and target, since its
scores do not depend on the split. Paths are relative to the setting folder, and
an archive that cannot be read is skipped with a warning on stderr.

Narrow the matrix with `jq`, for example to one split:

```shell
jq '{datasets: [.datasets[] | select(.split == "random")]}' benchmark/supervised/datasets.json
```

#### Build a Docker model image

The pipelines run local Docker images, tagged `<model-folder>:latest`:

```shell
docker build -t pls:latest models/models/pls
```

#### Generate `models.json`

`models.json` is derived from the model cards, never hand-edited. The committed
lists are the demo the pipelines ship with (`blosum62` zero-shot, `pls`
supervised), so `dvc repro` out of the box builds two images rather than 34:

```shell
python -m scripts.generate_models_list --only blosum62,pls   # the committed demo
python -m scripts.generate_models_list --only esm2,kermut    # your own selection
python -m scripts.generate_models_list                       # every model, every setting
```

Each card's `name` becomes the model id and its `tags` (`zero-shot` /
`supervised`) decide which setting it lands in; the image is always
`<model-folder>:latest`. `--check --only <folders>` exits non-zero when those
entries have drifted from the cards, and `--validate` parses every card in the
zoo without writing anything.

### Running

With `datasets.json` and `models.json` in the setting folder and Docker running:

```shell
dvc repro benchmark/supervised/dvc.yaml --single-item
dvc repro benchmark/zero_shot/dvc.yaml --single-item
```

> [!NOTE]
> By default `dvc repro` checks every `dvc.yaml` in the repository, so a missing
> `datasets.json` or `models.json` in the other setting would raise an error.
> `--single-item` (`-s`) restricts it to the given pipeline.

> [!TIP]
> - Run part of a pipeline: `dvc repro --downstream <stage_name>`, for example
>   `dvc repro --downstream calculate_metric`.
> - Ignore the cache and rerun: `dvc repro --force`.
> - Keep going when one dataset/model pair fails: `dvc repro --keep-going`.

## CI

The [validate-model.yml](.github/workflows/validate-model.yml) workflow validates
models through the real pipelines on a small dummy dataset
([ci_datasets.json](.github/workflows/ci_datasets.json)) and writes the resulting
metrics to the job summary, also commenting on the pull request when it can (a
fork's pull request gets a read-only token, so there the summary is the report).
It runs in two situations, plus by hand:

- **a pull request in [proteingym-models](https://github.com/ProteinGym/proteingym-models)**,
  which calls it as a reusable workflow. This repository is checked out at `main`
  and the PR head is overlaid at `models/`, so only the models that PR touched
  are built and run.
- **a pull request here**, which validates a small representative pair
  (`blosum62` + `pls`, one per setting) whenever `benchmark/`, `scripts/`,
  `requirements.txt` or the `models` submodule pin changes. To validate
  other models, run the workflow by hand and name them in the `models`
  input (comma-separated folder names).

Each model is built, run and then **pruned before the next one**: a runner has
roughly 14 GB free and these images run to several GB each, so building them all
up front exhausts the disk. The job also reclaims ~30 GB of unused toolchains
first. Images are reused from the GitHub Container Registry when the model
folder's content hash is unchanged (fork PRs always build).

> [!WARNING]
> There is deliberately no "validate everything" switch. Building the whole
> zoo sequentially exceeds a GitHub runner's 6-hour job limit (several models
> take over an hour on their own), and `poet` and `progen3` are GPU-only and
> cannot pass CPU-only CI at all. A change that needs wide validation wants
> self-hosted runners, or batches named in the `models` input.

The [bump-models-pin.yml](.github/workflows/bump-models-pin.yml) workflow keeps
the `models` submodule pin in step with proteingym-models' `main`. A submodule
records an exact commit, so a merge there does not reach this repository on its
own; the workflow fast-forwards the pin, checks that every card still parses,
and opens a pull request so the bump is validated before it lands on `main` and
reaches the website. It polls daily, and proteingym-models can dispatch it on
merge for an immediate bump instead. Both opening that pull request and
dispatching it need a token — see
[CI.md](CI.md#keeping-the-models-pin-up-to-date).

> [!NOTE]
> Submitting a model requires no change in this repository. CI synthesises
> `models.json` from the model cards with
> [scripts/generate_models_list.py](scripts/generate_models_list.py), so a new
> model folder is picked up automatically. The committed `models.json` files are
> only the demo, so the bump leaves them alone.

Scores on the dummy dataset are meaningless; CI only checks that each model
builds, runs and produces a scorable prediction set.

[benchmark/metrics.csv](benchmark/metrics.csv) holds the benchmark results the
website shows. No pipeline writes it: a run reports into
`benchmark/<setting>/metrics.csv`, which is git-ignored.

[publish-model-images.yml](.github/workflows/publish-model-images.yml) publishes
those images to the GitHub Container Registry. On a push to `main` that moves
the `models` pin it builds each model on its own runner and pushes
`ghcr.io/proteingym/<model-folder>:latest`. See
[CI.md](CI.md#publishing-the-model-images).

## Website

The SvelteKit website in [src/](src/) is deployed to GitHub Pages on every push to
`main` ([deploy.yml](.github/workflows/deploy.yml)). It reads the model cards in
`models/models/*/README.md`, `benchmark/metrics.csv`, and the dataset metadata in
`static/manifests.json`, which
[sync-datasets.yml](.github/workflows/sync-datasets.yml) pulls from Hugging Face
every six hours. Dataset pages also read `static/histograms.json`, which nothing
generates yet. See [CONTRIBUTING.md](CONTRIBUTING.md#static-website) for both and
for local development.
