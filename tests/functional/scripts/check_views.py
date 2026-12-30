# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Check that each pipeline wrote one View file per pattern of the view configs, and no other, and
that a file has no row only when listed in empty_views.yml.

Exits with 1 if not.

Usage: python check_views.py <study folder> <work folder of run.sh>
"""

import sys
from pathlib import Path

import polars as pl
import yaml
from view_configs import read_patterns  # type: ignore[import-not-found]

PIPELINES = ["simulator", "simulator-hybrid", "gemspy"]
VIEW_CONFIGS = "legacy/views/view-configs"


def expected_empty(study: Path, pipeline: str) -> set[str]:
    entries = yaml.safe_load((study / "empty_views.yml").read_text())
    listed = [(e["file"], e["pipeline"] if isinstance(e["pipeline"], list) else [e["pipeline"]]) for e in entries]
    return {file for file, pipelines in listed if pipeline in pipelines or "all" in pipelines}


def check(study: Path, work: Path) -> int:
    expected = {p.file_stem for p in read_patterns(study / VIEW_CONFIGS)}
    status = 0
    for pipeline in [p for p in PIPELINES if (work / p).is_dir()]:
        folder = work / pipeline / "views/output"
        written = {p.stem: p for p in folder.glob("*.parquet")}
        empty = {stem for stem, path in written.items() if pl.scan_parquet(path).select(pl.len()).collect().item() == 0}
        problems = [
            *(f"missing: {stem}" for stem in sorted(expected - written.keys())),
            *(f"not in the view configs: {stem}" for stem in sorted(written.keys() - expected)),
            *(f"no row: {stem}" for stem in sorted(empty - expected_empty(study, pipeline))),
            *(f"has rows, listed in empty_views.yml: {s}" for s in sorted(expected_empty(study, pipeline) - empty)),
        ]
        if problems:
            status = 1
            print(f"{pipeline}: View files not as expected in {folder}:\n  " + "\n  ".join(problems))
        else:
            print(f"{pipeline}: {len(written)} View files, as in the view configs ({len(empty)} without row)")
    return status


if __name__ == "__main__":
    sys.exit(check(Path(sys.argv[1]), Path(sys.argv[2])))
