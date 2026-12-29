# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from datetime import datetime

from gems_views_builder.aggregators.columns_additioner import ColumnsAdditioner
from gems_views_builder.aggregators.location_filtering import LocationFiltering
from gems_views_builder.aggregators.scenario_aggregator import ScenarioAggregator
from gems_views_builder.aggregators.time_aggregator import TimeAggregator
from gems_views_builder.input.catalog import Metric
from gems_views_builder.input.view_config import AggregationPattern, ViewConfig
from gems_views_builder.metric_view import MetricView


class PatternAggregator:
    def __init__(self, pattern: AggregationPattern, first_simulated_date: datetime | None = None) -> None:
        self.pattern = pattern
        self.time_aggregator = TimeAggregator(pattern.time_granularity, first_simulated_date)
        self.scenario_aggregator = ScenarioAggregator(pattern.scenario)
        self.columns_additioner = ColumnsAdditioner(pattern.scenario)
        self.location_filtering = LocationFiltering(pattern)

    def run(self, metric_view: MetricView, metric: Metric) -> MetricView:
        # First, give an aggregation pattern id to the metric view, used by accumulation after view building.
        metric_view.aggregation_pattern_id = self.pattern.id
        # Then apply the aggregations
        time_metric_view = self.time_aggregator.run(metric_view, metric)
        scenario_metric_view = self.scenario_aggregator.run(time_metric_view)
        columns_added_view = self.columns_additioner.run(scenario_metric_view)
        return self.location_filtering.run(columns_added_view, metric)


class AggregationPatternList:
    def __init__(self, view_config: ViewConfig, first_simulated_date: datetime | None = None) -> None:
        self.aggregation_patterns: list[PatternAggregator] = []
        for pattern in view_config.aggregation_patterns:
            self.aggregation_patterns.append(PatternAggregator(pattern, first_simulated_date))

    def run(self, metric_view: MetricView, metric: Metric) -> list[MetricView]:
        views: list[MetricView] = []
        for aggregation_pattern in self.aggregation_patterns:
            view = aggregation_pattern.run(metric_view, metric)
            views.append(view)
        return views
