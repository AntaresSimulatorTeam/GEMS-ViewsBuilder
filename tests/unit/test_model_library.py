# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from pathlib import Path

import pytest

from gems_views_builder import (
    ModelPortSchema,
    ParameterSchema,
    VariableSchema,
)
from gems_views_builder.input.library import create_lib_from_yml
from gems_views_builder.input.load import load_lib_file


def test_load_model_library_taxonomy_categories(test_dataset_dir: Path) -> None:
    library_path = test_dataset_dir / "libraries" / "library.yml"
    library = create_lib_from_yml(load_lib_file(library_path))

    for taxonomy_category in library.taxon_by_model.values():
        assert taxonomy_category is not None
        assert isinstance(taxonomy_category, str)


def test_model_library_unknown_model_has_no_taxon(test_dataset_dir: Path) -> None:
    library_path = test_dataset_dir / "libraries" / "library.yml"
    library = create_lib_from_yml(load_lib_file(library_path))
    assert "unknown_model" not in library.taxon_by_model


def test_model_library_generator_model_loaded(test_dataset_dir: Path) -> None:
    library_path = test_dataset_dir / "libraries" / "library.yml"
    library = create_lib_from_yml(load_lib_file(library_path))
    generator = next((model for model in library.models if model.id == "generator"), None)
    if generator is None:
        pytest.skip("No 'generator' model in this dataset's library")
    assert len(generator.parameters) > 0
    assert all(isinstance(p, ParameterSchema) for p in generator.parameters)
    assert len(generator.variables) > 0
    assert all(isinstance(v, VariableSchema) for v in generator.variables)
    assert len(generator.ports) > 0
    assert all(isinstance(p, ModelPortSchema) for p in generator.ports)
    assert len(generator.port_field_definitions) > 0
    assert len(generator.objective_contributions) > 0
    assert len(generator.constraints) > 0
