# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from datetime import datetime
from pathlib import Path
from typing import cast

import polars as pl
import pytest
from pytest import approx

from gems_views_builder.aggregators.time_aggregator import (
    TimeAggregator,
    aggregate_into_column,
    date_column_into_time_granularity,
)
from gems_views_builder.input.catalog import AggregOperatorType, Metric
from gems_views_builder.input.view_config import TimeGranularity
from gems_views_builder.metric_view import MetricView, PersistentMetricView


def make_metric_view(rows: list[tuple[datetime, float]], tmp_path: Path) -> MetricView:
    """Granular metric-view parquet (output of the terms aggregation step)."""
    n = len(rows)
    dataframe = pl.DataFrame(
        {
            "metric_id": ["M"] * n,
            "metric_location": ["L"] * n,
            "breakdown_properties": pl.Series([{}] * n, dtype=pl.Map(pl.String, pl.String)),
            "absolute_time_index": list(range(1, n + 1)),
            "scenario_id": [0] * n,
            "granular_metric_value": [value for _, value in rows],
            "granular_date": [date for date, _ in rows],
        },
        schema_overrides={"granular_date": pl.Datetime},
    )
    save_path = tmp_path / "granular.parquet"
    return PersistentMetricView(lazyframe=dataframe.lazy(), path=save_path)


def make_metric(time_operator: AggregOperatorType) -> Metric:
    return Metric(id="M", terms=[], terms_operator=AggregOperatorType.SUM, time_operator=time_operator)


@pytest.mark.parametrize(
    ("time_granularity", "input_date", "expected_date"),
    [
        (TimeGranularity.HOUR, datetime(2026, 1, 1, 3, 30), datetime(2026, 1, 1, 3, 0)),
        (TimeGranularity.DAY, datetime(2026, 1, 1, 20, 0), datetime(2026, 1, 1, 0, 0)),
        (TimeGranularity.MONTH, datetime(2026, 1, 15, 10, 0), datetime(2026, 1, 1, 0, 0)),
    ],
)
def test_date_column_function(
    time_granularity: TimeGranularity,
    input_date: datetime,
    expected_date: datetime,
) -> None:
    # Arrange: creating a dataframe with one column "granular_date"
    df = pl.DataFrame({"granular_date": [input_date]}, schema={"granular_date": pl.Datetime})

    # Act
    date_col = date_column_into_time_granularity(time_granularity)

    # Assert
    assert cast(datetime, df.select(date_col).item()) == expected_date


@pytest.mark.parametrize(
    ("agg_operator", "values", "expected"),
    [
        (AggregOperatorType.SUM, [10.0, 20.0], 30.0),
        (AggregOperatorType.AVG, [10.0, 20.0], 15.0),
    ],
)
def test_time_aggregation(agg_operator: AggregOperatorType, values: list[float], expected: float) -> None:
    # Arrange
    df = pl.DataFrame({"granular_metric_value": values})

    # Act
    time_aggregated_col = aggregate_into_column(agg_operator, "granular_metric_value")

    # Assert
    assert float(df.select(time_aggregated_col).item()) == approx(expected)


def test_truncation_groups_by_window(tmp_path: Path) -> None:
    # Arrange
    aggregator = TimeAggregator(TimeGranularity.DAY)
    rows = [(datetime(2026, 1, 1, 3, 0), 10.0), (datetime(2026, 1, 1, 20, 0), 20.0)]
    metric_view = make_metric_view(rows, tmp_path)
    metric = make_metric(AggregOperatorType.SUM)

    # Act
    out_metric_view = aggregator.run(metric_view, metric)

    # Assert
    df = out_metric_view.lazy_data_frame().collect()
    assert df.shape[0] == 1
    assert df["view_date"][0] == datetime(2026, 1, 1, 0, 0)
    assert df["metric_value"][0] == approx(30.0)
    assert df["metric_value"].dtype == pl.Float64


