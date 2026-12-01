# AGENTS.md

ProteinGym2 benchmark: DVC pipelines that benchmark the model zoo, and a website. Read these before changing things:

- [README.md](README.md) – overview, datasets, running the benchmark, CI, website.
- [CONTRIBUTING.md](CONTRIBUTING.md) – submission policy, pipeline details, local CI reproduction, website development.
- [CI.md](CI.md) – how the GitHub Actions workflows and the models-pin automation work, and the tokens they need.
- [proteingym-models README](https://github.com/ProteinGym/proteingym-models#readme) – model structure, model card fields, the evedesign runner, Dockerfile.
- [docs/metric.md](docs/metric.md) – how metrics are computed and added.
- [scripts/README.md](scripts/README.md) – helper scripts and website unit tests.

## Key facts

- The model zoo is a **separate repository**,
  [proteingym-models](https://github.com/ProteinGym/proteingym-models), mounted here as a
  git submodule at `models/`, with the model folders under `models/models/`. Models are
  submitted there, never in this repository. Run
  `git submodule update --init models` after cloning.
- Models run through [evedesign](https://github.com/evedesignbio/evedesign) (read its
  `evedesign/model.py` and `evedesign/proteingym.py` for the model API and dataset
  conversion). Every model uses the same `evedesign-proteingym` console script as its
  container entrypoint; the model card's `model_class` and `hyper_parameters` select and
  configure the model. No model vendors its own runner.
- Dataset format, model cards and metrics come from
  [proteingym-base](https://github.com/ProteinGym/proteingym-base), pinned to an exact
  PyPI release in `requirements.txt` (the models pin the same one).
- Pipelines: `benchmark/{supervised,zero_shot}/dvc.yaml`, configured by `default.yaml`,
  `datasets.json` and `models.json`. Run with `dvc repro benchmark/<setting>/dvc.yaml --single-item`.
- `models.json` is **generated from the model cards** by
  `scripts/generate_models_list.py` — don't hand-edit it. A card's `name` is the model id
  and its `tags` pick the setting. The committed lists are the pipelines' demo
  (`blosum62` / `pls`), not the published set: regenerate with your own `--only` to
  benchmark what you want. CI synthesises an ephemeral list limited to the models a
  pull request touched, which is why a model submission needs no change here.
- CI is `.github/workflows/validate-model.yml`, a reusable workflow. proteingym-models
  calls it on its own pull requests (scoped to the model folders that PR changed); on
  pull requests here it validates a representative pair (`blosum62` + `pls`), and a
  `workflow_dispatch` validates the folders named in its `models` input. There is no
  full sweep: all 34 images exhaust a runner's disk and its 6-hour limit. It builds
  and prunes one model at a time, checks every card first, and reports into the job
  summary — a fork's pull request cannot be commented on.
- The `models` pin is an exact commit (a submodule cannot hold a branch).
  `.github/workflows/bump-models-pin.yml` fast-forwards it to proteingym-models' `main`,
  validates every card and opens a pull request — never a push to `main`, so the new
  zoo is validated before the website is rebuilt from it. `.gitmodules` carries
  `branch = main` for `git submodule update --remote`.
- `.github/workflows/publish-model-images.yml` publishes the built images. A
  push to `main` that moves the pin runs one job per model and pushes
  `ghcr.io/proteingym/<model-folder>:latest`, plus the content hash tag CI
  caches on; it builds only the models whose hash tag is not in the registry
  yet and retags the rest. The `org.opencontainers.image.source` label lists
  those packages under proteingym-models rather than here.
- Images are tagged `<model-folder>:latest`; the model card is baked into the image at
  `/opt/program/README.md` and predictions are written to `/opt/program/output`.
- Models must run offline: weights are downloaded at Docker build time.
- Model cards ship `device: "cpu"`: CI has no GPU. `poet` and `progen3` are the
  exceptions — both are GPU-only by construction and cannot pass CPU-only CI.

## Commands

```shell
pip install -r requirements.txt                       # Python env (DVC, proteingym-base)
git submodule update --init models                    # fetch the model zoo
python -m scripts.generate_models_list --only blosum62,pls   # rewrite the committed demo
python -m scripts.generate_models_list                       # every card, for a full run
python -m scripts.generate_models_list --validate            # parse every card, write nothing
cd models/models/<model> && uv run pytest             # model unit tests
npm install && npm run dev                            # website
npm run check && npm run lint                         # type check + lint (gated by CI)
node scripts/normalize.test.ts && node scripts/stats.test.ts   # website stats tests
```

Keep documentation in sync when changing pipelines, the runner, or the website's data sources.
