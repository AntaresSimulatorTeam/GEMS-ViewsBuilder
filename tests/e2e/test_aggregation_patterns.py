# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""
E2E test for scenario aggregation through the view-building process.

Each aggregation pattern produces its own result file, named
{view_config_id}--{aggregation_pattern_id}--{timestamp}.parquet.
"""

import hashlib
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp
from time import perf_counter
from types import SimpleNamespace
from typing import Any

import polars as pl

from gems_views_builder.__main__ import build_components_by_taxon, create_view_building_inputs
from gems_views_builder.input.catalog import AggregOperatorType, Catalog, Metric, Term
from gems_views_builder.input.component import supply_components_with_locations
from gems_views_builder.input.raw_input_data import RawInputData
from gems_views_builder.input.simulation_table import create_simulation_table_chunks
from gems_views_builder.input.view_building_input import create_view_building_input, make_filtered_simulation_table
from gems_views_builder.input.view_config import AggregationPattern, TimeGranularity, ViewConfig
from gems_views_builder.metric_structure_table import get_pair_lookup_rows
from gems_views_builder.metrics_structure_builder import build_metric_structure_tables
from gems_views_builder.pair_lookup_table import PersistentPairLookupTable
from gems_views_builder.parallelization.parallel_pattern_aggregator_executor import (
    PatternsAggregatorParallelExecutor,
)
from gems_views_builder.parallelization.parallel_views_builder_executor import ParallelViewsBuilderExecutor
from gems_views_builder.view import ParquetViewSinker, ViewBuilder, accumulate_on_disk
from tests.e2e.utils import (
    build_raw_input_data,
    create_results_dir,
    make_calendar,
    make_raw_component,
    make_raw_connection,
    make_simulation_table,
)

TAXONOMY_CATEGORY_BY_MODEL = {"bus": "balance", "load": "load"}

T1 = datetime(2026, 1, 1, 3, 0)
T2 = datetime(2026, 1, 1, 20, 0)

PATTERNS = (
    AggregationPattern(id="hourly_pattern_001", time_granularity=TimeGranularity.HOUR, scenario=False),
    AggregationPattern(id="hourly_pattern_002", time_granularity=TimeGranularity.HOUR, scenario=True),
    AggregationPattern(id="monthly_pattern_001", time_granularity=TimeGranularity.MONTH, scenario=False),
)


def make_system() -> Any:
    return SimpleNamespace(
        components=[
            make_raw_component("busA", "lib.bus", {"country": "France"}),
            make_raw_component("loadX", "lib.load", {}),
        ],
        connections=[make_raw_connection("loadX", "injection", "busA", "injection")],
    )


def make_metrics() -> list[Metric]:
    load_metric = Metric(
        id="LOAD",
        terms=[Term(taxonomy_category="load", output_id="active_load", location_port="injection")],
        terms_operator=AggregOperatorType.SUM,
        time_operator=AggregOperatorType.SUM,
    )
    prod_metric = Metric(
        id="PROD",
        terms=[Term(taxonomy_category="balance", output_id="active_power", location_port=None)],
        terms_operator=AggregOperatorType.SUM,
        time_operator=AggregOperatorType.AVG,
    )
    return [load_metric, prod_metric]


def make_view_config(view_config_id: str = "view_001") -> ViewConfig:
    return ViewConfig(
        id=view_config_id,
        location_taxonomy_category="balance",
        taxonomy_id="taxonomy",
        aggregation_patterns=PATTERNS,
        full_metric_ids=["catalog.LOAD", "catalog.PROD"],
    )


def make_catalogs(metrics: list[Metric]) -> list[Catalog]:
    load_metric, prod_metric = metrics
    return [
        Catalog(
            id="catalog",
            taxonomy="taxonomy",
            location_taxonomy_category="balance",
            metrics={"LOAD": load_metric, "PROD": prod_metric},
        )
    ]


def build_input(view_config_count: int = 1) -> RawInputData:
    system = make_system()
    metrics = make_metrics()
    view_configs = [make_view_config(f"view_{index:03d}") for index in range(1, view_config_count + 1)]
    catalogs = make_catalogs(metrics)
    rows = [
        ("loadX", "active_load", 0, T1, 10.0),
        ("loadX", "active_load", 0, T2, 20.0),
        ("busA", "active_power", 0, T1, 100.0),
        ("busA", "active_power", 0, T2, 200.0),
    ]
    return build_raw_input_data(
        system,
        TAXONOMY_CATEGORY_BY_MODEL,
        view_configs,
        [make_simulation_table(rows)],
        make_calendar(rows),
        catalogs=catalogs,
    )


def fetch_result_files(results_dir: Path) -> list[Path]:
    return list(results_dir.glob("*.parquet"))


def result_name(path: Path) -> str:
    # Timestamp is appended as a final --{timestamp} segment.
    return path.stem.rsplit("--", 1)[0]


def parquet_content_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_run_view_building_leads_to_generate_one_view_per_aggregation_pattern(tmp_path: Path) -> None:
    # Arrange
    input_data = build_input()
    results_dir = create_results_dir(tmp_path)
    components_by_taxon = build_components_by_taxon(input_data)
    sinker = ParquetViewSinker(results_dir)
    supply_components_with_locations(components_by_taxon, input_data.view_configs)
    metric_structure_tables = build_metric_structure_tables(input_data.view_configs, components_by_taxon)
    pair_lookup_table = PersistentPairLookupTable(get_pair_lookup_rows(metric_structure_tables))
    filtered_simulation_table = make_filtered_simulation_table(input_data, pair_lookup_table.dataframe)
    chunks = create_simulation_table_chunks(filtered_simulation_table, Path(mkdtemp()))
    PatternsAggregatorParallelExecutor(1)

    # Act
    for view_config in input_data.view_configs:
        view_building_input = create_view_building_input(chunks, view_config, metric_structure_tables[view_config.id])
        metric_views = ViewBuilder(view_building_input).build()
        accumulate_on_disk(metric_views, sinker)
        del metric_views

    # Assert
    result = {result_name(path): pl.read_parquet(path) for path in fetch_result_files(results_dir)}
    assert len(result) == 3
    assert set(result) == {
        "view_001--hourly_pattern_001",
        "view_001--hourly_pattern_002",
        "view_001--monthly_pattern_001",
    }

    assert set(result["view_001--hourly_pattern_001"]["metric_id"].to_list()) == {"LOAD", "PROD"}
    assert set(result["view_001--hourly_pattern_002"]["scenario_aggregation"].to_list()) == {True}
    assert set(result["view_001--monthly_pattern_001"]["metric_id"].to_list()) == {"LOAD", "PROD"}
    assert set(result["view_001--monthly_pattern_001"]["scenario_aggregation"].to_list()) == {False}


def test_parallel_view_building_is_faster_than_sequential_view_building(tmp_path: Path) -> None:
    # Arrange
    input_data = build_input(view_config_count=2)
    components_by_taxon = build_components_by_taxon(input_data)
    supply_components_with_locations(components_by_taxon, input_data.view_configs)
    metric_structure_tables = build_metric_structure_tables(input_data.view_configs, components_by_taxon)
    pair_lookup_table = PersistentPairLookupTable(get_pair_lookup_rows(metric_structure_tables))
    filtered_simulation_table = make_filtered_simulation_table(input_data, pair_lookup_table.dataframe)
    chunks = create_simulation_table_chunks(filtered_simulation_table, Path(mkdtemp()))
    view_building_inputs = create_view_building_inputs(chunks, input_data.view_configs, metric_structure_tables)
    PatternsAggregatorParallelExecutor(1)

    # Act
    time_by_num_workers = {1: 0.0, 2: 0.0}
    sinker = ParquetViewSinker(tmp_path)
    files_content_by_num_workers: dict[int, dict[str, str]] = {}

    for num_workers in (1, 2):
        started = perf_counter()
        ParallelViewsBuilderExecutor(view_building_inputs, sinker).execute(num_workers)
        elapsed = perf_counter() - started
        time_by_num_workers[num_workers] = elapsed
        result_files = fetch_result_files(tmp_path)
        files_content_by_num_workers[num_workers] = {
            result_name(path): parquet_content_hash(path) for path in result_files
        }
    # Assert
    assert time_by_num_workers[1] > time_by_num_workers[2]
    assert files_content_by_num_workers[1] == files_content_by_num_workers[2]
