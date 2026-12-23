# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Read the legacy outputs of Antares Simulator (economy/mc-ind and economy/mc-all) with the
identifiers of the Views: view, metric, location, breakdown, granularity, date and scenario.

Mapping of the legacy columns: converter documentation, docs/views/legacy-variables.
  - values-*.txt: one metric per column. The thermal, renewable and storage group columns go to
    DTG_BY_TECHNOLOGY, RES_GENERATION and STS_*, with the breakdown `technology=<group>`.
  - details-*.txt, details-res-*.txt, details-STstorage-*.txt: metrics of view_thermal,
    view_renewable and view_storage, with the breakdown `name=<cluster>`.
"""

import re
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

YEAR_START = datetime(2029, 1, 1)
GRANULARITIES = ("hourly", "daily", "weekly", "monthly", "annual")

POLLUTANTS = ("CO2", "NH3", "SO2", "NOX", "PM2_5", "PM5", "PM10", "NMVOC", "OP1", "OP2", "OP3", "OP4", "OP5")
AREA_COLUMNS = {
    "OV. COST": "OV_COST",
    "OP. COST": "OP_COST",
    "MRG. PRICE": "MRG_PRICE",
    "BALANCE": "BALANCE",
    "ROW BAL.": "ROW_BAL",
    "PSP": "PSP",
    "MISC. NDG": "MISC_NDG",
    "LOAD": "LOAD",
    "RES LOAD": "RES_LOAD",
    "UNSP. ENRG": "UNSP_ENRG",
    "SPIL. ENRG": "SPIL_ENRG",
    "LOLD": "LOLD",
    "LOLP": "LOLP",
    "NPCAP HOURS": "NPCAP_HOURS",
    "AVL DTG": "AVL_DTG",
    "DTG MRG": "DTG_MRG",
    "NP COST": "NP_COST",
    "NODU": "NODU",
    "H. STOR": "H_STOR",
    "H. PUMP": "H_PUMP",
    "H. LEV": "H_LEV",
    "H. INFL": "H_INFL",
    "H. OVFL": "H_OVFL",
    **{f"{p} EMIS.": f"{p}_EMIS" for p in POLLUTANTS},
}
# legacy group column -> value of the property `technology`
THERMAL_GROUPS = {
    g.upper(): g
    for g in ("nuclear", "lignite", "hard coal", "gas", "oil", "mixed fuel", "other 1", "other 2", "other 3", "other 4")
}
RENEWABLE_GROUPS = {
    "WIND ONSHORE": "wind onshore",
    "WIND OFFSHORE": "wind offshore",
    "SOLAR PV": "solar pv",
    "SOLAR CONCRT.": "solar thermal",
    "SOLAR ROOFT": "solar rooftop",
    "RENW. 1": "other res 1",
    "RENW. 2": "other res 2",
    "RENW. 3": "other res 3",
    "RENW. 4": "other res 4",
}
STORAGE_SUFFIXES = {"_INJECTION": "STS_INJECTION", "_WITHDRAWAL": "STS_WITHDRAWAL", "_LEVEL": "STS_LEVEL"}
LINK_COLUMNS = {
    "FLOW LIN.": "FLOW_LIN",
    "UCAP LIN.": "UCAP_LIN",
    "LOOP FLOW": "LOOP_FLOW",
    "CONG. FEE (ALG.)": "CONG_FEE_ALG",
    "CONG. FEE (ABS.)": "CONG_FEE_ABS",
    "MARG. COST": "MARG_COST",
    "CONG. PROB +": "CONG_PROB_DIR",
    "CONG. PROB -": "CONG_PROB_INDIR",
    "HURDLE COST": "HURDLE_COST",
}
# details files: the unit row tells the variable
DETAILS = {
    "details": (
        "view_thermal",
        {
            "MWh": "GENERATION",
            "MIN GEN - MWh": "MIN_GEN",
            "NP Cost - Euro": "NP_COST",
            "NODU": "NODU",
            "Profit - Euro": "PROFIT",
        },
    ),
    "details-res": ("view_renewable", {"MWh": "GENERATION"}),
    "details-STstorage": (
        "view_storage",
        {
            "P-injection - MW": "P_INJECTION",
            "P-withdrawal - MW": "P_WITHDRAWAL",
            "Levels - MWh": "LEVELS",
            "CashFlow - Euro": "CASHFLOW",
        },
    ),
}
# legacy columns without a metric in the catalogs; any other unknown column is an error
NOT_IN_CATALOGS = {"MAX MRG", "FLOW QUAD.", "H. ROR", "RESERVE PARTICIPATION COST"}

SCHEMA: dict[str, pl.DataType] = {
    "view": pl.String(),
    "location": pl.String(),
    "metric": pl.String(),
    "breakdown": pl.String(),
    "granularity": pl.String(),
    "date": pl.Datetime("us"),
    "scenario": pl.String(),  # MC year from 0 ("0", "1"...), or statistic: exp, std, min, max
    "legacy_value": pl.Float64(),
    "rounding": pl.Float64(),
}


def _period_date(granularity: str, index: int) -> datetime:
    if granularity == "hourly":
        return YEAR_START + timedelta(hours=index - 1)
    if granularity == "daily":
        return YEAR_START + timedelta(days=index - 1)
    if granularity == "weekly":
        return YEAR_START + timedelta(weeks=index - 1)
    if granularity == "monthly":
        return YEAR_START.replace(month=index)
    return YEAR_START


def _rounding(printed: str) -> float:
    """Half the last printed digit: 0.5 for an integer, 0.00005 with four decimals."""
    decimals = len(printed.split(".")[1]) if "." in printed else 0
    return float(0.5 * 10.0**-decimals * 1.001 + 1e-9)


def _metric(kind: str, in_links: bool, name: str, unit: str) -> tuple[str, str, str] | None:
    """(view, metric, breakdown) of a legacy column, None if the catalogs have no such metric."""
    if kind != "values":
        view, units = DETAILS[kind]
        return view, units[unit], f"name={name}"
    if name in NOT_IN_CATALOGS:
        return None
    if in_links:
        return "view_link", LINK_COLUMNS[name], ""
    if name in AREA_COLUMNS:
        return "view_area", AREA_COLUMNS[name], ""
    if name in THERMAL_GROUPS:
        return "view_area", "DTG_BY_TECHNOLOGY", f"technology={THERMAL_GROUPS[name]}"
    if name in RENEWABLE_GROUPS:
        return "view_area", "RES_GENERATION", f"technology={RENEWABLE_GROUPS[name]}"
    for suffix, metric in STORAGE_SUFFIXES.items():
        if name.endswith(suffix):
            return "view_area", metric, f"technology={name.removesuffix(suffix).lower()}"
    raise KeyError(name)


def _read_file(path: Path, scenario: str | None) -> Iterator[tuple[str | float | datetime, ...]]:
    match = re.fullmatch(r"(values|details|details-res|details-STstorage)-(\w+)\.txt", path.name)
    if match is None:  # id-*.txt: MC years of the extreme values
        return
    kind, granularity = match.groups()
    location = path.parent.name.removeprefix("@ ").replace(" - ", "_")
    in_links = path.parent.parent.name == "links"
    lines = path.read_text().split("\n")
    names, units, statistics = (lines[i].split("\t") for i in (4, 5, 6))
    columns = []
    for j in range(2, len(names)):
        if not names[j]:
            continue
        try:
            target = _metric(kind, in_links, names[j], units[j])
        except KeyError:
            raise ValueError(f"{path}: unknown legacy column '{names[j]}' ({units[j]})") from None
        if target is not None:
            # a single-valued statistic is printed under `values`
            statistic = "exp" if statistics[j] in ("EXP", "values") else statistics[j]
            columns.append((j, target, scenario if scenario is not None else statistic))
    for line in lines[7:]:
        cells = line.split("\t")
        if len(cells) < 3:
            continue
        date = _period_date(granularity, 1 if cells[1] == "Annual" else int(cells[1]))
        for j, (view, metric, breakdown), column_scenario in columns:
            printed = cells[j].strip() if j < len(cells) else ""
            if printed not in ("", "N/A"):
                yield (view, location, metric, breakdown, granularity, date, column_scenario) + (
                    float(printed),
                    _rounding(printed),
                )


def read_legacy_outputs(output: Path) -> pl.DataFrame:
    """Every value of <output>/economy, one row each (columns: SCHEMA)."""
    economy = output / "economy"
    scopes: list[tuple[str | None, Path]] = [(None, economy / "mc-all")]
    scopes += [(str(int(p.name) - 1), p) for p in sorted((economy / "mc-ind").iterdir())]
    rows = [
        row
        for scenario, folder in scopes
        for path in sorted(folder.glob("areas/*/*.txt")) + sorted(folder.glob("links/*/*.txt"))
        for row in _read_file(path, scenario)
    ]
    return pl.DataFrame(rows, orient="row", schema=SCHEMA)
