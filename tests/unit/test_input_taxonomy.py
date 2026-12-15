# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from pathlib import Path

from gems_views_builder import load_taxonomy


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
