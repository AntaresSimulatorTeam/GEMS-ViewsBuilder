# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from types import SimpleNamespace

import pytest

from gems_views_builder.input.component import (
    Component,
    ConnectionsThroughPort,
    group_components_by_taxon,
    supply_components_with_locations,
    supply_components_with_taxon,
)


def make_raw_component(component_id: str, model: str, properties: dict[str, str] | None = None) -> SimpleNamespace:
    return SimpleNamespace(id=component_id, model=SimpleNamespace(id=model), properties=properties or {})


def test_location_none_returns_own_component() -> None:
    component = Component(make_raw_component("area", "basic_lib.area"))
    component.taxonomy_category = "balance"
    supply_components_with_locations([component])
    location = component.location(None, "balance")
    assert location.id == "area"
    assert location.match_extra_locations([]) == []


def test_locations_are_indexed_from_connections_without_metrics() -> None:
    owner = Component(make_raw_component("link", "lib.link"), taxonomy_category="link")
    first = Component(make_raw_component("first", "lib.bus"), taxonomy_category="balance")
    second = Component(make_raw_component("second", "lib.bus"), taxonomy_category="balance")
    other = Component(make_raw_component("other", "lib.other"), taxonomy_category="other")
    owner.connections = ConnectionsThroughPort(
        port_components={"p0": [first], "p1": [second], "unused": [first, other]}
    )
    supply_components_with_locations([owner, first, second, other])

    assert owner.location(None, "link") is owner
    assert owner.location("p0", "balance") is first
    assert owner.location("p1", "balance") is second
    assert owner.locations[("unused", "balance")] == [first]
    assert owner.locations[("unused", "other")] == [other]
    with pytest.raises(ValueError, match="unused has 2 peers, expected 1"):
        owner.location("unused", "balance")

    supply_components_with_locations([owner, first, second, other])
    assert owner.locations[("unused", "balance")] == [first]


def test_location_rejects_missing_peer_and_wrong_categories() -> None:
    owner = Component(make_raw_component("gen", "lib.gen"), taxonomy_category="production")
    peer = Component(make_raw_component("bus", "lib.bus"), taxonomy_category="balance")
    owner.connections = ConnectionsThroughPort(port_components={"p": [peer]})
    supply_components_with_locations([owner, peer])

    with pytest.raises(ValueError, match="has 0 peers, expected 1"):
        owner.location("missing", "balance")
    with pytest.raises(ValueError, match="peer 'bus'.*expected 'other'"):
        owner.location("p", "other")
    with pytest.raises(ValueError, match="taxonomy category 'production', expected 'balance'"):
        owner.location(None, "balance")


def test_locations_require_taxonomy_categories() -> None:
    component = Component(make_raw_component("gen", "lib.gen"))
    with pytest.raises(ValueError, match="gen.*no taxonomy category"):
        supply_components_with_locations([component])


def test_match_extra_locations_reads_own_properties() -> None:
    location = Component(make_raw_component("paris", "lib.bus", {"country": "France", "district": "IleDeFrance"}))
    assert location.match_extra_locations(["country", "district", "city_part"]) == ["France", "IleDeFrance"]


def test_supply_components_with_taxon() -> None:
    components = [Component(make_raw_component("gen", "lib.generator"))]
    supply_components_with_taxon(components, {"lib.generator": "production"})
    assert components[0].taxonomy_category == "production"


def test_group_components_by_taxonomy_category() -> None:
    components = [
        Component(make_raw_component("gen_1", "lib.generator")),
        Component(make_raw_component("bus_1", "lib.bus")),
    ]
    components[0].taxonomy_category = "production"
    components[1].taxonomy_category = "balance"
    grouped = group_components_by_taxon(components)
    assert {c.id for c in grouped["production"]} == {"gen_1"}
    assert {c.id for c in grouped["balance"]} == {"bus_1"}


def test_match() -> None:
    from gems_views_builder.input.catalog import PropertySchema

    component = Component(make_raw_component("gen_1", "lib.generator", {"technology": "gas"}))
    assert component.match(None) is True
    assert component.match(PropertySchema(key="technology", value="gas")) is True
    assert component.match(PropertySchema(key="technology", value="nuclear")) is False
