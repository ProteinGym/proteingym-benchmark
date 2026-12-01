"""Checks the model card -> models.json derivation."""

import json
import subprocess
import sys

import pytest

from scripts.generate_models_list import REPO_ROOT, ModelCardError, collect, main

CARD = "---\nname: {name}\ntags: {tags}\n{extra}---\n\nbody\n"


def card(tmp_path, folder, name, tags, extra=""):
    (tmp_path / folder).mkdir()
    (tmp_path / folder / "README.md").write_text(
        CARD.format(name=name, tags=tags, extra=extra)
    )


def test_tags_pick_the_setting_and_the_id_comes_from_the_card(tmp_path):
    # huggingface-regressor really is named ritaregressor, so folder != id
    card(tmp_path, "blosum62", "blosum62", '["zero-shot"]')
    card(tmp_path, "huggingface-regressor", "ritaregressor", '["supervised"]')

    lists = collect(None, tmp_path)

    assert lists["zero_shot"] == [{"name": "blosum62", "image": "blosum62:latest"}]
    assert lists["supervised"] == [
        {"name": "ritaregressor", "image": "huggingface-regressor:latest"}
    ]


def test_only_restricts_the_list(tmp_path):
    card(tmp_path, "a", "a", '["zero-shot"]')
    card(tmp_path, "b", "b", '["zero-shot"]')

    assert collect({"a"}, tmp_path)["zero_shot"] == [{"name": "a", "image": "a:latest"}]


def test_only_rejects_a_folder_with_no_card(tmp_path):
    # guards CI against a changed-files list that is not a model folder
    card(tmp_path, "a", "a", '["zero-shot"]')

    with pytest.raises(
        ModelCardError, match=r"--only names folders with no model card: \['docs'\]"
    ):
        collect({"docs"}, tmp_path)


def test_a_card_with_no_setting_tag_fails_loudly(tmp_path):
    card(tmp_path, "x", "x", '["embeddable"]')

    with pytest.raises(ModelCardError, match="no 'zero-shot' or 'supervised' tag"):
        collect(None, tmp_path)


def test_a_card_with_no_name_fails_loudly(tmp_path):
    # the id is ModelCard's required field; it reports the omission for us
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "README.md").write_text('---\ntags: ["zero-shot"]\n---\n\nbody\n')

    with pytest.raises(ModelCardError, match="invalid model card"):
        collect(None, tmp_path)


def test_two_cards_may_not_share_a_name(tmp_path):
    # otherwise one silently shadows the other in results
    card(tmp_path, "a", "clash", '["zero-shot"]')
    card(tmp_path, "b", "clash", '["supervised"]')

    with pytest.raises(ModelCardError, match="name 'clash' is already used by"):
        collect(None, tmp_path)


def test_an_unchecked_out_submodule_fails_loudly(tmp_path):
    with pytest.raises(ModelCardError, match="no model cards under"):
        collect(None, tmp_path)


def test_the_committed_demo_is_one_model_per_setting():
    # the default `dvc repro` has to run on a laptop, not pull all 34 images
    for setting, expected in (("zero_shot", "blosum62"), ("supervised", "pls")):
        path = REPO_ROOT / "benchmark" / setting / "models.json"
        models = json.loads(path.read_text())["models"]
        assert [m["image"] for m in models] == [f"{expected}:latest"], models


def test_only_cannot_see_a_clash_in_a_folder_it_skips(tmp_path):
    # why CI runs --validate too: --only never reads the other cards
    card(tmp_path, "a", "a", '["zero-shot"]')
    card(tmp_path, "b", "clash", '["zero-shot"]')
    card(tmp_path, "c", "clash", '["zero-shot"]')

    assert collect({"a"}, tmp_path)["zero_shot"] == [{"name": "a", "image": "a:latest"}]

    with pytest.raises(ModelCardError, match="name 'clash' is already used by"):
        collect(None, tmp_path)


def test_validate_cannot_be_combined_with_only(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["generate_models_list", "--validate", "--only", "a"]
    )

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == 2  # argparse usage error


def test_a_card_may_omit_family(tmp_path):
    card(tmp_path, "a", "a", '["zero-shot"]')

    assert collect(None, tmp_path)["zero_shot"] == [{"name": "a", "image": "a:latest"}]


def test_an_unknown_family_is_rejected(tmp_path):
    # a typo would otherwise only show up as a grey dot on the leaderboard
    card(tmp_path, "a", "a", '["zero-shot"]', extra="family: plm\n")

    with pytest.raises(ModelCardError, match="family 'plm' is not one of"):
        collect(None, tmp_path)


def test_a_known_family_is_accepted(tmp_path):
    card(tmp_path, "a", "a", '["zero-shot"]', extra="family: pLM\n")

    assert collect(None, tmp_path)["zero_shot"] == [{"name": "a", "image": "a:latest"}]


def test_metrics_csv_carries_the_columns_the_website_filters_on():
    # a rename on one side only empties the leaderboard instead of erroring
    header = (REPO_ROOT / "benchmark" / "metrics.csv").read_text().splitlines()[0]
    columns = header.lstrip("\ufeff").split(",")
    assert {"setting", "model", "dataset", "split"} <= set(columns), columns


def _datasets(setting):
    path = REPO_ROOT / "benchmark" / setting / "datasets.json"
    return json.loads(path.read_text())["datasets"], path.parent


@pytest.mark.parametrize("setting", ["supervised", "zero_shot"])
def test_committed_dataset_paths_resolve_from_the_setting_folder(setting):
    # an absolute path here runs on the author's machine and nowhere else
    datasets, setting_dir = _datasets(setting)
    assert datasets
    for entry in datasets:
        name = entry["input_filename"]
        assert not name.startswith("/"), name
        assert (setting_dir / name).resolve().exists(), name


def test_zero_shot_scores_each_dataset_target_once():
    # the split is ignored zero-shot, so a split dimension is three identical runs
    datasets, _ = _datasets("zero_shot")
    keys = [(entry["name"], entry["target"]) for entry in datasets]
    assert len(keys) == len(set(keys)), keys


@pytest.mark.parametrize("setting", ["supervised", "zero_shot"])
def test_the_lockfile_is_not_git_ignored(setting):
    # dvc.lock is dvc's own, but dvc refuses a git-ignored one even before
    # creating it (dvc/dvcfile.py, Lockfile._load), so `dvc repro` would fail
    path = f"benchmark/{setting}/dvc.lock"
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", path], cwd=REPO_ROOT, check=False
    )
    assert ignored.returncode == 1, f"{path} is git-ignored; dvc repro cannot run"
