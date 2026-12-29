# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""E2E tests for weekly aggregation counted from the first simulated time step (issue #232)."""

from datetime import datetime, timedelta
from types import SimpleNamespace

import polars as pl
import pytest
from pytest import approx

from gems_views_builder.__main__ import build_components_by_taxon
from gems_views_builder.input.calendar import CALENDAR_SCHEMA, Calendar
from gems_views_builder.input.catalog import AggregOperatorType, Catalog, Metric, Term
from gems_views_builder.input.component import supply_components_with_locations
from gems_views_builder.input.simulation_table import SIMULATION_TABLE_SCHEMA, SimulationTable
from gems_views_builder.input.view_building_input import create_view_building_input, make_filtered_simulation_table
from gems_views_builder.input.view_config import AggregationPattern, TimeGranularity, ViewConfig
from gems_views_builder.view import ViewBuilder
from tests.e2e.utils import build_raw_input_data, make_raw_component, values_by_day

HOURS_PER_WEEK = 168
WEDNESDAY = datetime(2025, 1, 1)
MONDAY = datetime(2025, 1, 6)


def date_at(calendar_start: datetime, index: int) -> datetime:
    return calendar_start + timedelta(hours=index)


def make_hourly_calendar(calendar_start: datetime, hours: int) -> Calendar:
    indices = list(range(hours))
    return Calendar(
        id="calendar",
        dataframe=pl.DataFrame(
            {
                "absolute_time_index": indices,
                "block": [0] * hours,
                "granular_date": [date_at(calendar_start, i) for i in indices],
            },
            schema=CALENDAR_SCHEMA,
        ).lazy(),
    )


def make_hourly_simulation_table(indices_by_output: dict[str, range], scenario: int = 0) -> SimulationTable:
    """One row per (output, index). The value is the index itself, so a sum identifies the grouped indices."""
    rows = [(output, index) for output, indices in indices_by_output.items() for index in indices]
    return SimulationTable(
        pl.DataFrame(
            {
                "block": [0] * len(rows),
                "component": ["busA"] * len(rows),
                "output": [output for output, _ in rows],
                "absolute_time_index": [index for _, index in rows],
                "block_time_index": [index for _, index in rows],
                "scenario_index": [scenario] * len(rows),
                "value": [float(index) for _, index in rows],
                "basis_status": [None] * len(rows),
            },
            schema=SIMULATION_TABLE_SCHEMA,
        ).lazy()
    )


def build_views(
    calendar_start: datetime,
    simulation_tables: list[SimulationTable],
    outputs: tuple[str, ...] = ("PROD",),
    granularity: TimeGranularity = TimeGranularity.WEEK,
    time_operator: AggregOperatorType = AggregOperatorType.SUM,
    calendar_hours: int = 4 * HOURS_PER_WEEK,
) -> pl.DataFrame:
    metrics = [
        Metric(
            id=output,
            terms=[Term(taxonomy_category="balance", output_id=output, location_port=None)],
            terms_operator=AggregOperatorType.SUM,
            time_operator=time_operator,
        )
        for output in outputs
    ]
    view_config = ViewConfig(
        id="view_area",
        location_taxonomy_category="balance",
        taxonomy_id="taxonomy",
        aggregation_patterns=(AggregationPattern(id="pattern", time_granularity=granularity, scenario=False),),
        full_metric_ids=[f"catalog.{output}" for output in outputs],
    )
    input_data = build_raw_input_data(
        SimpleNamespace(components=[make_raw_component("busA", "lib.bus", {})], connections=[]),
        {"bus": "balance"},
        view_config,
        simulation_tables,
        make_hourly_calendar(calendar_start, calendar_hours),
        catalogs=[Catalog(id="catalog", taxonomy="taxonomy", location_taxonomy_category="balance", metrics=metrics)],
    )
    components_by_taxon = build_components_by_taxon(input_data)
    supply_components_with_locations(components_by_taxon, view_config)
    filtered_st = make_filtered_simulation_table(input_data)
    views = ViewBuilder(create_view_building_input(filtered_st, view_config, components_by_taxon)).build()
    return pl.concat([view.lazy_data_frame().collect() for view in views])


def values_of(view: pl.DataFrame, metric_id: str = "PROD") -> dict[datetime, float]:
    return values_by_day(view.filter(pl.col("metric_id") == metric_id))


