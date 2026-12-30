# mypy: ignore-errors
"""Build the legacy and hybrid studies (antares_craft, study version 10.2).

  legacy   all objects legacy
  hybrid   the same legacy part, with six objects (peaker, battery, solar farm, must-run CHP, misc.
           generation, hydro reservoir) as GEMS components of antares_legacy_models: input/system.yml,
           input/optim-config.yml, input/data-series/ and input/model-libraries/

Usage: python build_antares_studies.py <parent folder of the studies> <antares_legacy_models.yml>
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import study_data as sd

LEGACY = "legacy"
HYBRID = "hybrid"
AUTHOR = "GEMS-ViewsBuilder functional tests"
CREATED = 1798016400  # fixed, so that a rebuild gives the same file


def neutral_metadata(root: Path) -> None:
    """antares_craft writes the name of the OS user and the current time in study.antares."""
    path = root / "study.antares"
    text = path.read_text()
    for key, value in {"author": AUTHOR, "editor": AUTHOR, "created": CREATED, "lastsave": CREATED}.items():
        text, count = re.subn(rf"(?m)^{key} = .*$", f"{key} = {value}", text)
        assert count == 1, f"{key} not found once in {path}"
    path.write_text(text)


def param(pid: str, value, time_dep: bool = False, scenario_dep: bool = False) -> str:
    return (
        f"        - id: {pid}\n          time-dependent: {str(time_dep).lower()}\n"
        f"          scenario-dependent: {str(scenario_dep).lower()}\n          value: {value}\n"
    )


def component(cid: str, model: str, params: dict, props: dict, series: dict | None = None) -> str:
    s = f"    - id: {cid}\n      model: antares_legacy_models.{model}\n      parameters:\n"
    s += "".join(param(k, v) for k, v in params.items())
    s += "".join(param(k, v, time_dep=True) for k, v in (series or {}).items())
    s += "      properties:\n" + "".join(f"        - id: {k}\n          value: {v}\n" for k, v in props.items())
    return s


def add_gems_objects(root: Path, solar_profile, chp_profile) -> None:
    """The six objects as GEMS components (hybrid study), with the unmodified production library."""
    inp = root / "input"
    (inp / "data-series").mkdir(exist_ok=True)
    sd.np.savetxt(inp / "data-series" / "de_solar_farm_profile.csv", solar_profile, fmt="%.0f")
    sd.np.savetxt(inp / "data-series" / "de_chp_availability.csv", chp_profile, fmt="%.0f")
    sd.np.savetxt(
        inp / "data-series" / "fr_hydro_inflows.csv", sd.np.full(sd.H, sd.HYDRO["daily_inflow"] / 24), fmt="%.0f"
    )
    misc = sd.misc_gen_matrix()
    for j, name in enumerate(sd.MISC_GEN["columns"]):
        sd.np.savetxt(inp / "data-series" / f"be_misc_{name}.csv", misc[:, j], fmt="%.0f")
    (inp / "optim-config.yml").write_text("models: []\n")

    p, b, s = sd.PEAKER, sd.BATTERY, sd.SOLAR_FARM
    peaker = {
        "cluster_min_gen_modulation": 0,
        "cluster_max_generation": p["units"] * p["capacity"],
        "min_power_per_unit": 0,
        "max_power_per_unit": p["capacity"],
        "generation_cost": p["cost"],
        "market_bid_cost": p["cost"],
        "startup_cost": 0,
        "fixed_cost": 0,
        "min_up_duration": 1,
        "min_down_duration": 1,
        "num_units": p["units"],
        "spinning": 0,
        "co2_emissions_rate": p["co2"],
        "nox_emissions_rate": p["nox"],
        **{
            f"{e}_emissions_rate": 0
            for e in ("nh3", "so2", "pm2_5", "pm5", "pm10", "nmvoc", "op1", "op2", "op3", "op4", "op5")
        },
    }
    battery = {
        "reservoir_capacity": b["capacity"],
        "nominal_injection_capacity": b["injection"],
        "nominal_withdrawal_capacity": b["withdrawal"],
        "injection_efficiency": b["efficiency"],
        "withdrawal_efficiency": b["efficiency"],
        "lower_rule_curve": 0,
        "upper_rule_curve": 1,
        "max_injection_modulation": 1,
        "max_withdrawal_modulation": 1,
        "inflows": 0,
        "initial_level": b["initial_level"],
        "injection_cost": 0,
        "withdrawal_cost": 0,
        "level_cost": 0,
        "is_overflow_allowed": 0,
        "is_injection_variation_penalized": 0,
        "is_withdrawal_variation_penalized": 0,
        "injection_variation_penalty": 0,
        "withdrawal_variation_penalty": 0,
        "overflow_cost": 0,
        "is_initial_level_optimized": 0,
    }
    solar = {"nominal_capacity": s["capacity"], "num_units": 1}

    m, y = sd.MUST_RUN, sd.HYDRO
    chp = {
        "cluster_min_gen_modulation": 0,
        "min_power_per_unit": 0,
        "max_power_per_unit": m["capacity"],
        "generation_cost": m["cost"],
        "market_bid_cost": m["cost"],
        "startup_cost": m["startup"],
        "fixed_cost": m["fixed"],
        "min_up_duration": 1,
        "min_down_duration": 1,
        "num_units": m["units"],
        "spinning": 0,
        "co2_emissions_rate": m["co2"],
        "nox_emissions_rate": m["nox"],
        **{k: v for k, v in peaker.items() if k.endswith("_emissions_rate") and k[:3] not in ("co2", "nox")},
    }
    hydro = {
        "reservoir_capacity": y["capacity"],
        "nominal_pumping_capacity": y["pumping"],
        "nominal_generation_capacity": y["generation"],
        "minimum_generation": 0,
        "pumping_efficiency": y["efficiency"],
        "lower_rule_curve": y["level"],
        "upper_rule_curve": y["level"],
        "initial_and_final_level": y["level"],
        "overflow_cost": 0,
    }

    system = f"system:\n  id: {HYBRID}\n  model-libraries: antares_legacy_models\n\n  components:\n"
    system += component(
        "fr_gems_peaker", "thermal", peaker, {"carrier": "electricity", "technology": "gas", "name": "fr_gems_peaker"}
    )
    system += component(
        "be_gems_battery",
        "short_term_storage",
        battery,
        {"carrier": "electricity", "technology": "battery", "name": "be_gems_battery"},
    )
    system += component(
        "de_gems_solar_farm",
        "renewable",
        solar,
        {"carrier": "electricity", "technology": "solar pv", "name": "de_gems_solar_farm"},
        series={"available_power": "de_solar_farm_profile"},
    )
    system += component(
        "de_gems_chp",
        "thermal_must_run",
        chp,
        {"carrier": "electricity", "technology": "mixed fuel", "name": "de_gems_chp"},
        series={"available_power": "de_chp_availability"},
    )
    system += component(
        "fr_gems_hydro", "long_term_storage", hydro, {"carrier": "electricity"}, series={"inflows": "fr_hydro_inflows"}
    )  # a series: a constant would give undated H_INFL rows
    connections = [("de_gems_chp", m["area"]), ("fr_gems_hydro", y["area"])]
    for name in sd.MISC_GEN["columns"]:
        kind = name if name in ("pumped_storage_power", "rest_world") else "misc_ndg"
        system += component(
            f"be_gems_{name}",
            "miscellaneous_generation",
            {},
            {"carrier": "electricity", "technology": name, "miscellaneous_type": kind},
            series={"available_power": f"be_misc_{name}"},
        )
        connections.append((f"be_gems_{name}", sd.MISC_GEN["area"]))
    system += (
        "\n  area-connections:\n"
        f"    - component: fr_gems_peaker\n      port: balance_port\n      area: {p['area']}\n"
        f"    - component: be_gems_battery\n      port: balance_port\n      area: {b['area']}\n"
        f"    - component: de_gems_solar_farm\n      port: balance_port\n      area: {s['area']}\n"
    )
    system += "".join(f"    - component: {c}\n      port: balance_port\n      area: {a}\n" for c, a in connections)
    (inp / "system.yml").write_text(system)


def build(parent: Path, library: Path, name: str) -> Path:
    if (parent / name).exists():
        sys.exit(f"{parent / name} already exists, remove it first")
    sd.reset_rng()
    root = sd.build_legacy_base(parent, name)
    # drawn after the legacy series, in both studies
    profile, chp_profile = sd.solar_farm_profile(), sd.must_run_profile()
    if name == LEGACY:
        sd.add_legacy_objects(root, profile, chp_profile)
    else:
        add_gems_objects(root, profile, chp_profile)
        (root / "input" / "model-libraries").mkdir(exist_ok=True)
        shutil.copy(library, root / "input" / "model-libraries" / "antares_legacy_models.yml")
    neutral_metadata(root)
    return root


if __name__ == "__main__":
    for study_name in (LEGACY, HYBRID):
        print(f"study written to {build(Path(sys.argv[1]), Path(sys.argv[2]), study_name)}")
