# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging
from dataclasses import dataclass, field
from typing import cast

from gems_craft.study import Component as GemsPyComponent  # type: ignore

from gems_views_builder.input.catalog import PropertySchema
from gems_views_builder.input.component.connection import ConnectionsThroughPort


@dataclass
class Component:
    """
    Each component hold raw data from real component used for building additional fields
    Taxonomy category
    Connections to other components
    """

    raw_component: GemsPyComponent
    taxonomy_category: str | None = None
    # Connections holding the peer components connected on each port
    connections: ConnectionsThroughPort = field(default_factory=ConnectionsThroughPort)
    # Where this component is located for a given (location_port, taxonomy_category).
    # Missing key: no location for that port/category.
    locations: dict[tuple[str | None, str], "Component"] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.raw_component.id  # type: ignore

    @property
    def model_id(self) -> str:
        # resolved model id is qualified, e.g. "basic_lib.area"; kept qualified so models
        # sharing an id across different libraries stay distinct.
        return self.raw_component.model.id  # type: ignore

    @property
    def properties(self) -> dict[str, str]:
        return cast(dict[str, str], self.raw_component.properties)

    def set_taxonomy_category(self, taxonomy_category: str) -> None:
        self.taxonomy_category = taxonomy_category

    def is_located_at(self, location_port: str | None, location_taxonomy_category: str) -> bool:
        """Whether a location was precomputed for ``(location_port, location_taxonomy_category)``."""
        located = (location_port, location_taxonomy_category) in self.locations
        if not located:
            logging.debug(
                f"Component {self.id!r} has no resolved location for "
                f"port {location_port!r} and taxonomy category {location_taxonomy_category!r}"
            )
        return located

    def location(self, location_port: str | None, location_taxonomy_category: str) -> "Component":
        return self.locations[(location_port, location_taxonomy_category)]

    def match_extra_locations(self, extra_locations: list[str], view_config_id: str) -> list[str]:
        """
        Return property values for configured extra-location keys present on this component.
        Added lower to be sure that we won't come in situation where France!=france or something similar
        """

        locations = set()
        for location in extra_locations:
            if location in self.properties:
                if self.id.lower() == self.properties[location].lower():
                    raise ValueError(
                        f"View Config={view_config_id!r} has both component id={self.id!r} and the value of extra location {location!r} "
                        f"Rename component={self.id!r} or extra location value={location!r}"
                    )
                if self.properties[location] in locations:
                    raise ValueError(
                        f"View Config={view_config_id!r} has multiple extra locations with the same value {self.properties[location]!r} "
                        f"Make sure that you have unique extra location value for {self.id!r}"
                    )
                locations.add(self.properties[location])
        return list(locations)

    def format_breakdown_properties(self, breakdown: list[PropertySchema] | None) -> dict[str, str | None]:
        if not breakdown:
            return {}
        breakdown_prop: dict[str, str | None] = {}
        for prop in breakdown:
            if prop.key not in self.properties:
                breakdown_prop[prop.key] = None
            else:
                breakdown_prop[prop.key] = self.properties[prop.key]
        return breakdown_prop

    def match(self, filter: PropertySchema | None) -> bool:
        if filter is None:
            return True
        matched = bool(self.properties.get(filter.key) == filter.value)
        if not matched:
            logging.debug(f"Component {self.id!r} did not match metric filter and was skipped")
        return matched
