# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from types import SimpleNamespace

import pytest

from gems_views_builder.input.component import (
    Component,
    group_components_by_taxon,
    supply_components_with_taxon,
)


def make_raw_component(component_id: str, model: str, properties: dict[str, str] | None = None) -> SimpleNamespace:
    return SimpleNamespace(id=component_id, model=SimpleNamespace(id=model), properties=properties or {})


def test_location_none_returns_own_component() -> None:
    component = Component(make_raw_component("area", "basic_lib.area"))
    component.locations[(None, "balance")] = component
    assert component.is_located_at(None, "balance") is True
    location = component.location(None, "balance")
    assert location.id == "area"
    assert location.match_extra_locations([], "view_config_id") == []


def test_match_extra_locations_reads_own_properties() -> None:
    # Arrange
    location = Component(make_raw_component("paris", "lib.bus", {"country": "France", "district": "IleDeFrance"}))

    # Act
    locations = location.match_extra_locations(["country", "district", "city_part"], "view_config_id")

    # Assert
    assert set(locations) == {"France", "IleDeFrance"}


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


@pytest.mark.parametrize(
    "properties",
    [
        {"country": "France", "district": "IleDeFrance", "city_part": "paris"},
        {"country": "France", "district": "IleDeFrance", "city_part": "Paris"},
    ],
)
def test_match_extra_locations_raises_when_component_id_is_equal_to_extra_location_value(
    properties: dict[str, str],
) -> None:
    # Arrange
    component = Component(make_raw_component("paris", "lib.bus", properties))

    # Act / Assert
    with pytest.raises(ValueError):
        component.match_extra_locations(["country", "district", "city_part"], "view_config_id")


def test_match_extra_locations_raises_when_multiple_extra_location_keys_have_the_same_value() -> None:
    # Arrange
    component = Component(
        make_raw_component(
            "paris",
            "lib.bus",
            {"country": "France", "district": "IleDeFrance", "city_part": "duplicate", "city_part_2": "duplicate"},
        )
    )

    # Act / Assert
    with pytest.raises(ValueError) as error:
        component.match_extra_locations(["country", "district", "city_part", "city_part_2"], "view_config_id")
    assert "Make sure that you have unique extra location value for 'paris'" in str(error.value)
