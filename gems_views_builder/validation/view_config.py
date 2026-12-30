# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from gems_views_builder.input.view_config import AggregationPattern, ViewConfig

# 5 time granularities and 2 scenario types.
ALLOWED_PATTERN_COUNT = 10


def validate_view_configs(view_configs: list[ViewConfig]) -> None:
    validate_unique_ids(view_configs)
    for view_config in view_configs:
        validate_unique_metric_ids(view_config)
    validate_view_configs_aggregation_patterns(view_configs)


def validate_unique_ids(view_configs: list[ViewConfig]) -> None:
    view_config_ids = set()
    for view_config in view_configs:
        if view_config.id in view_config_ids:
            raise ValueError(f"View config {view_config.id!r} is defined multiple times")
        view_config_ids.add(view_config.id)


def validate_unique_metric_ids(view_config: ViewConfig) -> None:
    metric_ids = set()
    for full_metric_id in view_config.full_metric_ids:
        metric_id = full_metric_id.split(".", 1)[1]
        if metric_id in metric_ids:
            raise ValueError(f"Metric {metric_id!r} is used multiple times in view config {view_config.id!r}")
        metric_ids.add(metric_id)


def validate_view_configs_aggregation_patterns(view_configs: list[ViewConfig]) -> None:
    for view_config in view_configs:
        validate_unique_aggregation_pattern_ids(view_config.aggregation_patterns)
        validate_aggregation_pattern_content_uniqueness(view_config.aggregation_patterns)


def validate_unique_aggregation_pattern_ids(aggregation_patterns: tuple[AggregationPattern, ...]) -> None:
    pattern_ids: set[str] = set()
    for pattern in aggregation_patterns:
        if pattern.id in pattern_ids:
            raise ValueError(f"Aggregation pattern {pattern.id!r} is defined multiple times")
        pattern_ids.add(pattern.id)


def validate_aggregation_pattern_content_uniqueness(aggregation_patterns: tuple[AggregationPattern, ...]) -> None:
    if len(aggregation_patterns) > ALLOWED_PATTERN_COUNT:
        raise ValueError(f"At most {ALLOWED_PATTERN_COUNT} patterns are allowed")

    pattern_combinations = set()
    for pattern in aggregation_patterns:
        combination = (pattern.time_granularity, pattern.scenario)
        if combination in pattern_combinations:
            raise ValueError(f"Pattern ({pattern.time_granularity}, {pattern.scenario}) is already defined")
        pattern_combinations.add(combination)
