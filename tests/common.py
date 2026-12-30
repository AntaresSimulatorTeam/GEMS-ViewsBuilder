# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from collections.abc import Mapping

import polars as pl

SIMULATION_TABLE_ROW: dict[str, object] = {
    "block": 1,
    "component": "comp",
    "output": "out",
    "absolute_time_index": 1,
    "block_time_index": 1,
    "scenario_index": 1,
    "value": 1.0,
    "basis_status": "ok",
}

# A filtered chunk file identifies the pair by pair_id. chunk_id is the file name, not a column.
FILTERED_SIMULATION_TABLE_ROW: dict[str, object] = {
    "block": "b1",
    "absolute_time_index": 1,
    "block_time_index": 1,
    "scenario_index": 1,
    "value": 1.0,
    "basis_status": "ok",
    "pair_id": 1,
    "granular_date": "2026-01-01",
}


def make_simulation_table_row(**overrides: object) -> dict[str, object]:
    return {**SIMULATION_TABLE_ROW, **overrides}


def make_filtered_simulation_table_row(**overrides: object) -> dict[str, object]:
    return {**FILTERED_SIMULATION_TABLE_ROW, **overrides}


def breakdown_filter_expression(value: Mapping[str, str | None]) -> pl.Expr:
    return pl.col("breakdown_properties") == pl.lit(dict(value), dtype=pl.Map(pl.String, pl.String))