def test_weeks_start_on_first_simulated_day_when_calendar_starts_on_wednesday() -> None:
    table = make_hourly_simulation_table({"PROD": range(0, 3 * HOURS_PER_WEEK)})

    view = build_views(WEDNESDAY, [table])

    assert values_of(view) == approx(
        {
            datetime(2025, 1, 1): sum(range(0, 168)),
            datetime(2025, 1, 8): sum(range(168, 336)),
            datetime(2025, 1, 15): sum(range(336, 504)),
        }
    )


def test_weeks_start_at_smallest_simulated_index() -> None:
    # Index 72 is Saturday 4 January 2025.
    table = make_hourly_simulation_table({"PROD": range(72, 72 + 2 * HOURS_PER_WEEK)})

    view = build_views(WEDNESDAY, [table])

    assert values_of(view) == approx(
        {
            datetime(2025, 1, 4): sum(range(72, 240)),
            datetime(2025, 1, 11): sum(range(240, 408)),
        }
    )


def test_monday_start_matches_calendar_weeks() -> None:
    table = make_hourly_simulation_table({"PROD": range(0, 2 * HOURS_PER_WEEK)})

    view = build_views(MONDAY, [table])

    assert values_of(view) == approx(
        {
            datetime(2025, 1, 6): sum(range(0, 168)),
            datetime(2025, 1, 13): sum(range(168, 336)),
        }
    )


def test_weekly_average_and_partial_last_week() -> None:
    table = make_hourly_simulation_table({"PROD": range(0, 200)})

    view = build_views(WEDNESDAY, [table], time_operator=AggregOperatorType.AVG)

    assert values_of(view) == approx(
        {
            datetime(2025, 1, 1): sum(range(0, 168)) / 168,
            datetime(2025, 1, 8): sum(range(168, 200)) / 32,
        }
    )


def test_non_time_dependent_rows_do_not_move_week_origin() -> None:
    table = make_hourly_simulation_table({"PROD": range(72, 240)})
    non_time_dependent = table.dataframe.head(1).with_columns(
        pl.lit("STATIC").alias("output"),
        pl.lit(None, dtype=pl.UInt32).alias("absolute_time_index"),
        pl.lit(None, dtype=pl.UInt32).alias("block_time_index"),
    )

    view = build_views(WEDNESDAY, [table, SimulationTable(non_time_dependent)])

    assert values_of(view) == approx({datetime(2025, 1, 4): sum(range(72, 240))})


def test_all_metrics_share_the_origin_of_the_simulation_table() -> None:
    # The simulation table starts at index 0, but LATE only has data from index 48.
    table = make_hourly_simulation_table({"PROD": range(0, 336), "LATE": range(48, 336)})

    view = build_views(WEDNESDAY, [table], outputs=("PROD", "LATE"))

    assert values_of(view, "LATE") == approx(
        {
            datetime(2025, 1, 1): sum(range(48, 168)),
            datetime(2025, 1, 8): sum(range(168, 336)),
        }
    )


def test_week_origin_comes_from_all_simulation_tables() -> None:
    first = make_hourly_simulation_table({"PROD": range(0, 336)}, scenario=0)
    second = make_hourly_simulation_table({"LATE": range(48, 336)}, scenario=1)

    view = build_views(WEDNESDAY, [first, second], outputs=("LATE",))

    assert values_of(view, "LATE") == approx(
        {
            datetime(2025, 1, 1): sum(range(48, 168)),
            datetime(2025, 1, 8): sum(range(168, 336)),
        }
    )


@pytest.mark.parametrize(
    ("granularity", "expected"),
    [
        (
            TimeGranularity.HOUR,
            {date_at(WEDNESDAY, i): float(i) for i in range(72, 120)},
        ),
        (
            TimeGranularity.DAY,
            {datetime(2025, 1, 4): sum(range(72, 96)), datetime(2025, 1, 5): sum(range(96, 120))},
        ),
        (TimeGranularity.MONTH, {datetime(2025, 1, 1): sum(range(72, 120))}),
    ],
)
def test_other_granularities_keep_calendar_truncation(
    granularity: TimeGranularity, expected: dict[datetime, float]
) -> None:
    table = make_hourly_simulation_table({"PROD": range(72, 120)})

    view = build_views(WEDNESDAY, [table], granularity=granularity)

    assert values_of(view) == approx(expected)
