# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging
from pathlib import Path

import polars as pl

from gems_views_builder.aggregators.base_persisting_view import CreatePersistingView
from gems_views_builder.input.catalog import AggregOperatorType, Metric
from gems_views_builder.metric_view import MetricView


class TermsAggregator(CreatePersistingView):
    _subdirectory = "terms_aggregation"

    def _build_lazy_frame(self, metric_view: MetricView, metric: Metric) -> pl.LazyFrame:
        # # 2B group by
        logging.info(f"[{metric.id}] Aggregating terms with operator {metric.terms_operator.value}")
        value_agg = pl.col("value").sum() if metric.terms_operator == AggregOperatorType.SUM else pl.col("value").mean()

        return (
            metric_view.lazy_data_frame()
            .with_columns(pl.col("scenario_index").alias("scenario_id"))
            .group_by(
                [
                    "metric_id",
                    "metric_location",
                    "breakdown_properties",
                    "absolute_time_index",
                    "scenario_id",
                ]
            )
            .agg(
                [
                    value_agg.alias("granular_metric_value"),
                    # Drop nulls if we have mixed groups
                    pl.col("granular_date").drop_nulls().first(),
                ]
            )
            .select(
                [
                    "metric_id",
                    "metric_location",
                    "breakdown_properties",
                    "absolute_time_index",
                    "scenario_id",
                    "granular_metric_value",
                    "granular_date",
                ]
            )
            # Sort once per metric so that rows with similar values sit together: the downstream
            # group_bys keep this order (maintain_order=True), which makes the views ~3x smaller.
            .sort(
                [
                    "metric_id",
                    "metric_location",
                    "breakdown_properties",
                    "scenario_id",
                    "absolute_time_index",
                ]
            )
        )

    # Overrides parent class method.
    def _out_path(self, metric_view: MetricView, metric: Metric) -> Path:
        return self._save_dir / f"{metric_view.view_config_id}_{metric.id}.parquet"
