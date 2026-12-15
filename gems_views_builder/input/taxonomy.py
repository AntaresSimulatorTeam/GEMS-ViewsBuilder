# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Load a taxonomy using its GemsPy schema."""

from pathlib import Path

from gems_craft.model.taxonomy import Taxonomy, TaxonomySchema  # type: ignore

from gems_views_builder.input.yaml_loader import load_schema_yaml


def load_taxonomy(taxonomy_file: Path) -> Taxonomy:
    with open(taxonomy_file, encoding="utf-8") as f:
        raw = load_schema_yaml(f, "taxonomy", TaxonomySchema)
    if "taxonomy" not in raw:
        raise ValueError(f"Missing 'taxonomy' key at root of {taxonomy_file}")
    data = TaxonomySchema.model_validate(raw["taxonomy"])
    return Taxonomy(id=data.id, description=data.description, categories=data.categories)
