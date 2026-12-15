# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from pathlib import Path

from gems_views_builder import TaxonomyCategory, TaxonomyItem, load_taxonomy


def test_taxonomy_loads(test_dataset_dir: Path) -> None:
    taxonomy_path = test_dataset_dir / "taxonomy.yml"
    taxonomy = load_taxonomy(taxonomy_path)
    assert taxonomy.id == "my_taxonomy"
    assert taxonomy.description != ""
    assert len(taxonomy.categories) > 0


def test_taxonomy_preserves_string_scalars(tmp_path: Path) -> None:
    path = tmp_path / "taxonomy.yml"
    path.write_text("""\
taxonomy:
  id: no
  description: 001
  categories:
    - id: yes
      parent-category: no
      properties: [{id: 001}]
""")
    taxonomy = load_taxonomy(path)
    assert taxonomy.id == "no"
    assert taxonomy.description == "001"
    assert taxonomy.categories[0].id == "yes"
    assert taxonomy.categories[0].parent_category == "no"
    assert taxonomy.categories[0].properties[0].id == "001"


def test_taxonomy_categories_are_typed(test_dataset_dir: Path) -> None:
    taxonomy = load_taxonomy(test_dataset_dir / "taxonomy.yml")
    for category in taxonomy.categories:
        assert isinstance(category, TaxonomyCategory)
        assert isinstance(category.id, str)
        assert category.parent_category is None or isinstance(category.parent_category, str)


def test_taxonomy_items_are_typed(test_dataset_dir: Path) -> None:
    taxonomy = load_taxonomy(test_dataset_dir / "taxonomy.yml")
    for category in taxonomy.categories:
        for field in (
            category.variables,
            category.parameters,
            category.ports,
            category.port_field_definitions,
            category.constraints,
            category.binding_constraints,
            category.extra_outputs,
            category.properties,
        ):
            for item in field:
                assert isinstance(item, TaxonomyItem)
                assert isinstance(item.id, str)


def test_taxonomy_known_categories(test_dataset_dir: Path) -> None:
    taxonomy = load_taxonomy(test_dataset_dir / "taxonomy.yml")
    category_ids = {category.id for category in taxonomy.categories}
    for expected in ("balance", "production", "consumption", "storage"):
        assert expected in category_ids
    if test_dataset_dir.name == "test_3":
        assert "link" in category_ids
        assert "coupling" in category_ids
