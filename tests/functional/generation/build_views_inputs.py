# mypy: ignore-errors
"""Write the inputs of GEMS-ViewsBuilder in the folder views/ of each study. The studies have the same
files, so that each one is self-contained; scripts/check_studies.py checks that they are identical.

  libraries/, taxonomy.yml, catalogs/   production files of the converter package, unchanged
                                        (taxonomy.yml is its flattened taxonomy, GVB #54). Not written
                                        when the study already has them in input/: the library in
                                        hybrid and gems, the taxonomy in gems
  view-configs/                         the five view configs the Simulator writes for the legacy study
                                        from its output settings, and the converter's two digest ones
                                        with the districts as extra locations. Valid for the GEMS study
                                        too, since build_gems_study.py gives it the Simulator's ids
  calendar.csv                          one row per hour from the start of the year; the hours before
                                        the simulated period have block -1, which matches no row of the
                                        simulation tables (GVB requires indices 0..N-1)

Usage: python build_views_inputs.py <converter package> <legacy study output> <parent folder of the studies>
"""

from __future__ import annotations

import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

import study_data as sd

SIMULATOR_VIEW_CONFIGS = ("area", "link", "thermal", "sts", "renewable")


def write_view_configs(package: Path, solver_views: Path, target: Path) -> None:
    target.mkdir()
    for name in SIMULATOR_VIEW_CONFIGS:
        shutil.copyfile(solver_views / f"view_config_{name}.yml", target / f"view_config_{name}.yml")
    digests = package / "views_config"
    key = "    extra-locations:\n"
    area = (digests / "view_config_digest_area.yml").read_text()
    assert area.count(key) == 1, "extra-locations not found once in the area digest"
    area = area.replace(key, key + "".join(f"      - id: district_{d}\n" for d in sorted(sd.DISTRICTS)))
    (target / "view_config_digest_area.yml").write_text(area)
    shutil.copyfile(digests / "view_config_digest_link.yml", target / "view_config_digest_link.yml")


def write_calendar(target: Path) -> None:
    start = datetime.fromisoformat(sd.START_DATE)
    lines = ["absolute_time_index,block,granular_date"]
    for hour in range(sd.LAST_HOUR + 1):
        block = (hour - sd.FIRST_HOUR) // 168 if hour >= sd.FIRST_HOUR else -1
        lines.append(f"{hour},{block},{start + timedelta(hours=hour)}")
    target.write_text("\n".join(lines) + "\n")


def main(package: Path, output: Path, studies: Path) -> None:
    for study in ("legacy", "hybrid", "gems"):
        views = studies / study / "views"
        (views / "catalogs").mkdir(parents=True)
        for catalog in sorted((package / "catalogs").glob("antares_legacy_*.yml")):
            shutil.copyfile(catalog, views / "catalogs" / catalog.name)
        write_view_configs(package, output / "views/input", views / "view-configs")
        write_calendar(views / "calendar.csv")
        if study != "gems":
            shutil.copyfile(package / "taxonomies/antares_legacy_taxonomy_flattened.yml", views / "taxonomy.yml")
        if study == "legacy":
            (views / "libraries").mkdir()
            library = "antares_legacy_models.yml"
            shutil.copyfile(package / "libs/antares_historic" / library, views / "libraries" / library)
        print(f"written: {views}")


if __name__ == "__main__":
    main(*(Path(a) for a in sys.argv[1:4]))
