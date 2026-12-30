# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import atexit
import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from shutil import rmtree

import polars as pl

from gems_views_builder.common import sink_by_chunk_id
from gems_views_builder.input.calendar import Calendar
from gems_views_builder.metric_structure_table import MetricStructureTable
from gems_views_builder.metric_view import MetricView

SIMULATION_TABLE_SCHEMA: dict[str, pl.DataType] = {
    "block": pl.UInt32(),  # required
    "component": pl.String(),  # null when absent
    "output": pl.String(),  # required
    "absolute_time_index": pl.UInt32(),  # null when absent
    "block_time_index": pl.UInt32(),  # null when absent
    "scenario_index": pl.UInt32(),  # required
    "value": pl.Float64(),  # null when absent
    "basis_status": pl.String(),  # null when absent
}
SIMULATION_TABLE_COLUMNS: frozenset[str] = frozenset(SIMULATION_TABLE_SCHEMA)

# Chunk files drop component and output, and chunk_id is the file name, not a column.
FILTERED_SIMULATION_TABLE_SCHEMA = pl.Schema(
    {
        "block": pl.UInt32(),
        "absolute_time_index": pl.UInt32(),
        "block_time_index": pl.UInt32(),
        "scenario_index": pl.UInt32(),
        "value": pl.Float64(),
        "basis_status": pl.String(),
        "pair_id": pl.Int64(),
        "granular_date": pl.Datetime(),
    }
)


@dataclass
class SimulationTable:
    """Lazy representation of the SIMULATION_TABLE parquet file."""

    dataframe: pl.LazyFrame


@dataclass
class PersistentSimulationTable(SimulationTable):
    """Lazy representation of a persistent SIMULATION_TABLE parquet file.

    Has all SIMULATION_TABLE columns plus granular_date from the calendar join.
    """

    file_path: Path

    def __del__(self) -> None:
        logging.debug(f"Cleaning filtered simulation table directory {self.file_path.parent}")
        rmtree(self.file_path.parent, ignore_errors=True)


def load_simulation_tables(simulation_tables: list[Path]) -> list[SimulationTable]:
    return [load_simulation_table(simulation_table) for simulation_table in simulation_tables]


def load_simulation_table(simulation_table_file: Path) -> SimulationTable:
    """Load a simulation table from a parquet or csv file."""
    suffix = simulation_table_file.suffix.lower()
    logging.info(f"Loading simulation table from {simulation_table_file}")
    if suffix == ".parquet":
        dataframe = pl.scan_parquet(simulation_table_file, schema=SIMULATION_TABLE_SCHEMA)
    elif suffix == ".csv":
        dataframe = pl.scan_csv(simulation_table_file, schema=SIMULATION_TABLE_SCHEMA)
    else:
        raise ValueError(f"Simulation table file '{simulation_table_file}' is not a parquet or csv file")
    logging.info(f"Simulation table {simulation_table_file.stem!r} successfully loaded from {simulation_table_file}")
    return SimulationTable(dataframe)


def filter_simulation_table(simulation_table: pl.LazyFrame, pair_lookup_table: pl.LazyFrame) -> pl.LazyFrame:
    """Reduce the simulation table to the rows the views need.

    Keep only (component, output) pairs present in the pair lookup table(pairs used over view config metrics), then drop
    those string columns. Later joins use pair_id, and joining on an integer is much
    faster than joining on a string.
    """
    return simulation_table.join(pair_lookup_table, on=["component", "output"], how="inner").drop("component", "output")


def join(
    metric_structure_table: MetricStructureTable,
    filtered_simulation_table_chunks: dict[int, PersistentSimulationTable],
) -> MetricView:
    chunk_ids = metric_structure_table.get_unique_chunk_ids()
    simulation_table_chunks = [
        filtered_simulation_table_chunks[chunk_id].dataframe
        for chunk_id in chunk_ids
        if chunk_id in filtered_simulation_table_chunks
    ]
    if simulation_table_chunks:
        simulation_table = pl.concat(simulation_table_chunks)
    else:
        logging.warning(
            f"No filtered simulation table chunks found for chunk ids {chunk_ids} "
            "metric values will be null after the join"
        )
        simulation_table = pl.LazyFrame(schema=FILTERED_SIMULATION_TABLE_SCHEMA)
    return MetricView(lazyframe=simulation_table.join(metric_structure_table.dataframe, on="pair_id", how="right"))


def attach_granular_dates(simulation_table: pl.LazyFrame, calendar: Calendar) -> pl.LazyFrame:
    """
    Purpose of this function is to attach granular dates to the simulation table.
    """
    # Time-dependent rows: keep only timesteps present in the calendar.
    time_dep = (
        simulation_table.join(calendar.dataframe, on="absolute_time_index", how="inner")
        .filter(pl.col("block") == pl.col("block_right"))
        .drop("block_right")
    )

    non_time_dep = simulation_table.filter(pl.col("absolute_time_index").is_null()).with_columns(
        pl.lit(None).cast(pl.Datetime()).alias("granular_date")
    )

    columns = time_dep.collect_schema().names()
    return pl.concat([time_dep.select(columns), non_time_dep.select(columns)])


def split_simulation_table_into_chunks(final_st: pl.LazyFrame) -> dict[int, PersistentSimulationTable]:
    chunks_dir = Path(tempfile.mkdtemp())
    atexit.register(rmtree, chunks_dir, True)
    sink_by_chunk_id(final_st, chunks_dir)
    simulation_table_chunks = dict[int, PersistentSimulationTable]()
    for path in chunks_dir.glob("*/filtered_simulation_table_chunk_*.parquet"):
        chunk_id = int(path.stem.split("_")[-1])
        simulation_table_chunks[chunk_id] = PersistentSimulationTable(dataframe=pl.scan_parquet(path), file_path=path)
    return simulation_table_chunks
