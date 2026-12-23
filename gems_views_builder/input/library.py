# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Model library YAML with explicit local models"""

from typing import cast

from gems_craft.model.parsing import LibrarySchema  # type: ignore


class Library(LibrarySchema):  # type: ignore[misc]
    """
    library .yml representation with taxonomy indexes.
    Loads via GemsPy parsing types; builds taxonomy indexes for metric structure tables.
    """

    taxon_by_model: dict[str, str]


def create_lib_from_yml(yml_lib: LibrarySchema) -> Library:
    return cast(
        Library,
        Library.model_validate(
            {
                **yml_lib.model_dump(),
                "taxon_by_model": {
                    model.id: model.taxonomy_category for model in yml_lib.models if model.taxonomy_category
                },
            }
        ),
    )


def associate_models_with_a_taxon(libraries: list[Library]) -> dict[str, str]:
    taxon_by_model: dict[str, str] = {}
    for library in libraries:
        for model_id, taxon in library.taxon_by_model.items():
            taxon_by_model[f"{library.id}.{model_id}"] = taxon
    return taxon_by_model
