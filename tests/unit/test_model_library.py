# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from pathlib import Path

import pytest

from gems_views_builder import (
    Library,
    ModelPortSchema,
    ModelSchema,
    ParameterSchema,
    VariableSchema,
)
from gems_views_builder.input.library import create_lib_from_yml
from gems_views_builder.input.load import load_lib_file


def _library_path(test_dataset_dir: Path) -> Path:
    generic = test_dataset_dir / "libraries" / "library.yml"
    if generic.is_file():
        return generic
    pytest.skip("No model library file found (expected library.yml)")


def _model_by_id(library: Library, model_id: str) -> ModelSchema | None:
    return next((model for model in library.models if model.id == model_id), None)


def test_model_library_loads(test_dataset_dir: Path) -> None:
    library_path = _library_path(test_dataset_dir)
    library = create_lib_from_yml(load_lib_file(library_path))
    assert isinstance(library, Library)
    assert isinstance(library.id, str)
    assert len(library.models) > 0


def test_model_library_models_are_typed(test_dataset_dir: Path) -> None:
    library_path = _library_path(test_dataset_dir)
    library = create_lib_from_yml(load_lib_file(library_path))
    for model in library.models:
        assert isinstance(model, ModelSchema)
        assert isinstance(model.id, str)


# Known model id -> taxonomy category for datasets that include that model.
_KNOWN_TAXONOMY_CATEGORIES: dict[str, str] = {
    "area": "balance",
    "bus": "balance",
    "generator": "production",
    "generator_basic": "production",
    "load": "consumption",
    "store": "storage",
    "link": "link",
    "storage_unit": "storage",
}


def test_model_library_taxonomy_categories(test_dataset_dir: Path) -> None:
    library_path = _library_path(test_dataset_dir)
    library = create_lib_from_yml(load_lib_file(library_path))
    model_ids = {model.id for model in library.models}
    for model_id, expected_category in _KNOWN_TAXONOMY_CATEGORIES.items():
        if model_id not in model_ids:
            continue
        assert library.taxon_by_model[model_id] == expected_category


def test_model_library_unknown_model_has_no_taxon(test_dataset_dir: Path) -> None:
    library_path = _library_path(test_dataset_dir)
    library = create_lib_from_yml(load_lib_file(library_path))
    assert "unknown_model" not in library.taxon_by_model


def test_model_library_full_model_loaded(test_dataset_dir: Path) -> None:
    """Full model definition with parameters, variables, ports is loaded."""
    library_path = _library_path(test_dataset_dir)
    library = create_lib_from_yml(load_lib_file(library_path))
    generator = _model_by_id(library, "generator")
    if generator is None:
        pytest.skip("No 'generator' model in this dataset's library")
    production_model = generator.id
    assert len(generator.parameters) > 0
    assert all(isinstance(p, ParameterSchema) for p in generator.parameters)
    assert len(generator.variables) > 0
    assert all(isinstance(v, VariableSchema) for v in generator.variables)
    assert len(generator.ports) > 0
    assert all(isinstance(p, ModelPortSchema) for p in generator.ports)
    assert len(generator.port_field_definitions) > 0
    assert len(generator.objective_contributions) > 0
    if production_model == "generator":
        assert len(generator.constraints) > 0


def test_model_library_port_types_loaded(test_dataset_dir: Path) -> None:
    """Port types at library level are loaded."""
    library_path = _library_path(test_dataset_dir)
    library = create_lib_from_yml(load_lib_file(library_path))
    assert len(library.port_types) > 0
    flow_port = next((p for p in library.port_types if p.id == "flow"), None)
    assert flow_port is not None
    assert len(flow_port.fields) > 0
