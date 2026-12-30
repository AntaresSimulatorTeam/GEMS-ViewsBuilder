# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""E2E tests for yearly aggregation counted from the first simulated time step (issue #233)."""

from datetime import datetime

import polars as pl
from pytest import approx

from gems_views_builder.input.catalog import AggregOperatorType
from gems_views_builder.input.simulation_table import SimulationTable
from gems_views_builder.input.view_config import TimeGranularity
from tests.e2e.test_weekly_aggregation_e2e import (
    build_views,
    make_hourly_simulation_table,
    values_of,
)

# 8736 hours = 364 days, the Antares year used in issue #233 (indices 0 to 8735).
HOURS_PER_ANTARES_YEAR = 8736
# 2029-07-01 to 2030-07-01 is 365 days.
HOURS_PER_JULY_YEAR = 8760
JULY = datetime(2029, 7, 1)
JANUARY = datetime(2030, 1, 1)


def test_years_start_on_first_simulated_day_when_calendar_starts_in_july() -> None:
    table = make_hourly_simulation_table({"PROD": range(0, HOURS_PER_ANTARES_YEAR)})

    view = build_views(JULY, [table], granularity=TimeGranularity.YEAR, calendar_hours=HOURS_PER_ANTARES_YEAR)

    assert values_of(view) == approx({datetime(2029, 7, 1): sum(range(HOURS_PER_ANTARES_YEAR))})


def test_years_start_at_smallest_simulated_index() -> None:
    # Index 72 is 2029-07-04 00:00 when the calendar starts on 2029-07-01.
    table = make_hourly_simulation_table({"PROD": range(72, HOURS_PER_ANTARES_YEAR)})

    view = build_views(JULY, [table], granularity=TimeGranularity.YEAR, calendar_hours=HOURS_PER_ANTARES_YEAR)

    assert values_of(view) == approx({datetime(2029, 7, 4): sum(range(72, HOURS_PER_ANTARES_YEAR))})


def test_january_start_matches_calendar_years() -> None:
    table = make_hourly_simulation_table({"PROD": range(0, HOURS_PER_ANTARES_YEAR)})

    view = build_views(JANUARY, [table], granularity=TimeGranularity.YEAR, calendar_hours=HOURS_PER_ANTARES_YEAR)

    assert values_of(view) == approx({datetime(2030, 1, 1): sum(range(HOURS_PER_ANTARES_YEAR))})


def test_second_year_starts_one_year_after_origin() -> None:
    hours = HOURS_PER_JULY_YEAR + 24
    table = make_hourly_simulation_table({"PROD": range(0, hours)})

    view = build_views(JULY, [table], granularity=TimeGranularity.YEAR, calendar_hours=hours)

    assert values_of(view) == approx(
        {
            datetime(2029, 7, 1): sum(range(HOURS_PER_JULY_YEAR)),
            datetime(2030, 7, 1): sum(range(HOURS_PER_JULY_YEAR, hours)),
        }
    )


def test_non_time_dependent_rows_do_not_move_year_origin() -> None:
    table = make_hourly_simulation_table({"PROD": range(72, 240)})
    non_time_dependent = table.dataframe.head(1).with_columns(
        pl.lit("STATIC").alias("output"),
        pl.lit(None, dtype=pl.UInt32).alias("absolute_time_index"),
        pl.lit(None, dtype=pl.UInt32).alias("block_time_index"),
    )

    view = build_views(
        JULY,
        [table, SimulationTable(non_time_dependent)],
        granularity=TimeGranularity.YEAR,
        calendar_hours=240,
    )

    assert values_of(view) == approx({datetime(2029, 7, 4): sum(range(72, 240))})


def test_all_metrics_share_the_origin_of_the_simulation_table() -> None:
    table = make_hourly_simulation_table({"PROD": range(0, 336), "LATE": range(48, 336)})

    view = build_views(JULY, [table], outputs=("PROD", "LATE"), granularity=TimeGranularity.YEAR, calendar_hours=336)

    assert values_of(view, "LATE") == approx({datetime(2029, 7, 1): sum(range(48, 336))})


def test_yearly_average() -> None:
    table = make_hourly_simulation_table({"PROD": range(0, 48)})

    view = build_views(
        JULY,
        [table],
        granularity=TimeGranularity.YEAR,
        time_operator=AggregOperatorType.AVG,
        calendar_hours=48,
    )

    assert values_of(view) == approx({datetime(2029, 7, 1): sum(range(48)) / 48})
