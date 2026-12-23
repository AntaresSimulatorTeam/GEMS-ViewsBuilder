# mypy: ignore-errors
"""Definition of the reference study: series, objects, output settings.

The three versions (legacy, hybrid, gems) describe the same system. This module builds the legacy
part common to the legacy and hybrid studies, and adds the six objects that the hybrid study models
in GEMS as legacy objects. Together the studies have at least one component of each of the 9 models
of antares_legacy_models (checked by scripts/check_model_coverage.py).

The series are synthetic, drawn with a fixed seed. Call `reset_rng()` before building each study: a
second study built in the same process would otherwise get other series.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from antares.craft import (
    AdvancedParametersUpdate,
    AreaProperties,
    BuildingMode,
    FilterOption,
    GeneralParametersUpdate,
    HydroPropertiesUpdate,
    LinkProperties,
    Mode,
    OptimizationParametersUpdate,
    RenewableClusterGroup,
    RenewableClusterProperties,
    RenewableGenerationModeling,
    STStorageGroup,
    STStorageProperties,
    StudySettingsUpdate,
    ThematicTrimmingParameters,
    ThermalClusterGroup,
    ThermalClusterProperties,
    TimeSeriesInterpretation,
    create_study_local,
    read_study_local,
)

N_YEARS = 3
H = 8760
# Simulated weeks: 5 to 7 of the year (Monday 29 January to Sunday 18 February, days 29 to 49).
# The cold spell of these weeks gives loss of load and peaker hours; every link is congested in both
# directions, and the period contains a change of month.
FIRST_WEEK = 5
N_WEEKS = 3
FIRST_DAY = 7 * (FIRST_WEEK - 1) + 1  # 1-based, as simulation.start
LAST_DAY = FIRST_DAY + 7 * N_WEEKS - 1
FIRST_HOUR = 24 * (FIRST_DAY - 1)  # 0-based, as absolute_time_index
LAST_HOUR = 24 * LAST_DAY - 1
SEED = 2029
RNG = np.random.default_rng(SEED)
hours = np.arange(H)
START_DATE = "2029-01-01 00:00:00"  # date of hour 0 in the calendar: a Monday, as in the study settings
doy = hours / 24.0
hod = hours % 24


def reset_rng() -> None:
    global RNG
    RNG = np.random.default_rng(SEED)


# --------------------------------------------------------------------------------------- series
def load_series(mean: float, seasonal_amp: float) -> pd.DataFrame:
    """Winter-peaking load with a daily shape; each MC year has its own cold spell."""
    daily = 0.88 + 0.10 * np.sin((hod - 7) / 24 * 2 * np.pi) + 0.06 * np.exp(-((hod - 19) ** 2) / 4)
    weekly = np.where((hours // 24) % 7 >= 5, 0.92, 1.0)
    cols = []
    for y in range(N_YEARS):
        seasonal = 1 + seasonal_amp * np.cos(2 * np.pi * (doy - 15) / 365)
        spell_centre = RNG.uniform(10, 50)  # cold spell in January / February
        cold = 1 + (0.06 + 0.04 * y) * np.exp(-((doy - spell_centre) ** 2) / 20)
        noise = 1 + 0.02 * RNG.standard_normal(H)
        cols.append(mean * seasonal * daily * weekly * cold * noise)
    return pd.DataFrame(np.column_stack(cols)).round(0)


def wind_factor(mean: float) -> pd.DataFrame:
    """AR(1) wind load factor, windier in winter."""
    cols = []
    for _ in range(N_YEARS):
        x = np.zeros(H)
        eps = RNG.standard_normal(H)
        for t in range(1, H):
            x[t] = 0.97 * x[t - 1] + 0.25 * eps[t]
        seasonal = 1 + 0.35 * np.cos(2 * np.pi * (doy - 15) / 365)
        f = mean * seasonal * np.exp(0.45 * x - 0.1)
        cols.append(np.clip(f, 0.01, 0.95))
    return pd.DataFrame(np.column_stack(cols)).round(4)


def solar_factor(peak: float) -> pd.DataFrame:
    """Daylight bell, longer days in summer, daily cloudiness."""
    cols = []
    for _ in range(N_YEARS):
        day_len = 12 + 4 * np.cos(2 * np.pi * (doy - 172) / 365)
        sunrise = 12 - day_len / 2
        x = (hod + 0.5 - sunrise) / day_len
        bell = np.where((x > 0) & (x < 1), np.sin(np.pi * np.clip(x, 0, 1)), 0.0)
        season = 0.55 + 0.45 * np.cos(2 * np.pi * (doy - 172) / 365)
        clouds = np.repeat(RNG.uniform(0.35, 1.0, 365), 24)[:H]
        cols.append(np.clip(peak * bell * season * clouds, 0, 1))
    return pd.DataFrame(np.column_stack(cols)).round(4)


def availability(units: int, capacity: float, summer_maintenance: float, forced_rate: float) -> pd.DataFrame:
    """Available power: summer maintenance plus random daily forced outages."""
    cols = []
    for _ in range(N_YEARS):
        maint = 1 - summer_maintenance * np.exp(-((doy - 200) ** 2) / 1800)
        daily_out = np.repeat(RNG.binomial(units, forced_rate, 365), 24)[:H]
        avail = np.clip(units * maint - daily_out, 0, units) * capacity
        cols.append(avail)
    return pd.DataFrame(np.column_stack(cols)).round(0)


def const(value: float, n: int = 1) -> pd.DataFrame:
    return pd.DataFrame(np.full((H, n), value))


def solar_farm_profile() -> np.ndarray:
    """The solar farm's own profile (MW), drawn after the legacy series. Whole MW: the legacy
    solver reads renewable series as integers in power-generation mode, so the three studies use
    the same rounded profile."""
    return np.round(solar_factor(0.9)[0].to_numpy() * 2500)


def must_run_profile() -> np.ndarray:
    """Availability (MW) of the must-run cluster, drawn after the solar farm profile."""
    m = MUST_RUN
    return availability(m["units"], m["capacity"], 0.10, 0.10)[0].to_numpy()


def misc_gen_matrix() -> np.ndarray:
    """The 8 columns of misc. generation (whole MW), in the order of the legacy file: CHP, biomass,
    biogas, waste, geothermal, other, pumped storage (pumps at night, generates in the evening),
    rest of the world (export)."""
    columns = [np.full(H, float(v)) for v in (40, 20, 10, 15, 5, 10)]
    columns.append(np.where(hod < 6, -100.0, np.where((hod >= 18) & (hod < 21), 100.0, 0.0)))
    columns.append(np.full(H, -50.0))
    return np.column_stack(columns)


# -------------------------------------------------------------------------------------- objects
# name, group, units, MW per unit, marginal cost, co2 t/MWh, nox, min stable, maintenance, forced
THERMAL = {
    "fr": [
        ("nuclear", ThermalClusterGroup.NUCLEAR, 40, 1300, 9.0, 0.0, 0.0, 400, 0.30, 0.04),
        ("ccgt", ThermalClusterGroup.GAS, 12, 450, 62.0, 0.36, 0.25, 180, 0.05, 0.05),
        ("oil", ThermalClusterGroup.OIL, 6, 200, 160.0, 0.78, 0.9, 0, 0.0, 0.08),
    ],
    "be": [
        ("nuclear", ThermalClusterGroup.NUCLEAR, 4, 1000, 11.0, 0.0, 0.0, 300, 0.25, 0.05),
        ("ccgt", ThermalClusterGroup.GAS, 14, 400, 66.0, 0.37, 0.25, 160, 0.05, 0.05),
    ],
    "de": [
        ("lignite", ThermalClusterGroup.LIGNITE, 18, 1000, 34.0, 1.10, 0.8, 400, 0.10, 0.06),
        ("hard_coal", ThermalClusterGroup.HARD_COAL, 20, 800, 46.0, 0.90, 0.7, 300, 0.10, 0.06),
        ("ccgt", ThermalClusterGroup.GAS, 50, 450, 70.0, 0.36, 0.25, 180, 0.05, 0.05),
        ("ocgt", ThermalClusterGroup.GAS, 10, 250, 115.0, 0.55, 0.35, 0, 0.0, 0.07),
    ],
}

# name, group, MW, kind (wind mean / solar peak)
RENEWABLES = {
    "fr": [
        ("wind_onshore", RenewableClusterGroup.WIND_ON_SHORE, 20000, ("wind", 0.27)),
        ("solar_pv", RenewableClusterGroup.PV_SOLAR, 15000, ("solar", 0.85)),
    ],
    "be": [
        ("wind_offshore", RenewableClusterGroup.WIND_OFF_SHORE, 3000, ("wind", 0.40)),
        ("solar_pv", RenewableClusterGroup.PV_SOLAR, 6000, ("solar", 0.80)),
    ],
    "de": [
        ("wind_onshore", RenewableClusterGroup.WIND_ON_SHORE, 60000, ("wind", 0.24)),
        ("wind_offshore", RenewableClusterGroup.WIND_OFF_SHORE, 8000, ("wind", 0.42)),
    ],
}

LOAD = {"fr": (50000, 0.25), "be": (10000, 0.15), "de": (55000, 0.12)}

# area_from, area_to, NTC MW, hurdle cost EUR/MWh
LINKS = [("be", "fr", 3000, 0.0), ("be", "de", 2000, 0.0), ("de", "fr", 3000, 0.5)]

# The six objects that the hybrid study models in GEMS
PEAKER = dict(area="fr", name="peaker", units=2, capacity=300, cost=135.0, co2=0.5, nox=0.3)
BATTERY = dict(
    area="be", name="battery", injection=1000, withdrawal=1000, capacity=4000, efficiency=0.92, initial_level=0.5
)
SOLAR_FARM = dict(area="de", name="solar_farm", capacity=2500)
# One object for each model that the other objects do not use: thermal_must_run,
# miscellaneous_generation, long_term_storage.
MUST_RUN = dict(area="de", name="chp", units=4, capacity=500, cost=40.0, co2=0.45, nox=0.4, startup=20000.0, fixed=1.0)
MISC_GEN = dict(
    area="be",
    columns=[
        "combined_heat_power",
        "biomass",
        "biogas",
        "waste",
        "geothermal",
        "other",
        "pumped_storage_power",
        "rest_world",
    ],
)
# Hydro set so that the legacy heuristic does nothing: constant inflows, no load following and the
# three rule curves at the same constant level. The weekly energy is then the weekly inflow, which
# is what long_term_storage imposes (same level at both ends of the week). Any other setting would
# compare two different models (converter #178).
HYDRO = dict(area="fr", generation=500, pumping=200, capacity=50000, efficiency=0.75, level=0.5, daily_inflow=2400)

# Legacy output settings. The solver (Antares_Simulator #4040) derives the GVB view configs
# (views/input/view_config_{area,link,thermal,sts,renewable}.yml) from them:
#   geographic trimming -> which `<granularity>_ind` / `<granularity>_all` patterns exist and their
#                          `location-filter`; thematic trimming -> which metrics are selected.
h, d, w, m, a = (
    FilterOption.HOURLY,
    FilterOption.DAILY,
    FilterOption.WEEKLY,
    FilterOption.MONTHLY,
    FilterOption.ANNUAL,
)
ALL = {h, d, w, m, a}
AREA_FILTERS = {"fr": (ALL, {d, m, a}), "be": ({d, m, a}, {h, a}), "de": ({w, a}, {a})}
LINK_FILTERS = {("be", "fr"): (ALL, ALL), ("be", "de"): ({a}, {a}), ("de", "fr"): ({m, a}, {h, m})}
DISTRICTS = {
    "west": ("remove-all", ["fr", "be"], "monthly, annual", "annual"),
    "europe": ("add-all", [], "hourly, daily, weekly, monthly, annual", "daily, annual"),
}
TRIMMED_VARIABLES = [
    "h_val",
    "h_cost",
    "nh3_emis",
    "so2_emis",
    "pm2_5_emis",
    "pm5_emis",
    "pm10_emis",
    "nmvoc_emis",
    "op1_emis",
    "op2_emis",
    "op3_emis",
    "op4_emis",
    "op5_emis",
    "loop_flow",
]

# Time-series numbers of MC years 1, 2, 3, pinned in the scenario builder (building mode custom), so
# that the series of each year do not depend on the objects in the study. Objects with a single
# series (links and the six objects above) are not listed.
LOAD_TS = {"be": [3, 3, 3], "de": [2, 3, 1], "fr": [1, 3, 1]}
THERMAL_TS = {
    ("be", "ccgt"): [2, 2, 1],
    ("be", "nuclear"): [3, 2, 2],
    ("de", "ccgt"): [3, 1, 2],
    ("de", "hard_coal"): [3, 1, 3],
    ("de", "lignite"): [3, 1, 2],
    ("de", "ocgt"): [2, 3, 1],
    ("fr", "ccgt"): [1, 3, 3],
    ("fr", "nuclear"): [1, 2, 3],
    ("fr", "oil"): [1, 2, 3],
}
RENEWABLE_TS = {
    ("be", "solar_pv"): [1, 1, 2],
    ("be", "wind_offshore"): [2, 1, 3],
    ("de", "wind_offshore"): [2, 1, 3],
    ("de", "wind_onshore"): [3, 1, 1],
    ("fr", "solar_pv"): [1, 1, 3],
    ("fr", "wind_onshore"): [1, 2, 2],
}


# ----------------------------------------------------------------------------------- legacy part
def build_legacy_base(parent: Path, name: str) -> Path:
    """Areas, districts, legacy clusters and links, settings, output settings, pinned series.
    Without the six objects that the hybrid study models in GEMS."""
    study = create_study_local(name, "10.2", parent)
    study.update_settings(
        StudySettingsUpdate(
            general_parameters=GeneralParametersUpdate(
                mode=Mode.ECONOMY,
                nb_years=N_YEARS,
                simulation_start=FIRST_DAY,
                simulation_end=LAST_DAY,
                year_by_year=True,
                simulation_synthesis=True,
                geographic_trimming=True,
                thematic_trimming=True,
                building_mode=BuildingMode.CUSTOM,
            ),
            optimization_parameters=OptimizationParametersUpdate(include_hurdlecosts=True),
            advanced_parameters=AdvancedParametersUpdate(
                renewable_generation_modelling=RenewableGenerationModeling.CLUSTERS,
            ),
        )
    )
    study.set_thematic_trimming(ThematicTrimmingParameters(**dict.fromkeys(TRIMMED_VARIABLES, False)))
    for area_id, (mean, amp) in LOAD.items():
        synthesis, year_by_year = AREA_FILTERS[area_id]
        area = study.create_area(
            area_id,
            properties=AreaProperties(
                energy_cost_unsupplied=3000.0,
                energy_cost_spilled=0.0,
                filter_synthesis=synthesis,
                filter_by_year=year_by_year,
            ),
        )
        area.set_load(load_series(mean, amp))
        for cname, group, units, cap, mc, co2, nox, pmin, maint, forced in THERMAL[area_id]:
            cluster = area.create_thermal_cluster(
                cname,
                ThermalClusterProperties(
                    group=group,
                    unit_count=units,
                    nominal_capacity=cap,
                    marginal_cost=mc,
                    market_bid_cost=mc,
                    co2=co2,
                    nox=nox,
                    min_stable_power=pmin,
                    startup_cost=50.0 * cap if pmin else 0.0,
                    fixed_cost=1.0 if pmin else 0.0,
                ),
            )
            cluster.set_series(availability(units, cap, maint, forced))
        for cname, group, cap, (kind, param) in RENEWABLES[area_id]:
            cluster = area.create_renewable_cluster(
                cname,
                RenewableClusterProperties(
                    group=group,
                    unit_count=1,
                    nominal_capacity=cap,
                    ts_interpretation=TimeSeriesInterpretation.PRODUCTION_FACTOR,
                ),
            )
            cluster.set_series(wind_factor(param) if kind == "wind" else solar_factor(param))

    for a_, b_, ntc, hurdle in LINKS:
        synthesis, year_by_year = LINK_FILTERS[(a_, b_)]
        link = study.create_link(
            area_from=a_,
            area_to=b_,
            properties=LinkProperties(
                hurdles_cost=hurdle > 0, filter_synthesis=synthesis, filter_year_by_year=year_by_year
            ),
        )
        link.set_capacity_direct(const(ntc))
        link.set_capacity_indirect(const(ntc))
        if hurdle > 0:
            # hurdle direct, hurdle indirect, impedances, loop flow, pmin, pmax
            params = pd.DataFrame(np.zeros((H, 6)))
            params[0] = hurdle
            params[1] = hurdle
            link.set_parameters(params)

    root = parent / name
    sets = ""
    for dname, (apply_filter, areas, synthesis, year_by_year) in DISTRICTS.items():
        sets += f"[{dname}]\ncaption = {dname}\napply-filter = {apply_filter}\noutput = true\n"
        sets += "".join(f"+ = {area}\n" for area in areas)
        sets += f"filter-synthesis = {synthesis}\nfilter-year-by-year = {year_by_year}\n\n"
    (root / "input" / "areas" / "sets.ini").write_text(sets)

    sb = study.get_scenario_builder()
    for area, years in LOAD_TS.items():
        sb.load.get_area(area).set_new_scenario(years)
    for (area, cluster), years in THERMAL_TS.items():
        sb.thermal.get_cluster(area, cluster).set_new_scenario(years)
    for (area, cluster), years in RENEWABLE_TS.items():
        sb.renewable.get_cluster(area, cluster).set_new_scenario(years)
    study.set_scenario_builder(sb)
    return root


def add_legacy_objects(root: Path, solar_profile: np.ndarray, chp_profile: np.ndarray) -> None:
    """The six objects as legacy objects (legacy study)."""
    study = read_study_local(root)
    areas = study.get_areas()
    p = PEAKER
    peaker = areas[p["area"]].create_thermal_cluster(
        p["name"],
        ThermalClusterProperties(
            group=ThermalClusterGroup.GAS,
            unit_count=p["units"],
            nominal_capacity=p["capacity"],
            marginal_cost=p["cost"],
            market_bid_cost=p["cost"],
            co2=p["co2"],
            nox=p["nox"],
            min_stable_power=0,
            startup_cost=0,
            fixed_cost=0,
        ),
    )
    peaker.set_series(const(p["units"] * p["capacity"]))
    b = BATTERY
    areas[b["area"]].create_st_storage(
        b["name"],
        STStorageProperties(
            group=STStorageGroup.BATTERY.value,
            injection_nominal_capacity=b["injection"],
            withdrawal_nominal_capacity=b["withdrawal"],
            reservoir_capacity=b["capacity"],
            efficiency=b["efficiency"],
            efficiency_withdrawal=b["efficiency"],
            initial_level=b["initial_level"],
            initial_level_optim=False,
        ),
    )
    s = SOLAR_FARM
    solar = areas[s["area"]].create_renewable_cluster(
        s["name"],
        RenewableClusterProperties(
            group=RenewableClusterGroup.PV_SOLAR,
            unit_count=1,
            nominal_capacity=s["capacity"],
            ts_interpretation=TimeSeriesInterpretation.POWER_GENERATION,
        ),
    )
    solar.set_series(pd.DataFrame(solar_profile))
    m = MUST_RUN
    must_run = areas[m["area"]].create_thermal_cluster(
        m["name"],
        ThermalClusterProperties(
            group=ThermalClusterGroup.MIXED_FUEL,
            unit_count=m["units"],
            nominal_capacity=m["capacity"],
            marginal_cost=m["cost"],
            market_bid_cost=m["cost"],
            co2=m["co2"],
            nox=m["nox"],
            min_stable_power=0,
            startup_cost=m["startup"],
            fixed_cost=m["fixed"],
            must_run=True,
        ),
    )
    must_run.set_series(pd.DataFrame(chp_profile))
    areas[MISC_GEN["area"]].set_misc_gen(pd.DataFrame(misc_gen_matrix()))
    y = HYDRO
    hydro = areas[y["area"]].hydro
    hydro.update_properties(
        HydroPropertiesUpdate(
            reservoir=True,
            reservoir_capacity=y["capacity"],
            pumping_efficiency=y["efficiency"],
            follow_load=False,
            overflow_spilled_cost_difference=0,
        )
    )
    hydro.set_maxpower(pd.DataFrame(np.tile([y["generation"], 24, y["pumping"], 24], (365, 1))))
    hydro.set_reservoir(pd.DataFrame(np.full((365, 3), y["level"])))
    hydro.set_mod_series(pd.DataFrame(np.full((365, 1), float(y["daily_inflow"]))))
