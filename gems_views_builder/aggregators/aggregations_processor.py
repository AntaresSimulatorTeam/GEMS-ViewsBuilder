# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from datetime import datetime

from gems_views_builder.aggregators.pattern_aggregator import AggregationPatternList
from gems_views_builder.aggregators.terms_aggregator import TermsAggregator
from gems_views_builder.input.catalog import Metric
from gems_views_builder.input.view_config import ViewConfig
from gems_views_builder.metric_view import MetricView


class AggregationProcessor:
    def __init__(self, view_config: ViewConfig, first_simulated_date: datetime | None = None) -> None:
        self.terms_aggregator = TermsAggregator()
        self.aggregation_patterns = AggregationPatternList(view_config, first_simulated_date)

    def run(self, metric_view: MetricView, metric: Metric) -> list[MetricView]:
        metric_view = self.terms_aggregator.run(metric_view, metric)
        metric_views = self.aggregation_patterns.run(metric_view, metric)
        return metric_views
