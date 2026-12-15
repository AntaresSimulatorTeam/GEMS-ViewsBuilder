# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from io import StringIO
from pathlib import Path

import yaml
from gems_craft.study.parsing import SystemSchema, parse_yaml_system  # type: ignore

from gems_views_builder.input.catalog import load_catalog
from gems_views_builder.input.library import load_yml_libs
from gems_views_builder.input.system import load_system
from gems_views_builder.input.yaml_loader import load_schema_yaml
from gems_views_builder.multiple_files_collector import collect_yml_from_dir


def test_input_system_using(test_dataset_dir: Path) -> None:
    input_system_path = test_dataset_dir / "system.yml"
    assert input_system_path.exists(), f"System file not found: {input_system_path}"
    with open(input_system_path, encoding="utf-8") as f:
        input_system = parse_yaml_system(f)
    assert input_system is not None
    assert isinstance(input_system, SystemSchema)


def test_system_exposes_components_and_connections(test_dataset_dir: Path) -> None:
    library_dir = test_dataset_dir / "libraries"
    system = load_system(test_dataset_dir / "system.yml", load_yml_libs(collect_yml_from_dir(library_dir)))
    assert len(system.components) > 0
    assert isinstance(system.connections, list)


def make_system_with_no_param(src: Path, dest: Path) -> Path:
    yml_system = yaml.safe_load(src.read_text(encoding="utf-8"))
    for component in yml_system["system"]["components"]:
        component.pop("parameters", None)
    dest.write_text(yaml.safe_dump(yml_system), encoding="utf-8")
    return dest


def test_load_system_tolerates_missing_component_parameters(test_dataset_dir: Path, tmp_path: Path) -> None:
    yml_libs = load_yml_libs(collect_yml_from_dir(test_dataset_dir / "libraries"))
    system = load_system(test_dataset_dir / "system.yml", yml_libs)

    system_no_params_file = make_system_with_no_param(
        test_dataset_dir / "system.yml", tmp_path / "system_no_params.yml"
    )
    system_no_params = load_system(
        system_no_params_file,
        yml_libs,
    )

    assert {c.id for c in system_no_params.components} == {c.id for c in system.components}
    assert len(system_no_params.connections) == len(system.connections)


def test_system_property_matches_catalog_filter(tmp_path: Path) -> None:
    library = tmp_path / "library.yml"
    library.write_text("""\
library:
  id: lib
  models:
    - id: model
      properties: [{id: district}]
""")
    system_file = tmp_path / "system.yml"
    system_file.write_text("""\
system:
  components:
    - id: component
      model: lib.model
      properties: [{id: district, value: no}]
""")
    catalog_file = tmp_path / "catalog.yml"
    catalog_file.write_text("""\
catalog:
  id: catalog
  taxonomy: taxonomy
  location: {taxonomy-category: location}
  metrics-definition:
    - id: metric
      terms: []
      terms-operator: sum
      time-operator: sum
      filter: {key: district, value: no}
""")
    system = load_system(system_file, load_yml_libs([library]))
    catalog = load_catalog(catalog_file)
    filter_property = catalog.metrics["metric"].filter
    assert filter_property is not None
    assert system.components[0].properties["district"] == filter_property.value == "no"


def test_system_parameter_preserves_numeric_and_boolean_types() -> None:
    raw = load_schema_yaml(
        StringIO("""\
system:
  components:
    - id: 001
      model: lib.model
      parameters:
        - id: no
          value: 12.5
          time-dependent: no
"""),
        "system",
        SystemSchema,
    )
    component = SystemSchema.model_validate(raw["system"]).components[0]
    assert component.id == "001"
    assert component.parameters is not None
    parameter = component.parameters[0]
    assert parameter.id == "no"
    assert parameter.value == 12.5
    assert isinstance(parameter.value, float)
    assert parameter.time_dependent is False
