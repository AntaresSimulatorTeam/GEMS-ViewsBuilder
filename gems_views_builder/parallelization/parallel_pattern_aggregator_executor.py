# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from concurrent.futures import Future, ThreadPoolExecutor
from typing import TYPE_CHECKING, ClassVar

from gems_views_builder.input.catalog import Metric
from gems_views_builder.metric_view import MetricView

if TYPE_CHECKING:
    from gems_views_builder.aggregators.pattern_aggregator import PatternAggregator
    from gems_views_builder.input.view_config import TimeGranularity


class PatternsAggregatorParallelExecutor:
    """
    Singleton representation of ThreadPoolExecutor for PatternAggregator.
    """

    instance: ClassVar["PatternsAggregatorParallelExecutor | None"] = None
    executor: ThreadPoolExecutor

    def __new__(cls, num_workers: int) -> "PatternsAggregatorParallelExecutor":
        instance = cls.instance
        if instance is None:
            instance = super().__new__(cls)
            instance.executor = ThreadPoolExecutor(max_workers=num_workers)
            cls.instance = instance
        return instance

    @classmethod
    def get_instance(cls) -> "PatternsAggregatorParallelExecutor":
        if cls.instance is None:
            raise RuntimeError("PatternsAggregatorParallelExecutor is not initialized")
        return cls.instance

    def submit(
        self, pattern_aggregator: "PatternAggregator", metric_view: MetricView, metric: Metric
    ) -> Future[MetricView]:
        return self.executor.submit(pattern_aggregator.run, metric_view, metric)

    def submit_pattern_for_each_time_granularity(
        self,
        patterns_by_time_granularity: dict[TimeGranularity, list[PatternAggregator]],
        metric_view: MetricView,
        metric: Metric,
    ) -> dict[Future[MetricView], TimeGranularity]:
        """
        Submit first pattern for each time granularity.
        This will give us ability to use pre calculated Time Aggregation for next pattern of same time granularity.
        If we have more than one pattern for same time granularity
        """
        pending_patterns: dict[Future[MetricView], TimeGranularity] = {}
        for time_granularity, patterns in patterns_by_time_granularity.items():
            pending_pattern = self.submit(patterns.pop(), metric_view, metric)
            pending_patterns[pending_pattern] = time_granularity
        return pending_patterns
