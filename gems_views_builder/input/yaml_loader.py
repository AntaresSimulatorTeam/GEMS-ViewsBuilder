# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Read YAML scalars according to the types declared by a Pydantic schema."""

from enum import Enum
from types import UnionType
from typing import Annotated, Any, TextIO, Union, get_args, get_origin

import yaml
from pydantic import BaseModel
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

_SCALAR_TAGS = {
    "tag:yaml.org,2002:str",
    "tag:yaml.org,2002:bool",
    "tag:yaml.org,2002:int",
    "tag:yaml.org,2002:float",
    "tag:yaml.org,2002:timestamp",
}


class _SchemaLoader(yaml.SafeLoader):
    def __init__(self, stream: TextIO) -> None:
        super().__init__(stream)
        self.active_merges: set[Node] = set()

    def flatten_mapping(self, node: MappingNode) -> None:
        if node in self.active_merges:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping", node.start_mark, "found recursive merge", node.start_mark
            )
        self.active_merges.add(node)
        try:
            super().flatten_mapping(node)
        finally:
            self.active_merges.remove(node)


def _unwrap_type(annotation: Any) -> Any:
    """Unwrap annotations and nullable types without choosing a mixed union branch."""
    while True:
        origin = get_origin(annotation)
        if origin is Annotated:
            annotation = get_args(annotation)[0]
        elif origin in (Union, UnionType):
            args = tuple(arg for arg in get_args(annotation) if arg is not type(None))
            if len(args) != 1:
                return annotation
            annotation = args[0]
        else:
            return annotation


def _is_string_type(annotation: Any) -> bool:
    if annotation is str:
        return True
    return (
        isinstance(annotation, type)
        and issubclass(annotation, Enum)
        and all(isinstance(member.value, str) for member in annotation)
    )


def _fields_by_key(model: type[BaseModel]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    config = model.model_config
    for name, field in model.model_fields.items():
        alias = field.validation_alias or field.alias
        if config.get("validate_by_name", config.get("populate_by_name", False)) or alias is None:
            fields[name] = field.annotation
        if isinstance(alias, str) and config.get("validate_by_alias", True):
            fields[alias] = field.annotation
    return fields


def _construct(loader: yaml.SafeLoader, node: Node, annotation: Any, active: set[Node]) -> Any:
    if node in active:
        raise yaml.constructor.ConstructorError(
            "while constructing a document", node.start_mark, "found recursive alias", node.start_mark
        )
    active.add(node)
    try:
        return _construct_value(loader, node, annotation, active)
    finally:
        active.remove(node)


def _construct_value(loader: yaml.SafeLoader, node: Node, annotation: Any, active: set[Node]) -> Any:
    annotation = _unwrap_type(annotation)
    if isinstance(node, ScalarNode) and _is_string_type(annotation) and node.tag in _SCALAR_TAGS:
        return node.value

    if isinstance(node, MappingNode) and isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return _construct_mapping(loader, node, _fields_by_key(annotation), active)

    origin = get_origin(annotation)
    if isinstance(node, SequenceNode) and origin in (list, tuple):
        args = get_args(annotation)
        if origin is list or (len(args) == 2 and args[1] is Ellipsis):
            item_type = args[0] if args else Any
            return [_construct(loader, item, item_type, active) for item in node.value]
        return [
            _construct(loader, item, args[i] if i < len(args) else Any, active) for i, item in enumerate(node.value)
        ]

    return loader.construct_object(node, deep=True)


def _construct_mapping(
    loader: yaml.SafeLoader, node: MappingNode, fields: dict[str, Any], active: set[Node]
) -> dict[Any, Any]:
    # Match SafeLoader's merge-key precedence before selecting field types. Do not
    # cache the values: an alias can be used in fields with different types.
    loader.flatten_mapping(node)
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        try:
            hash(key)
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping", node.start_mark, "found unhashable key", key_node.start_mark
            ) from exc
        result[key] = _construct(loader, value_node, fields.get(key, Any), active)
    return result


def load_schema_yaml(stream: TextIO, root_key: str, schema: type[BaseModel]) -> dict[Any, Any]:
    """Load a document, preserving scalar text in the schema's string fields.

    Schema traversal supports models, lists, tuples, nullable types, and simple
    field aliases. Other annotations use ordinary SafeLoader construction.
    """
    loader = _SchemaLoader(stream)
    try:
        node = loader.get_single_node()
        if not isinstance(node, MappingNode):
            raise ValueError(
                f"YAML document {getattr(stream, 'name', '<stream>')} must be a mapping with "
                f"'{root_key}' key at the root"
            )
        raw = _construct_mapping(loader, node, {root_key: schema}, {node})
        if root_key not in raw:
            raise ValueError(
                f"YAML document {getattr(stream, 'name', '<stream>')} must be a mapping with "
                f"'{root_key}' key at the root"
            )
        return raw
    finally:
        loader.dispose()  # type: ignore[no-untyped-call]
