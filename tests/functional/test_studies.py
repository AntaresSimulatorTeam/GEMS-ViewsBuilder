# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""The three studies are a valid base for the comparison (see check_studies.py)."""

from collections.abc import Callable
from pathlib import Path

import pytest
from check_studies import (  # type: ignore[import-not-found]
    TOLERANCE_PPM,
    check_shared_files,
    unexpected_missing_models,
    weekly_cost_gap,
)

STUDY_OF = {"simulator": "legacy", "simulator-hybrid": "hybrid", "gemspy": "gems"}


@pytest.mark.simulator  # no pipeline needed; the marker runs it in the blocking CI job
def test_gvb_inputs_identical_in_the_studies(study: Path) -> None:
    """Catalogs, view configs, calendar, taxonomy and library: one copy per study, all identical."""
    assert check_shared_files(study) == 0


@pytest.mark.usefixtures("run")
def test_every_model_has_a_component(study: Path, work: Path, pipeline: str) -> None:
    _, missing = unexpected_missing_models(study, work, STUDY_OF[pipeline])
    assert not missing, f"models of the library without component: {missing}"


@pytest.mark.pipelines("simulator-hybrid", "gemspy")
@pytest.mark.usefixtures("run")
def test_same_weekly_cost_as_the_legacy_study(
    run_pipeline: Callable[[str], object], study: Path, work: Path, pipeline: str
) -> None:
    """Same problem as the legacy study: equal weekly costs with other dispatches are equivalent optima."""
    run_pipeline("simulator")
    gap = weekly_cost_gap(study, work, STUDY_OF[pipeline])
    assert gap <= TOLERANCE_PPM, f"weekly cost {gap:.1f} ppm away from the legacy study"
