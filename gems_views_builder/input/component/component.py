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
    # Candidates indexed independently of metrics; connections retain all peers on a port.
    locations: dict[tuple[str | None, str], list["Component"]] = field(default_factory=dict)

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

    def location(self, location_port: str | None, location_taxonomy_category: str) -> "Component":
        if location_port is None:
            if self.taxonomy_category != location_taxonomy_category:
                raise ValueError(
                    f"Component {self.id!r} has taxonomy category {self.taxonomy_category!r}, "
                    f"expected {location_taxonomy_category!r}"
                )
        else:
            peers = self.connections.get_components(location_port)
            if len(peers) != 1:
                raise ValueError(f"Component {self.id!r} port {location_port} has {len(peers)} peers, expected 1")
            if peers[0].taxonomy_category != location_taxonomy_category:
                raise ValueError(
                    f"Component {self.id!r} port {location_port} has peer {peers[0].id!r} "
                    f"with taxonomy category {peers[0].taxonomy_category!r}, expected {location_taxonomy_category!r}"
                )
        return self.locations[(location_port, location_taxonomy_category)][0]

    def match_extra_locations(self, extra_locations: list[str]) -> list[str]:
        """Return property values for configured extra-location keys present on this component."""
        return [self.properties[location] for location in extra_locations if location in self.properties]

    def format_breakdown_properties(self, breakdown: list[PropertySchema] | None) -> str:
        if not breakdown:
            return "{}"
        pairs: list[str] = []
        for prop in breakdown:
            key = prop.key
            if key not in self.properties:
                pairs.append(f"({key},None)")
            else:
                pairs.append(f"({key},{self.properties[key]})")
        return "{" + ",".join(pairs) + "}"

    def match(self, filter: PropertySchema | None) -> bool:
        if filter is None:
            return True
        matched = bool(self.properties.get(filter.key) == filter.value)
        if not matched:
            logging.debug(f"Component {self.id!r} did not match metric filter and was skipped")
        return matched
