# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""ViewConfig models for view_config.yml."""

import logging
from dataclasses import dataclass, field
from enum import Enum

from pydantic import Field

from gems_views_builder.base_model import ViewBuilderBasedModel
from gems_views_builder.input.catalog import Catalog, Metric


class ExtraLocation(ViewBuilderBasedModel):
    id: str


class TimeGranularity(Enum):
    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class Location(ViewBuilderBasedModel):
    taxonomy_category: str


class Scope(ViewBuilderBasedModel):
    location: Location
    extra_locations: list[ExtraLocation] | None = Field(default=None, min_length=0)


class AggregationPattern(ViewBuilderBasedModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_]+$")
    time_granularity: TimeGranularity
    scenario: bool
    location_filter: list[str] | None = Field(default=None)


class MetricId(ViewBuilderBasedModel, frozen=True):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")


class RawViewConfig(ViewBuilderBasedModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_]+$")
    scope: Scope
    taxonomy: str
    aggregations_patterns: tuple[AggregationPattern, ...] = Field(min_length=1)
    metrics: list[MetricId] = Field(min_length=1)


@dataclass
class ViewConfig:
    id: str
    location_taxonomy_category: str
    taxonomy_id: str
    aggregation_patterns: tuple[AggregationPattern, ...]
    extra_locations: list[str] = field(default_factory=list)
    full_metric_ids: list[str] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)

    def populate_with_metrics(self, catalogs: list[Catalog]) -> None:
        logging.debug(f"Fetching {len(self.full_metric_ids)} metrics for view config={self.id!r}")
        catalogs_by_id = {catalog.id: catalog for catalog in catalogs}
        for full_metric_id in self.full_metric_ids:
            catalog_id, metric_id = full_metric_id.split(".")
            self.metrics.append(catalogs_by_id[catalog_id].get_metric(metric_id))
        if not self.metrics:
            logging.warning(f"No metrics found for view config={self.id!r}")

    def get_metrics(self) -> list[Metric]:
        return self.metrics


def populate_view_configs_with_metrics(view_configs: list[ViewConfig], catalogs: list[Catalog]) -> None:
    for view_config in view_configs:
        view_config.populate_with_metrics(catalogs)

