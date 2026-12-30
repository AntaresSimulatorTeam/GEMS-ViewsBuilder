# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Patterns of the view configs of a study: the View files that GVB must write."""

from dataclasses import dataclass
from pathlib import Path

import yaml

GRANULARITIES = {"hour": "hourly", "day": "daily", "week": "weekly", "month": "monthly", "year": "annual"}


@dataclass(frozen=True)
class Pattern:
    view: str
    pattern: str
    granularity: str  # as in the legacy outputs: hourly, daily, weekly, monthly, annual
    per_year: bool  # values of each Monte-Carlo year, not statistics

    @property
    def file_stem(self) -> str:
        return f"{self.view}--{self.pattern}"


def read_patterns(view_configs: Path) -> list[Pattern]:
    """Every aggregation pattern of the view configs `view_config_*.yml` of a folder."""
    patterns = []
    for path in sorted(view_configs.glob("view_config_*.yml")):
        view = yaml.safe_load(path.read_text())["view"]
        for pattern in view["aggregations-patterns"]:
            patterns.append(
                Pattern(
                    view=view["id"],
                    pattern=pattern["id"],
                    granularity=GRANULARITIES[pattern["time-granularity"]],
                    per_year=not pattern["scenario"],
                )
            )
    if not patterns:
        raise FileNotFoundError(f"no view config in {view_configs}")
    return patterns