def test_years_are_counted_from_first_date(tmp_path: Path) -> None:
    # Arrange: origin is 2029-07-01, so the next year starts on 2030-07-01.
    aggregator = TimeAggregator(TimeGranularity.YEAR)
    rows = [
        (datetime(2029, 7, 1, 0, 0), 10.0),
        (datetime(2029, 12, 31, 23, 0), 20.0),
        (datetime(2030, 6, 30, 12, 0), 30.0),
        (datetime(2030, 7, 1, 0, 0), 40.0),
        (datetime(2031, 7, 1, 5, 0), 50.0),
    ]
    metric_view = make_metric_view(rows, tmp_path)
    metric = make_metric(AggregOperatorType.SUM)

    # Act
    out_metric_view = aggregator.run(metric_view, metric)

    # Assert
    df = out_metric_view.lazy_data_frame().collect().sort("view_date")
    assert df["view_date"].to_list() == [datetime(2029, 7, 1), datetime(2030, 7, 1), datetime(2031, 7, 1)]
    assert df["metric_value"].to_list() == approx([60.0, 40.0, 50.0])


def test_year_with_explicit_origin_ignores_january(tmp_path: Path) -> None:
    aggregator = TimeAggregator(TimeGranularity.YEAR, first_simulated_date=datetime(2029, 7, 4))
    rows = [
        (datetime(2029, 7, 4, 0, 0), 10.0),
        (datetime(2030, 7, 3, 23, 0), 20.0),
        (datetime(2030, 7, 4, 0, 0), 30.0),
    ]
    metric_view = make_metric_view(rows, tmp_path)
    metric = make_metric(AggregOperatorType.SUM)

    out_metric_view = aggregator.run(metric_view, metric)

    df = out_metric_view.lazy_data_frame().collect().sort("view_date")
    assert df["view_date"].to_list() == [datetime(2029, 7, 4), datetime(2030, 7, 4)]
    assert df["metric_value"].to_list() == approx([30.0, 30.0])


def test_year_buckets_follow_calendar_dates_across_leap_day() -> None:
    df = pl.DataFrame(
        {"granular_date": [datetime(2024, 2, 29), datetime(2025, 2, 27), datetime(2025, 2, 28)]},
        schema={"granular_date": pl.Datetime},
    )
    date_col = date_column_into_time_granularity(TimeGranularity.YEAR, datetime(2024, 2, 29))
    assert df.select(date_col).to_series().to_list() == [
        datetime(2024, 2, 29),
        datetime(2024, 2, 29),
        datetime(2025, 2, 28),
    ]


def test_weeks_are_counted_from_first_date(tmp_path: Path) -> None:
    # Arrange: 2027-01-01 is a Friday.
    aggregator = TimeAggregator(TimeGranularity.WEEK)
    rows = [
        (datetime(2027, 1, 1, 0, 0), 10.0),
        (datetime(2027, 1, 4, 12, 0), 20.0),  # Monday, still in the first week
        (datetime(2027, 1, 7, 23, 0), 30.0),
        (datetime(2027, 1, 8, 0, 0), 40.0),
        (datetime(2027, 1, 15, 5, 0), 50.0),
    ]
    metric_view = make_metric_view(rows, tmp_path)
    metric = make_metric(AggregOperatorType.SUM)

    # Act
    out_metric_view = aggregator.run(metric_view, metric)

    # Assert
    df = out_metric_view.lazy_data_frame().collect().sort("view_date")
    assert df["view_date"].to_list() == [datetime(2027, 1, 1), datetime(2027, 1, 8), datetime(2027, 1, 15)]
    assert df["metric_value"].to_list() == approx([60.0, 40.0, 50.0])


def test_temporal_aggregation_avg(tmp_path: Path) -> None:
    # Arrange
    aggregator = TimeAggregator(TimeGranularity.DAY)
    rows = [(datetime(2026, 1, 1, 1, 0), 10.0), (datetime(2026, 1, 1, 2, 0), 20.0)]
    metric_view = make_metric_view(rows, tmp_path)
    metric = make_metric(AggregOperatorType.AVG)

    # Act
    out_metric_view = aggregator.run(metric_view, metric)

    # Assert
    df = out_metric_view.lazy_data_frame().collect()
    assert df.shape[0] == 1
    assert df["view_date"][0] == datetime(2026, 1, 1, 0, 0)
    assert df["metric_value"][0] == approx(15.0)  # mean(10.0, 20.0)
