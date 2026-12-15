# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from pathlib import Path

import pytest
from gems_craft.model.parsing import ModelSchema  # type: ignore

from gems_views_builder.input.library import create_lib_from_yml, load_lib_file, load_yml_libs
from gems_views_builder.multiple_files_collector import collect_yml_from_dir

LIBRARY_YAML_1 = """\
library:
  id: library_1
  models:
    - id: generator
      taxonomy-category: production
"""

LIBRARY_YAML_2 = """\
library:
  id: library_2
  models:
    - id: generator
      taxonomy-category: production
"""


def test_collect_files_raises_when_no_yml_files(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="No files matched global pattern"):
        collect_yml_from_dir(tmp_path)


def test_collect_libraries(tmp_path: Path) -> None:
    (tmp_path / "library_1.yml").write_text(LIBRARY_YAML_1)
    (tmp_path / "library_2.yml").write_text(LIBRARY_YAML_2)
    lib_files = collect_yml_from_dir(tmp_path)
    assert len(lib_files) == 2
    assert {path.name for path in lib_files} == {"library_1.yml", "library_2.yml"}


def test_load_multiple_libs(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "library_1.yml").write_text(LIBRARY_YAML_1)
    (tmp_path / "library_2.yml").write_text(LIBRARY_YAML_2)

    # Act
    yml_libs = load_yml_libs(collect_yml_from_dir(tmp_path))
    libs = [create_lib_from_yml(yml_lib) for yml_lib in yml_libs]

    # Assert
    assert len(libs) == 2
    assert {lib.id for lib in libs} == {"library_1", "library_2"}


def test_library_fully_loaded(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "test.yml").write_text(LIBRARY_YAML_1)

    # Act
    yml_lib = load_yml_libs(collect_yml_from_dir(tmp_path))[0]
    lib = create_lib_from_yml(yml_lib)

    # Assert
    assert lib.id == "library_1"
    assert lib.models == [ModelSchema(id="generator", taxonomy_category="production")]
    assert lib.taxon_by_model == {"generator": "production"}


def test_library_preserves_string_scalars(tmp_path: Path) -> None:
    path = tmp_path / "library.yml"
    path.write_text("""\
library:
  id: no
  dependencies: [001, yes]
  version: 001
  models:
    - id: 001
      variables:
        - id: no
          lower-bound: 001
          time-dependent: no
""")
    library = load_lib_file(path)
    assert library.id == "no"
    assert library.dependencies == ["001", "yes"]
    assert library.version == "001"
    assert library.models[0].id == "001"
    assert library.models[0].variables[0].lower_bound == "001"
    assert library.models[0].variables[0].time_dependent is False
