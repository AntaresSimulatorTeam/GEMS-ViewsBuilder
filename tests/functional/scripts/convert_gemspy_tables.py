# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Copy the Simulation Tables of GemsPy with the column types that GVB requires.

GemsPy 0.4.0 writes the integer columns in Int64, GVB requires UInt32 and refuses the tables. This
script casts each column to the type of GVB's schema, so that the `gemspy` pipeline can run until
GemsPy writes these types. It fails if a value does not fit (e.g. a negative index), or if a required
column has a null, so it cannot hide wrong data. When no column needs a cast any more, it says so: the
script can then be removed.

Usage: python convert_gemspy_tables.py <folder of the tables> <target folder>
"""

import sys
from pathlib import Path

import polars as pl

from gems_views_builder.input.simulation_table import SIMULATION_TABLE_SCHEMA

REQUIRED = ["block", "output", "scenario_index"]


def convert(source: Path, target: Path) -> int:
    paths = sorted(source.glob("*.parquet"))
    if not paths:
        raise FileNotFoundError(f"no Simulation Table in {source}")
    target.mkdir(parents=True, exist_ok=True)
    cast: set[str] = set()
    for path in paths:
        table = pl.read_parquet(path)
        if missing := [c for c in SIMULATION_TABLE_SCHEMA if c not in table.columns]:
            print(f"{path}: missing columns {missing}")
            return 1
        if nulls := [c for c in REQUIRED if table[c].null_count()]:
            print(f"{path}: null values in required columns {nulls}")
            return 1
        cast |= {c for c, dtype in SIMULATION_TABLE_SCHEMA.items() if table.schema[c] != dtype}
        try:
            table = table.with_columns(
                pl.col(c).cast(dtype, strict=True) for c, dtype in SIMULATION_TABLE_SCHEMA.items()
            )
        except pl.exceptions.InvalidOperationError as error:
            print(f"{path}: a value does not fit the type of GVB: {error}")
            return 1
        table.write_parquet(target / path.name)
    if cast:
        print(f"columns cast to the types of GVB: {', '.join(sorted(cast))}")
    else:
        print("no column needed a cast: GemsPy writes the types of GVB, this conversion can be removed")
    return 0


if __name__ == "__main__":
    sys.exit(convert(Path(sys.argv[1]), Path(sys.argv[2])))
