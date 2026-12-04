# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging

import polars as pl

from gems_views_builder.aggregators.base_persisting_view import CreatePersistingView
from gems_views_builder.input.catalog import AggregOperatorType, Metric
from gems_views_builder.input.view_config import TimeGranularity
from gems_views_builder.metric_view import MetricView

# # Polars truncate windows are strings like "1h", "1d", "1w", "1mo", "1y".
TRUNCATE_WINDOWS: dict[TimeGranularity, str] = {
    TimeGranularity.HOUR: "1h",
    TimeGranularity.DAY: "1d",
    TimeGranularity.WEEK: "1w",
    TimeGranularity.MONTH: "1mo",
    TimeGranularity.YEAR: "1y",
}


class TimeAggregator(CreatePersistingView):
    _subdirectory = "time_aggregation"

    def __init__(
        self,
        time_granularity: TimeGranularity,
        views_storage: dict[str, dict[TimeGranularity, MetricView]],
    ) -> None:
        self._time_granularity = time_granularity
        self._views_storage = views_storage
        super().__init__()

    def run(self, metric_view: MetricView, metric: Metric) -> MetricView:
        cached = self._views_storage[metric.id]
        if self._time_granularity not in cached:
            cached[self._time_granularity] = super().run(metric_view, metric)
        view = cached[self._time_granularity]
        # Share the stored frame. The pattern id lives on this copy, not on the cached view.
        return MetricView(
            lazyframe=view.lazy_data_frame(),
            view_config_id=view.view_config_id,
            aggregation_pattern_id=metric_view.aggregation_pattern_id,
        )

    def _output_time_granularity(self, metric_view: MetricView) -> TimeGranularity:
        return self._time_granularity

    def _build_lazy_frame(self, metric_view: MetricView, metric: Metric) -> pl.LazyFrame:
        """
        Step 2.C from POC[time aggregation]: Group by metric_id, metric_location, breakdown_properties, absolute_time_index, scenario
        """
        logging.info(f"[{metric.id}] Aggregating temporally with operator {metric.time_operator.value}")
        aggreg_op = aggregate_into_column(metric.time_operator, "granular_metric_value")
        date_column = date_column_into_time_granularity(self._time_granularity)

        return (
            metric_view.lazy_data_frame()
            .with_columns(date_column)
            .group_by(
                [
                    "metric_id",
                    "metric_location",
                    "breakdown_properties",
                    "scenario_id",
                    "view_date",
                ],
                maintain_order=True,  # keep the row order sorted by TermsAggregator
            )
            .agg(aggreg_op)
            .select(
                [
                    "metric_id",
                    "metric_location",
                    "breakdown_properties",
                    "view_date",
                    "scenario_id",
                    pl.col("metric_value").cast(pl.Float64),  # this cast could be deleted once we merge PR213
                ]
            )
        )


def date_column_into_time_granularity(time_granularity: TimeGranularity) -> pl.Expr:
    return pl.col("granular_date").dt.truncate(TRUNCATE_WINDOWS[time_granularity]).alias("view_date")


def aggregate_into_column(agg_operator: AggregOperatorType, column_name: str) -> pl.Expr:
    return (pl.col(column_name).sum() if agg_operator == AggregOperatorType.SUM else pl.col(column_name).mean()).alias(
        "metric_value"
    )
