# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from enum import Enum
from io import StringIO

import pytest
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from gems_views_builder.input.yaml_loader import load_schema_yaml


class Choice(Enum):
    NO = "no"


class Nested(BaseModel):
    model_config = ConfigDict(
        alias_generator=lambda name: name.replace("_", "-"), populate_by_name=True, extra="forbid"
    )

    field_name: str
    values: list[str]
    optional: str | None = None
    choice: Choice = Choice.NO
    flag: bool = False
    mixed: float | str = "default"


def load_nested(text: str) -> Nested:
    raw = load_schema_yaml(StringIO(text), "root", Nested)
    return Nested.model_validate(raw["root"])


@pytest.mark.parametrize("value", ["no", "yes", "on", "off", "true", "false", "YES", "001", "1e3", "2026-12-11"])
def test_string_scalars_preserve_text(value: str) -> None:
    result = load_nested(f"root:\n  field-name: {value}\n  values: [{value}]\n")
    assert result.field_name == value
    assert result.values == [value]


def test_optional_alias_enum_and_other_types() -> None:
    result = load_nested("""\
root:
  field_name: no
  values: [001, YES]
  optional: null
  choice: no
  flag: no
  mixed: 12.5
""")
    assert result.field_name == "no"
    assert result.values == ["001", "YES"]
    assert result.optional is None
    assert result.choice == Choice.NO
    assert result.flag is False
    assert result.mixed == 12.5


def test_aliases_are_interpreted_in_each_field_context() -> None:
    result = load_nested("""\
root:
  field-name: &value no
  values: [*value]
  flag: *value
""")
    assert result.field_name == "no"
    assert result.values == ["no"]
    assert result.flag is False


def test_merge_keys_are_applied_with_schema_types() -> None:
    result = load_nested("""\
defaults: &defaults
  field-name: no
  flag: yes
root:
  <<: *defaults
  values: [001]
  flag: no
""")
    assert result.field_name == "no"
    assert result.values == ["001"]
    assert result.flag is False


@pytest.mark.parametrize("value", ["null", "[no]", "{a: no}"])
def test_invalid_string_values_are_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        load_nested(f"root:\n  field-name: {value}\n  values: []\n")


def test_unknown_fields_and_syntax_errors_still_fail() -> None:
    with pytest.raises(ValidationError, match="extra"):
        load_nested("root: {field-name: no, values: [], unexpected: no}")
    with pytest.raises(yaml.YAMLError):
        load_nested("root: [")


def test_default_yaml_loader_is_unaffected() -> None:
    load_nested("root: {field-name: no, values: []}")
    assert yaml.safe_load("value: no") == {"value": False}


def test_nested_models_and_fixed_tuples() -> None:
    class Container(BaseModel):
        nested: Nested
        pair: tuple[str, bool] = Field()

    raw = load_schema_yaml(
        StringIO("root: {nested: {field-name: 001, values: [no]}, pair: [no, no]}"), "root", Container
    )
    result = Container.model_validate(raw["root"])
    assert result.nested.field_name == "001"
    assert result.pair == ("no", False)
