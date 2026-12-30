# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from dataclasses import dataclass

import polars as pl

from gems_views_builder.aggregators.aggregations_processor import AggregationProcessor
from gems_views_builder.input.raw_input_data import RawInputData
from gems_views_builder.input.simulation_table import (
    PersistentSimulationTable,
    SimulationTable,
    attach_granular_dates,
    filter_simulation_table,
    split_simulation_table_into_chunks,
)
from gems_views_builder.input.view_config import ViewConfig
from gems_views_builder.metric_structure_table import MetricStructureTable, get_pair_lookup_rows
from gems_views_builder.pair_lookup_table import PersistentPairLookupTable


@dataclass
class ViewBuildingInput:
    """Inputs of the view-building algorithm for one view config."""

    view_config: ViewConfig
    simulation_table_chunks: dict[int, PersistentSimulationTable]
    metric_structure_tables: dict[str, MetricStructureTable]  # metric id -> table, for this view config only
    aggregation_processor: AggregationProcessor


def make_filtered_simulation_table(
    metric_structure_tables: dict[str, dict[str, MetricStructureTable]],
    raw_input_data: RawInputData,
) -> dict[int, PersistentSimulationTable]:
    pair_lookup_table = PersistentPairLookupTable(get_pair_lookup_rows(metric_structure_tables))
    concatenated_st = concat_simulation_tables(raw_input_data.simulation_tables)
    filtered_st = filter_simulation_table(concatenated_st, pair_lookup_table.dataframe)
    dated_st = attach_granular_dates(filtered_st, raw_input_data.calendar)
    return split_simulation_table_into_chunks(dated_st)


def create_view_building_input(
    simulation_table_chunks: dict[int, PersistentSimulationTable],
    view_config: ViewConfig,
    metric_structure_tables: dict[str, MetricStructureTable],
) -> ViewBuildingInput:
    return ViewBuildingInput(
        view_config=view_config,
        simulation_table_chunks=simulation_table_chunks,
        metric_structure_tables=metric_structure_tables,
        aggregation_processor=AggregationProcessor(view_config),
    )


def concat_simulation_tables(simulation_tables: list[SimulationTable]) -> pl.LazyFrame:
    return pl.concat([table.dataframe for table in simulation_tables]).sort(["component", "output"])
