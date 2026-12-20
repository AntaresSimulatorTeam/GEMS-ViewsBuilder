# Copyright 2007-2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from collections import defaultdict

from gems_craft.model.taxonomy import Taxonomy, TaxonomyCategory  # type: ignore

from gems_views_builder.input.taxonomy.taxonomy_tree import TaxonomyTree, TaxonomyTreeNode


def make_taxonomy_tree(taxonomy: Taxonomy) -> TaxonomyTree:
    taxon_tree = TaxonomyTree()
    categories_by_id = _categories_by_id(taxonomy)
    # Step 1: make neighbors
    neighbors = make_neighbors(taxonomy)  # O(n)
    # Step 2: insert nodes into the tree
    insert_nodes(categories_by_id, taxon_tree, neighbors)
    # Step 3: detect cycles
    detect_cycles(taxon_tree.root, set())
    # Step 4: enrich tree
    enrich_tree(taxon_tree.root)  # O(n)
    return taxon_tree


def insert_nodes(
    categories_by_id: dict[str, TaxonomyCategory],
    taxon_tree: TaxonomyTree,
    neighbors: dict[str | None, list[str]],
) -> None:
    for cat in get_root_categories(neighbors):  # O(1)
        node = TaxonomyTreeNode(id=cat, category=categories_by_id[cat])
        taxon_tree.root.children[cat] = node
        insert_children(neighbors, node, categories_by_id)


def insert_children(
    neighbors: dict[str | None, list[str]],
    taxon_tree_node: TaxonomyTreeNode,
    categories_by_id: dict[str, TaxonomyCategory],
) -> None:
    # Base case: if the node has no children, return
    if not neighbors[taxon_tree_node.id]:
        return

    # Recursive case: insert children
    for child in neighbors[taxon_tree_node.id]:
        child_node = TaxonomyTreeNode(id=child, category=categories_by_id[child])
        taxon_tree_node.children[child] = child_node
        insert_children(neighbors, child_node, categories_by_id)


def make_neighbors(taxonomy: Taxonomy) -> dict[str | None, list[str]]:
    neighbors: dict[str | None, list[str]] = defaultdict(list)
    for cat in taxonomy.categories:
        check_self_loop(cat.id, cat.parent_category)
        neighbors[cat.parent_category].append(cat.id)
        neighbors.setdefault(cat.id, [])
    return neighbors


def get_root_categories(neighbors: dict[str | None, list[str]]) -> list[str]:
    """
    Everything labeled as None is considered as a root category.
    Suppose we have cat1,cat2,cat3 as root categories.
    None : {cat1, cat2, cat3} -> cat1, cat2, cat3 are root categories.
    """
    return neighbors[None]


def detect_cycles(root: TaxonomyTreeNode, current_path: set[str]) -> None:
    """
    Time complexity: O(n) where n is number of categories
    Space complexity: O(log n) avg case, worst case O(n) if we skewed tree
    """
    # Base case: if the node is already in the current path, we have a cycle
    if root.id in current_path:
        raise ValueError(f"Cycle detected: {current_path}")

    current_path.add(root.id)
    for child in root.children.values():
        detect_cycles(child, current_path)
    current_path.remove(root.id)


def check_self_loop(cat_id: str, parent_cat_id: str | None) -> None:
    if parent_cat_id is not None and cat_id == parent_cat_id:
        raise ValueError(f"Category ID={cat_id} is its own parent")


def enrich_tree(node: TaxonomyTreeNode) -> set[str]:
    descendants: set[str] = set()
    for child in node.children.values():
        descendants.update(enrich_tree(child))
    node.descendants = descendants
    return {node.id} | descendants


def collect_enriched_taxon_nodes(root: TaxonomyTreeNode, nodes: dict[str, TaxonomyTreeNode]) -> None:
    """
    No need to check for self loops/cycles
    This function will be called after the tree is enriched
    """
    for child in root.children.values():
        nodes[child.id] = child
        collect_enriched_taxon_nodes(child, nodes)


def _categories_by_id(taxonomy: Taxonomy) -> dict[str, TaxonomyCategory]:
    return {category.id: category for category in taxonomy.categories}
