# mypy: ignore-errors
"""Build the full GEMS study, for GemsPy, by converting the legacy study.

AntaresLegacyModels-to-GEMS-Converter in FULL mode, then manual steps, which are not done by the
converter (README, "How the studies were generated"):
  - component ids of the areas and links without the suffixes of the converter: `fr_node` -> `fr`,
    `be_fr_link` -> `be_fr`. All the ids are then those of the Simulator, and the pipelines share the
    same view configs;
  - property `name` of the clusters and storages: the component id, as in the Simulator (`ccgt` ->
    `fr_thermal_ccgt`). With the name of the converter, GVB adds up the clusters of the same name in
    a district;
  - fast unit commitment: thermal clusters converted to `thermal_fast` (template and companion
    library in thermal_fast/), `integer-strategy: heuristic / fast` on each of these components and
    the heuristic in optim-config.yml;
  - no hydro storage in the areas without reservoir (converter #59);
  - districts: properties district_<name> on the area components, as the Simulator writes them in
    system-for-views.yml (GVB extra locations);
  - input/optim-config.yml: time scope, scenarios, weekly blocks, solver (converter #179);
  - input/taxonomy.yml: GemsPy requires it when the library declares a taxonomy.

The converter output is otherwise unchanged.

Usage: python build_gems_study.py <parent folder of the studies> <converter package folder>
Needs the converter environment (antares-to-gems on the PATH or in CONVERTER).
"""

from __future__ import annotations

import configparser
import filecmp
import os
import shutil
import subprocess
import sys
from pathlib import Path

import study_data as sd
import yaml
from build_antares_studies import LEGACY

GEMS = "gems"
# Converter templates: the objects of this study only (no run of river, no aggregated wind / solar:
# converter #183). `thermal_fast` replaces the converter's `thermal`.
MODEL_LIST = (
    "area, load, thermal_fast, thermal_must_run, renewable_production_factor, "
    "renewable_power_generation, link, st_storage, lt_storage, misc_gen"
)
FAST_MODEL = "antares_legacy_thermal_fast.thermal_fast"
FAST = Path(__file__).resolve().parent / "thermal_fast"
# suffixes that the converter templates add to the legacy ids, by model
ID_SUFFIXES = {"area": "_node", "link": "_link"}


def convert(studies: Path, library: Path, root: Path) -> None:
    conf = configparser.ConfigParser()
    conf["study"] = {
        "study_path": str(studies / LEGACY),
        "output_path": str(root),
        "lib_paths": ",".join(str(p) for p in (library, FAST / "libraries" / "antares_legacy_thermal_fast.yml")),
        "template_folder": str(FAST / "templates"),
        "mode": "full",
        "model_list": MODEL_LIST,
    }
    root.parent.mkdir(parents=True, exist_ok=True)
    ini = root.parent / f"{GEMS}.converter.ini"
    with ini.open("w") as f:
        conf.write(f)
    converter = os.environ.get("CONVERTER", "antares-to-gems")
    log = root.parent / f"{GEMS}.converter.log"
    subprocess.run([converter, "--conf", str(ini), "--logging", str(log)], check=True)
    ini.unlink()


