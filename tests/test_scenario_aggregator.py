# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from datetime import datetime
from pathlib import Path
from statistics import mean
from statistics import pstdev as std_deviation

import polars as pl
import pytest
from pytest import approx

from gems_views_builder import Metric
from gems_views_builder.aggregators.columns_additioner import ColumnsAdditioner
from gems_views_builder.aggregators.location_filtering import LocationFiltering
from gems_views_builder.aggregators.scenario_aggregator import (
    NullScenarioAggregation,
    ScenarioAggregation,
    ScenarioAggregator,
    make_scenario_operator,
)
from gems_views_builder.input.catalog import AggregOperatorType
from gems_views_builder.input.view_config import AggregationPattern, TimeGranularity
from gems_views_builder.metric_view import MetricView, PersistentMetricView


def make_pattern(scenario: bool = False, location_filter: list[str] | None = None) -> AggregationPattern:
    return AggregationPattern(
        id="p",
        time_granularity=TimeGranularity.HOUR,
        scenario=scenario,
        location_filter=location_filter,
    )


def make_metric_view(tmp_path: Path, location_values: list[tuple[str, float]]) -> MetricView:
    """Minimal parquet for the scenario step: metric_id, metric_location, breakdown_properties, view_date."""
    n = len(location_values)
    dataframe = pl.DataFrame(
        {
            "metric_id": ["M"] * n,
            "metric_location": [location for location, _ in location_values],
            "breakdown_properties": [{}] * n,
            "view_date": [datetime(2026, 1, 1)] * n,
            "scenario_id": list(range(n)),
            "metric_value": [value for _, value in location_values],
        },
        schema={
            "metric_id": pl.String(),
            "metric_location": pl.String(),
            "breakdown_properties": pl.Map(pl.String, pl.String),
            "view_date": pl.Datetime(),
            "scenario_id": pl.Int64(),
            "metric_value": pl.Float64(),
        },
    )
    save_path = tmp_path / "temporal.parquet"
    return PersistentMetricView(lazyframe=dataframe.lazy(), path=save_path)


def persistent_metric_view(tmp_path: Path, values: list[float]) -> MetricView:
    return make_metric_view(tmp_path, [("L", value) for value in values])


def test_make_scenario_operator_returns_columns_addition_when_disabled() -> None:
    assert isinstance(make_scenario_operator(False), NullScenarioAggregation)


def test_make_scenario_operator_returns_aggregation_when_enabled() -> None:
    assert isinstance(make_scenario_operator(True), ScenarioAggregation)


def test_to_scenario_view_with_columns_addition_preserves_rows(tmp_path: Path) -> None:
    # Arrange
    values = [10.0, 20.0, 30.0]
    metric_view = persistent_metric_view(tmp_path, values)
    aggregator = ScenarioAggregator(False)
    columns_additioner = ColumnsAdditioner(False)

    # Act
    scenario_view = aggregator.run(metric_view)
    view = columns_additioner.run(scenario_view)

    # Assert
    df = view.lazy_data_frame().sort("scenario_id").collect()
    assert "scenario_aggregation" in df.columns and "scenario_stat" in df.columns
    assert df.height == 3
    assert df["scenario_aggregation"].to_list() == [False, False, False]
    assert df["scenario_stat"].null_count() == 3
    assert df["scenario_id"].to_list() == [0, 1, 2]
    assert df["metric_value"].to_list() == [approx(10.0), approx(20.0), approx(30.0)]


def test_to_scenario_view_with_aggregation_emits_exp_std_min_max(tmp_path: Path) -> None:
    # Arrange
    values = [10.0, 20.0, 30.0]
    metric_view = persistent_metric_view(tmp_path, values)
    aggregator = ScenarioAggregator(True)
    columns_additioner = ColumnsAdditioner(True)

    # Act
    result = aggregator.run(metric_view)
    view = columns_additioner.run(result)

    # Assert
    df = view.lazy_data_frame().collect()
    assert df.height == 4
    assert set(df["scenario_stat"].to_list()) == {"exp", "std", "min", "max"}
    assert df["scenario_aggregation"].to_list() == [True] * 4
    assert df["scenario_id"].null_count() == 4

    stats_to_values = {row["scenario_stat"]: row["metric_value"] for row in df.iter_rows(named=True)}
    assert stats_to_values["exp"] == approx(mean(values))
    assert stats_to_values["std"] == approx(std_deviation(values))
    assert stats_to_values["min"] == approx(min(values))
    assert stats_to_values["max"] == approx(max(values))


@pytest.mark.parametrize(
    ("scenario", "locations", "expected_locations"),
    [
        (True, ["busA"], {"busA"}),
        (False, ["busA"], {"busA"}),
        (True, ["busA", "busC"], {"busA", "busC"}),
        (False, ["busA", "busC"], {"busA", "busC"}),
        (True, None, {"busA", "busB", "busC"}),
        (False, None, {"busA", "busB", "busC"}),
    ],
)
def test_location_filter(
    tmp_path: Path, scenario: bool, locations: list[str] | None, expected_locations: set[str]
) -> None:
    # Arrange
    metric_view = make_metric_view(tmp_path, [("busA", 100.0), ("busB", 50.0), ("busC", 999.0)])
    dummy_metric = Metric(
        id="my-metric", terms=[], terms_operator=AggregOperatorType.SUM, time_operator=AggregOperatorType.SUM
    )
    aggregation_pattern = make_pattern(scenario=scenario, location_filter=locations)
    scenario_aggregator = ScenarioAggregator(scenario)
    columns_additioner = ColumnsAdditioner(scenario)
    location_filtering = LocationFiltering(aggregation_pattern)

    # Act
    scenario_view = scenario_aggregator.run(metric_view)
    cols_addition_view = columns_additioner.run(scenario_view)
    view = location_filtering.run(cols_addition_view, dummy_metric)

    # Assert
    df = view.lazy_data_frame().collect()
    assert set(df["metric_location"].to_list()) == expected_locations
