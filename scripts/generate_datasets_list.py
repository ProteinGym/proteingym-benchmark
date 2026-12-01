"""Derive `benchmark/<setting>/datasets.json` from `datasets/splits/*.splits.pgdata`.

Run from the repository root. Paths are written relative to the setting folder,
which is where DVC resolves them.
"""

import json
import re
import sys
from pathlib import Path

from proteingym.base import Subsets

BINARIZED = re.compile(r"(?<![a-z])bin(?![a-z])", re.I)

datasets_splits_dir = Path("datasets/splits")

splits_files = (
    sorted(datasets_splits_dir.glob("*.splits.pgdata"))
    if datasets_splits_dir.exists()
    else []
)

all_datasets = []
# dataset -> the one split zero-shot scores it on
representative: dict[str, str] = {}
unreadable = []

for splits_file in splits_files:
    base_name = splits_file.stem.replace(".splits", "")

    try:
        subsets = Subsets.from_path(splits_file)
    except Exception as exc:
        print(f"  {base_name}: unreadable, skipping ({type(exc).__name__})", file=sys.stderr)
        unreadable.append(base_name)
        continue

    splits = list(subsets.slices.keys())
    if not splits:
        print(f"  {base_name}: no splits, skipping", file=sys.stderr)
        unreadable.append(base_name)
        continue

    representative[base_name] = "random" if "random" in splits else splits[0]

    n_targets = 0
    for split in splits:
        dataset = subsets[split].dataset
        declared = [target.name for target in dataset.assay_targets]
        targets = [t for t in declared if not BINARIZED.search(t)]
        if not targets:
            raise SystemExit(f"{base_name}/{split}: no target left of {declared}")
        skipped = [t for t in declared if t not in targets]
        if skipped:
            print(f"  {base_name}/{split}: skipping binarized {skipped}")

        n_targets += len(targets)
        for target in targets:
            all_datasets.append(
                {
                    "name": base_name,
                    "input_filename": f"../../{splits_file.as_posix()}",
                    "split": split,
                    "target": target,
                }
            )

    print(f"Processed {base_name}: {len(splits)} splits, {n_targets} targets")

zero_shot_datasets = [
    entry for entry in all_datasets if entry["split"] == representative[entry["name"]]
]

for setting, datasets in (
    ("supervised", all_datasets),
    ("zero_shot", zero_shot_datasets),
):
    path = Path("benchmark") / setting / "datasets.json"
    path.write_text(json.dumps({"datasets": datasets}, indent=2) + "\n")
    print(f"wrote {path} ({len(datasets)} entries)")

if unreadable:
    message = f"skipped {len(unreadable)} unreadable dataset(s): {unreadable}"
    if all_datasets:
        print(f"WARNING: {message}", file=sys.stderr)
    else:
        raise SystemExit(message)