def remove_id_suffixes(root: Path) -> None:
    """Rename the areas and links as in the Simulator: `fr_node` -> `fr`, `be_fr_link` -> `be_fr`."""
    path = root / "input" / "system.yml"
    data = yaml.safe_load(path.read_text())
    system = data["system"]
    renamed = {}
    for component in system["components"]:
        suffix = ID_SUFFIXES.get(component["model"].split(".")[1])
        if suffix:
            assert component["id"].endswith(suffix), (
                f"{component['id']}: no suffix {suffix}, is this step still needed?"
            )
            renamed[component["id"]] = component["id"].removesuffix(suffix)
            component["id"] = renamed[component["id"]]
    ids = [component["id"] for component in system["components"]]
    assert len(ids) == len(set(ids)), "two components have the same id without the suffixes"
    for connection in system["connections"]:
        for end in ("component1", "component2"):
            connection[end] = renamed.get(connection[end], connection[end])
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def align_names(root: Path) -> None:
    """Property `name` as in the Simulator, the component id: `ccgt` -> `fr_thermal_ccgt`."""
    path = root / "input" / "system.yml"
    data = yaml.safe_load(path.read_text())
    for component in data["system"]["components"]:
        for prop in component.get("properties", []):
            if prop["id"] == "name":
                assert prop["value"] != component["id"], f"{component['id']}: is this step still needed?"
                prop["value"] = component["id"]
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def add_districts(root: Path) -> None:
    path = root / "input" / "system.yml"
    data = yaml.safe_load(path.read_text())
    areas = [c for c in data["system"]["components"] if c["model"].endswith(".area")]
    members = {
        name: ([a["id"] for a in areas] if apply_filter == "add-all" else listed)
        for name, (apply_filter, listed, _, _) in sd.DISTRICTS.items()
    }
    for area in areas:
        for name in sorted(members):
            if area["id"] in members[name]:
                area.setdefault("properties", []).append({"id": f"district_{name}", "value": name})
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def set_fast_heuristic(root: Path) -> None:
    """`integer-strategy: heuristic / fast` on the thermal_fast components: GemsPy solves each week
    twice, with the minimum generation given by the heuristic in the second solve, as the legacy
    solver does in unit commitment mode `fast`."""
    path = root / "input" / "system.yml"
    data = yaml.safe_load(path.read_text())
    fast = [c for c in data["system"]["components"] if c["model"] == FAST_MODEL]
    assert fast, "no thermal_fast component"
    for component in fast:
        component["integer-strategy"] = {"id": "heuristic", "heuristic-id": "fast"}
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def drop_inactive_hydro(root: Path) -> None:
    """The converter creates a hydro storage in every area, also without reservoir (converter #59):
    capacity 0, so its level_percentage is 0/0."""
    path = root / "input" / "system.yml"
    data = yaml.safe_load(path.read_text())
    system = data["system"]
    kept = f"{sd.HYDRO['area']}_hydro_storage"
    dropped = {c["id"] for c in system["components"] if c["model"].endswith(".long_term_storage")} - {kept}
    system["components"] = [c for c in system["components"] if c["id"] not in dropped]
    system["connections"] = [c for c in system["connections"] if not dropped & {c["component1"], c["component2"]}]
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    print(f"inactive hydro storages removed: {sorted(dropped)}")


def write_optim_config(root: Path) -> None:
    """Same horizon and decomposition as the legacy study: weekly problems, solved one after the
    other, no overlap (Antares weekly optimisation), 3 scenarios, and the fast heuristic. The
    legacy heuristic raises the minimum generation and leaves the maximum unchanged
    (opt_calcul_des_pmin_MUT_MDT.cpp). GemsPy requires both outputs, so the maximum goes to an
    unused variable (README, "The fast unit commitment")."""
    inputs = [("generation_power", "variable-solution")] + [
        (p, "parameter")
        for p in (
            "cluster_max_generation",
            "min_power_per_unit",
            "max_power_per_unit",
            "min_up_duration",
            "min_down_duration",
        )
    ]
    heuristic = "".join(
        f"          - heuristic-element: {e}\n            id: {e}\n            type: {t}\n" for e, t in inputs
    )
    (root / "input" / "optim-config.yml").write_text(
        "time-scope:\n"
        f"  first-time-step: {sd.FIRST_HOUR}\n"
        f"  last-time-step: {sd.LAST_HOUR}\n"
        "scenario-scope:\n"
        "  include:\n"
        f'    - "0-{sd.N_YEARS - 1}"\n'
        "solver-options:\n"
        "  name: highs\n"
        "resolution:\n"
        "  mode: sequential-subproblems\n"
        "  block-length: 168\n"
        "  block-overlap: 0\n"
        "models:\n"
        f"  - id: {FAST_MODEL}\n"
        "    heuristics:\n"
        "      - id: fast\n"
        "        inputs:\n"
        f"{heuristic}"
        "        outputs:\n"
        "          - heuristic-element: minimum_generation_power\n"
        "            id: generation_power\n"
        "            type: variable-lower-bound\n"
        "          - heuristic-element: maximum_generation_power\n"
        "            id: heuristic_max_generation\n"
        "            type: variable-upper-bound\n"
    )


def build(parent: Path, package: Path) -> Path:
    root = parent / GEMS
    if root.exists():
        sys.exit(f"{root} already exists, remove it first")
    library = package / "libs" / "antares_historic" / "antares_legacy_models.yml"
    convert(parent, library, root)
    remove_id_suffixes(root)
    align_names(root)
    add_districts(root)
    drop_inactive_hydro(root)
    set_fast_heuristic(root)
    write_optim_config(root)
    shutil.copy(package / "taxonomies" / "antares_legacy_taxonomy_flattened.yml", root / "input" / "taxonomy.yml")
    assert filecmp.cmp(root / "input" / "model-libraries" / library.name, library, shallow=False)
    return root


if __name__ == "__main__":
    print(f"study written to {build(Path(sys.argv[1]), Path(sys.argv[2]))}")
