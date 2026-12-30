# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Check that the studies are a valid base for the comparison, on the results of run.sh:

  1. the files that each study has a copy of (catalogs, view configs, calendar, taxonomy, library) are
     identical in all the studies;
  2. each model of antares_legacy_models has at least one component in each study;
  3. the studies describe the same problem: same weekly cost (what the solver minimises) as the legacy
     study, within 100 ppm. Equal costs with different dispatches are equivalent optima. The cost of
     the must-run clusters (model `thermal_must_run`) is left out: it is constant, and absent from the
     legacy study's tables.

Exits with 1 if one of them is false.

Usage: python check_studies.py <study folder> <work folder of run.sh>
"""

import sys
from collections import Counter
from pathlib import Path

import polars as pl
import yaml

TOLERANCE_PPM = 100
LIBRARY = "antares_legacy_models.yml"
# model of the must-run clusters, whose cost is left out of the weekly cost
MUST_RUN = "thermal_must_run"
PIPELINES = {"legacy": "simulator", "hybrid": "simulator-hybrid", "gems": "gemspy"}
# Simulation Tables, in the output folder
TABLES = {
    "legacy": "simulation-tables/*peak-shaving*.parquet",
    "hybrid": "simulation-tables/*peak-shaving*.parquet",
    "gems": "simulation_table/scenario-*.parquet",
}
# Files and folders that must be the same in each study. The library and the taxonomy are those of the
# study when it needs them to run, otherwise they are with the other inputs of GVB.
SHARED = {
    name: {
        "catalogs": "views/catalogs",
        "view configs": "views/view-configs",
        "calendar": "views/calendar.csv",
        "taxonomy": taxonomy,
        "library": f"{libraries}/{LIBRARY}",
    }
    for name, taxonomy, libraries in (
        ("legacy", "views/taxonomy.yml", "views/libraries"),
        ("hybrid", "views/taxonomy.yml", "input/model-libraries"),
        ("gems", "input/taxonomy.yml", "input/model-libraries"),
    )
}
# models without a component, and why
EXPECTED = {
    ("legacy", "thermal_must_run"): "the Simulator declares must-run clusters as `thermal` (Antares_Simulator #4123)",
    ("gems", "thermal"): "replaced by `thermal_fast` (fast unit commitment)",
}


def read_shared(path: Path) -> dict[str, bytes]:
    """Content of a file, or of each file of a folder."""
    files = [p for p in path.rglob("*") if p.is_file()] if path.is_dir() else [path]
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in files if p.is_file()}


def check_shared_files(study: Path) -> int:
    status = 0
    for name in [n for n in SHARED if n != "legacy" and (study / n).is_dir()]:
        for kind, path in SHARED[name].items():
            reference, copy = study / "legacy" / SHARED["legacy"][kind], study / name / path
            expected, found = read_shared(reference), read_shared(copy)
            if not expected:
                raise FileNotFoundError(reference)
            for file in sorted(expected.keys() | found.keys()):
                if expected.get(file) != found.get(file):
                    status = 1
                    problem = "differ" if file in expected and file in found else "are not both present"
                    print(f"NOT IDENTICAL: {reference / file} and {copy / file} {problem}")
    if not status:
        print(f"{', '.join(SHARED['legacy'])}: identical in the studies")
    return status


def component_models(system_file: Path) -> dict[str, str]:
    """Component id -> model id (without the library)."""
    system = yaml.safe_load(system_file.read_text())["system"]
    return {component["id"]: component["model"].split(".")[1] for component in system["components"]}


def weekly_cost(output: Path, pattern: str, excluded: set[str]) -> pl.DataFrame:
    tables = [
        pl.scan_parquet(path).select(
            pl.col("scenario_index").cast(pl.Int64), pl.col("block").cast(pl.Int64), "component", "output", "value"
        )
        for path in output.glob(pattern)
    ]
    return (
        pl.concat(tables)
        .filter(pl.col("output").is_in(["prop_cost", "imbalance_cost"]) & ~pl.col("component").is_in(excluded))
        .group_by("scenario_index", "block")
        .agg(pl.col("value").sum().alias("cost"))
        .collect()
    )


def main(study: Path, work: Path) -> int:
    status = check_shared_files(study)
    outputs = {name: work / pipeline for name, pipeline in PIPELINES.items() if (work / pipeline).is_dir()}
    library = yaml.safe_load((study / "legacy" / SHARED["legacy"]["library"]).read_text())["library"]
    models = [model["id"] for model in library["models"]]
    must_run: dict[str, set[str]] = {}
    for name, output in outputs.items():
        system_file = study / "gems/input/system.yml" if name == "gems" else output / "views/input/system-for-views.yml"
        components = component_models(system_file)
        must_run[name] = {c for c, model in components.items() if model == MUST_RUN}
        counts = Counter(components.values())
        print(f"{name}: " + ", ".join(f"{count} {model}" for model, count in sorted(counts.items())))
        for model in models:
            if model not in counts:
                reason = EXPECTED.get((name, model))
                print(f"  no {model}: {reason or 'NOT EXPECTED'}")
                status |= reason is None
    if "legacy" in outputs:
        legacy = weekly_cost(outputs.pop("legacy"), TABLES["legacy"], must_run["legacy"])
        for name, output in outputs.items():
            costs = legacy.join(weekly_cost(output, TABLES[name], must_run[name]), on=["scenario_index", "block"])
            if costs.height != legacy.height:
                raise ValueError(f"{name}: {costs.height} weeks in common with the legacy study, not {legacy.height}")
            gaps = ((costs["cost_right"] / costs["cost"] - 1) * 1e6).abs().to_list()
            print(f"{name}: weekly cost within {max(gaps):.1f} ppm of the legacy study (limit {TOLERANCE_PPM})")
            status |= max(gaps) > TOLERANCE_PPM
    return int(status)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
