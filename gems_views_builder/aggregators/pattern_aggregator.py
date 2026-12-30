# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, Future, wait

from gems_views_builder.aggregators.columns_additioner import ColumnsAdditioner
from gems_views_builder.aggregators.location_filtering import LocationFiltering
from gems_views_builder.aggregators.scenario_aggregator import ScenarioAggregator
from gems_views_builder.aggregators.time_aggregator import TimeAggregator
from gems_views_builder.input.catalog import Metric
from gems_views_builder.input.view_config import AggregationPattern, TimeGranularity, ViewConfig
from gems_views_builder.metric_view import MetricView
from gems_views_builder.parallelization.parallel_pattern_aggregator_executor import (
    PatternsAggregatorParallelExecutor,
)

ViewsStorage = dict[str, dict[TimeGranularity, MetricView]]


class PatternAggregator:
    def __init__(self, pattern: AggregationPattern, views_storage: ViewsStorage) -> None:
        self.pattern = pattern
        self.time_aggregator = TimeAggregator(pattern.time_granularity, views_storage)
        self.scenario_aggregator = ScenarioAggregator(pattern.scenario)
        self.columns_additioner = ColumnsAdditioner(pattern.scenario)
        self.location_filtering = LocationFiltering(pattern)

    def run(self, metric_view: MetricView, metric: Metric) -> MetricView:
        # First, give an aggregation pattern id to the metric view, used by accumulation after view building.
        # Patterns run in parallel on the same input view, so tag a per-pattern copy instead of mutating it.
        metric_view = MetricView(
            lazyframe=metric_view.lazy_data_frame(),
            view_config_id=metric_view.view_config_id,
            aggregation_pattern_id=self.pattern.id,
        )
        # Then apply the aggregations
        time_metric_view = self.time_aggregator.run(metric_view, metric)
        scenario_metric_view = self.scenario_aggregator.run(time_metric_view)
        columns_added_view = self.columns_additioner.run(scenario_metric_view)
        # TODO: Filtering should be done before aggregation to avoid extra data transfer
        return self.location_filtering.run(columns_added_view, metric)


class AggregationPatternList:
    def __init__(self, view_config: ViewConfig) -> None:
        self.aggregation_patterns: list[PatternAggregator] = []
        self.views_storage: ViewsStorage = defaultdict(dict)
        for pattern in view_config.aggregation_patterns:
            self.aggregation_patterns.append(PatternAggregator(pattern, self.views_storage))

    def run(self, metric_view: MetricView, metric: Metric) -> list[MetricView]:
        patterns_executor = PatternsAggregatorParallelExecutor.get_instance()

        patterns_by_time_granularity = group_patterns_by_time_granularity(self.aggregation_patterns)

        pending_patterns: dict[Future[MetricView], TimeGranularity] = (
            patterns_executor.submit_pattern_for_each_time_granularity(
                patterns_by_time_granularity, metric_view, metric
            )
        )

        pending = set(pending_patterns)
        views: list[MetricView] = []
        try:
            while pending:
                finished_patterns, pending = wait(pending, return_when=FIRST_COMPLETED)
                for pattern in finished_patterns:
                    # save result
                    views.append(pattern.result())
                    # pop it from pending to see do we have one more pattern for same time granularity
                    time_granularity = pending_patterns.pop(pattern)

                    # check if we have one more pattern for same time granularity
                    remaining_pattern = patterns_by_time_granularity[time_granularity]
                    if remaining_pattern:
                        pending_pattern = patterns_executor.submit(remaining_pattern.pop(), metric_view, metric)
                        pending_patterns[pending_pattern] = time_granularity
                        pending.add(pending_pattern)

        except Exception as e:
            for future in pending:
                future.cancel()
            raise e

        return views


def group_patterns_by_time_granularity(
    aggregation_patterns: list[PatternAggregator],
) -> dict[TimeGranularity, list[PatternAggregator]]:
    """
    # In worst case we will have 2 patterns per time granularity
    """
    patterns_by_time_granularity: dict[TimeGranularity, list[PatternAggregator]] = defaultdict(list)
    for pattern in aggregation_patterns:
        patterns_by_time_granularity[pattern.pattern.time_granularity].append(pattern)
    return patterns_by_time_granularity
