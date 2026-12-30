# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""The Simulation Tables, as Antares Simulator and GemsPy write them, are what GVB expects. A change of
their format fails here, with the column and the type, before GVB runs on them."""

from pathlib import Path

import polars as pl
import pytest

from gems_views_builder.input.simulation_table import SIMULATION_TABLE_SCHEMA

# tables that GVB reads, in the output folder of a run (one stage of the Simulator, see run.sh)
TABLES = {
    "simulator": "simulation-tables/*peak-shaving*.parquet",
    "simulator-hybrid": "simulation-tables/*peak-shaving*.parquet",
    "gemspy": "simulation_table/scenario-*.parquet",
}
REQUIRED = ["block", "output", "scenario_index"]


def tables(work: Path, pipeline: str) -> list[Path]:
    paths = sorted((work / pipeline).glob(TABLES[pipeline]))
    assert paths, f"no Simulation Table {TABLES[pipeline]} in {work / pipeline}"
    return paths


@pytest.mark.usefixtures("run")
def test_columns_and_types_are_those_of_gvb(work: Path, pipeline: str, request: pytest.FixtureRequest) -> None:
    if pipeline == "gemspy":
        request.applymarker(
            pytest.mark.xfail(
                strict=True,
                reason="GemsPy 0.4.0 writes the integer columns in Int64, GVB requires UInt32. "
                "run.sh gives GVB a converted copy (convert_gemspy_tables.py). Remove this marker and the "
                "conversion when GemsPy writes UInt32.",
            )
        )
    problems = []
    for path in tables(work, pipeline):
        schema = pl.read_parquet_schema(path)
        for column, dtype in SIMULATION_TABLE_SCHEMA.items():
            if column not in schema:
                problems.append(f"{path.name}: no column {column}")
            elif schema[column] != dtype:
                problems.append(f"{path.name}: column {column} is {schema[column]}, GVB expects {dtype}")
        problems += [f"{path.name}: unknown column {c}" for c in schema if c not in SIMULATION_TABLE_SCHEMA]
    assert not problems, "Simulation Tables changed:\n" + "\n".join(problems)


@pytest.mark.usefixtures("run")
def test_required_columns_have_values(work: Path, pipeline: str) -> None:
    problems = []
    for path in tables(work, pipeline):
        nulls = pl.scan_parquet(path).select(pl.col(REQUIRED).null_count()).collect().row(0, named=True)
        problems += [f"{path.name}: {count} empty values in {column}" for column, count in nulls.items() if count]
    assert not problems, "\n".join(problems)


@pytest.mark.usefixtures("run")
def test_one_table_per_scenario(work: Path, pipeline: str) -> None:
    """Each scenario in one table only: GVB adds up the rows of several tables (e.g. several stages)."""
    scenarios = {
        path.name: set(pl.scan_parquet(path).select(pl.col("scenario_index").unique()).collect().to_series())
        for path in tables(work, pipeline)
    }
    seen: dict[int, str] = {}
    problems = []
    for name, values in scenarios.items():
        for scenario in values:
            if scenario in seen:
                problems.append(f"scenario {scenario} in {seen[scenario]} and {name}")
            seen[scenario] = name
    assert not problems, "\n".join(problems)
