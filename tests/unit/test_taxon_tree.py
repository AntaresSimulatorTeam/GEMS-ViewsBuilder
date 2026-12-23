# Copyright 2007-2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0


from pathlib import Path

import pytest
from gems_craft.model.taxonomy import Taxonomy, TaxonomyCategory, load_taxonomy  # type: ignore

from gems_views_builder.input.taxonomy.taxonomy_tree import TaxonomyTreeNode
from gems_views_builder.input.taxonomy.taxonomy_utils import (
    collect_enriched_taxon_nodes,
    enrich_tree,
    make_neighbors,
    make_taxonomy_tree,
)

TAXONOMY = """
taxonomy:
  id: test_tax
  description: "A simple taxonomy with id and parent_category for 5 categories"

  categories:
    - id: energy
      parent_category: null

    - id: production
      parent_category: energy

    - id: consumption
      parent_category: energy

    - id: balance
"""
TAXONOMY_WITH_SELF_LOOP = """
taxonomy:
  id: test_tax
  description: "A simple taxonomy with a self loop"

  categories:
    - id: energy
      parent_category: energy
"""

EXPECTED_NEIGHBORS = {
    "energy": ["production", "consumption"],
    "balance": [],
    "production": [],
    "consumption": [],
    None: ["energy", "balance"],
}


def _categories_by_id(taxonomy: Taxonomy) -> dict[str, TaxonomyCategory]:
    return {category.id: category for category in taxonomy.categories}


def test_make_neighbors(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "taxonomy.yml").write_text(TAXONOMY)
    taxonomy = load_taxonomy(tmp_path / "taxonomy.yml")

    # Act
    neighbors = make_neighbors(taxonomy)

    # Assert
    assert neighbors == EXPECTED_NEIGHBORS


def test_make_neighbors_fails_on_self_loop(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "taxonomy.yml").write_text(TAXONOMY_WITH_SELF_LOOP)
    taxonomy = load_taxonomy(tmp_path / "taxonomy.yml")

    # Act + Assert
    with pytest.raises(ValueError):
        make_neighbors(taxonomy)


def test_make_taxonomy_tree(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "taxonomy.yml").write_text(TAXONOMY)
    taxonomy = load_taxonomy(tmp_path / "taxonomy.yml")
    categories = _categories_by_id(taxonomy)

    # Act
    taxonomy_tree = make_taxonomy_tree(taxonomy)

    # Assert
    assert taxonomy_tree.root.id == "root"
    assert taxonomy_tree.root.children == {
        "energy": TaxonomyTreeNode(
            id="energy",
            category=categories["energy"],
            children={
                "production": TaxonomyTreeNode(id="production", category=categories["production"]),
                "consumption": TaxonomyTreeNode(id="consumption", category=categories["consumption"]),
            },
            descendants={"production", "consumption"},
        ),
        "balance": TaxonomyTreeNode(id="balance", category=categories["balance"]),
    }
    assert taxonomy_tree.root.children["energy"].children["production"].children == {}
    assert taxonomy_tree.root.children["energy"].children["consumption"].children == {}
    assert taxonomy_tree.root.children["balance"].children == {}


def test_enrich_tree(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "taxonomy.yml").write_text(TAXONOMY)
    taxonomy = load_taxonomy(tmp_path / "taxonomy.yml")
    taxonomy_tree = make_taxonomy_tree(taxonomy)

    # Act
    enrich_tree(taxonomy_tree.root)

    # Assert
    assert taxonomy_tree.root.descendants == {"energy", "production", "consumption", "balance"}
    assert taxonomy_tree.root.children["energy"].descendants == {"production", "consumption"}
    assert taxonomy_tree.root.children["energy"].children["production"].descendants == set()
    assert taxonomy_tree.root.children["energy"].children["consumption"].descendants == set()
    assert taxonomy_tree.root.children["balance"].descendants == set()


def test_collect_nodes(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "taxonomy.yml").write_text(TAXONOMY)
    taxonomy = load_taxonomy(tmp_path / "taxonomy.yml")
    taxonomy_tree = make_taxonomy_tree(taxonomy)

    # Act
    nodes: dict[str, TaxonomyTreeNode] = {}
    collect_enriched_taxon_nodes(taxonomy_tree.root, nodes)
    node_ids = [node.id for node in nodes.values()]
    expected_node_ids = ["energy", "production", "consumption", "balance"]

    # Assert
    assert node_ids == expected_node_ids
