# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Phase 2: the Views match the legacy outputs of Antares Simulator, except known_differences.yml.

The legacy outputs are those of the `simulator` run of the session, if it has run, otherwise the
committed ones (as `compare_views.py`). The details are written in `<work>/comparison/<pipeline>/`.
"""

from pathlib import Path

import pytest
from compare_views import compare_pipelines  # type: ignore[import-not-found]


@pytest.mark.usefixtures("run")
def test_views_match_legacy_outputs(study: Path, work: Path, pipeline: str) -> None:
    comparison = compare_pipelines(study, work, [pipeline])
    comparison.write(work / "comparison" / pipeline)
    report = comparison.report()
    assert not report, f"\n{report}"
