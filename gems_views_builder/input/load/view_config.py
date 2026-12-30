# Copyright 2007-2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging
from pathlib import Path

import yaml

from gems_views_builder.input.view_config import RawViewConfig, ViewConfig


def load_view_config(config_file_path: Path) -> ViewConfig:
    logging.info(f"Loading view config from {config_file_path}")
    raw_view_config = load_view_config_from_yaml(config_file_path)

    view_config = ViewConfig(
        id=raw_view_config.id,
        location_taxonomy_category=raw_view_config.scope.location.taxonomy_category,
        taxonomy_id=raw_view_config.taxonomy,
        aggregation_patterns=raw_view_config.aggregations_patterns,
        full_metric_ids=[metric.id for metric in raw_view_config.metrics],
        extra_locations=[loc.id for loc in (raw_view_config.scope.extra_locations or [])],
    )
    logging.info(f"View config {view_config.id!r} loaded: metrics={len(view_config.full_metric_ids)}")
    return view_config


def load_view_config_from_yaml(view_file_path: Path) -> RawViewConfig:
    logging.info(f"Parsing view config YAML from {view_file_path}")
    with open(view_file_path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    if "view" not in raw:
        raise ValueError(f"view_config.yml file {view_file_path} is missing the 'view' key at the root")
    logging.info(f"View config YAML parsed successfully from {view_file_path}")
    return RawViewConfig.model_validate(raw["view"])


def load_view_configs(view_configs_paths: list[Path]) -> list[ViewConfig]:
    view_configs: list[ViewConfig] = []
    for path in view_configs_paths:
        view_configs.append(load_view_config(path))
    return view_configs
