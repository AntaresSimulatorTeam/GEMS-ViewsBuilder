# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Phase 1: the producer and GVB run without error, and GVB writes the expected View files."""

from collections.abc import Callable
from pathlib import Path

import polars as pl
import pytest
from check_views import view_file_problems  # type: ignore[import-not-found]

VIEW_COLUMNS = {
    "metric_id",
    "metric_location",
    "breakdown_properties",
    "view_date",
    "scenario_id",
    "metric_value",
    "scenario_aggregation",
    "scenario_stat",
}


def test_pipeline_runs(run_pipeline: Callable[[str], object], pipeline: str) -> None:
    """The producer, the copy of the view configs and GVB succeed (see the log on failure)."""
    run_pipeline(pipeline)


@pytest.mark.usefixtures("run")
def test_view_files(study: Path, work: Path, pipeline: str) -> None:
    """One View file per pattern of the view configs, none without row unless in empty_views.yml."""
    problems = view_file_problems(study, work, pipeline)
    assert not problems, "View files not as expected:\n" + "\n".join(problems)


@pytest.mark.xfail(
    strict=True,
    reason="GVB writes a column `maintain_order` in the View files of the patterns by year: "
    "time_aggregator.py passes maintain_order=True to select(), which makes it a column. Remove this "
    "marker when fixed.",
)
@pytest.mark.usefixtures("run")
def test_view_columns(work: Path, pipeline: str) -> None:
    problems = []
    for path in sorted((work / pipeline / "views/output").glob("*.parquet")):
        columns = set(pl.read_parquet_schema(path))
        if columns != VIEW_COLUMNS:
            missing, extra = sorted(VIEW_COLUMNS - columns), sorted(columns - VIEW_COLUMNS)
            problems.append(f"{path.name}: missing {missing}, unexpected {extra}")
    assert not problems, "\n".join(problems)
