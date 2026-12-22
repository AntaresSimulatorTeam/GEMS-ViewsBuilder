# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging
import tempfile
from pathlib import Path

import polars as pl

from gems_views_builder.cli import build_parser, check_options
from gems_views_builder.common import configure_logging
from gems_views_builder.input.component import (
    Component,
    create_components,
    enrich_components,
    group_components_by_taxon,
    supply_components_with_locations,
)
from gems_views_builder.input.raw_input_data import RawInputData
from gems_views_builder.input.simulation_table import (
    create_simulation_table_chunks,
    find_pairs_absent_from_simulation_table,
)
from gems_views_builder.input.view_building_input import (
    create_view_building_input,
    make_filtered_simulation_table,
)
from gems_views_builder.input.view_config import populate_view_configs_with_metrics
from gems_views_builder.input_paths import InputPaths
from gems_views_builder.loader import Loader
from gems_views_builder.metric_structure_table import MetricStructureTable, get_pair_lookup_rows
from gems_views_builder.metrics_structure_builder import build_metric_structure_tables
from gems_views_builder.pair_lookup_table import PersistentPairLookupTable
from gems_views_builder.validation.input_paths_validator import InputPathsValidator
from gems_views_builder.validation.input_validation import validate_input_data
from gems_views_builder.view import ViewBuilder, ViewSinker, ViewSinkerFactory, accumulate_on_disk


def load_and_validate_input_data(input_paths: InputPaths) -> RawInputData:
    raw_input_data = Loader(input_paths).load()
    validate_input_data(raw_input_data)
    return raw_input_data


def build_components_by_taxon(raw_input_data: RawInputData) -> dict[str, list[Component]]:
    components = create_components(raw_input_data.system.components)
    enrich_components(components, raw_input_data)
    return group_components_by_taxon(components)


def drop_pairs_absent_from_simulation_table(
    missing_pairs: pl.DataFrame,
    metric_structure_tables: dict[str, dict[str, MetricStructureTable]],
) -> None:
    if not missing_pairs.height:
        return
    for component, output, pair_id, _chunk_id in missing_pairs.iter_rows():
        logging.warning(
            f"Pair ({component}, {output}) with pair_id={pair_id} is absent from the simulation table "
            "and will be removed from the metric structure tables"
        )
    missing_pair_ids = missing_pairs.lazy().select("pair_id")
    for metric_structure_tables_by_metric in metric_structure_tables.values():
        for metric_structure_table in metric_structure_tables_by_metric.values():
            metric_structure_table.drop_pair_ids(missing_pair_ids)


def run_view_building_process(raw_input_data: RawInputData, view_sinker: ViewSinker) -> None:
    populate_view_configs_with_metrics(raw_input_data.view_configs, raw_input_data.catalogs)
    components_by_taxon = build_components_by_taxon(raw_input_data)

    supply_components_with_locations(components_by_taxon, raw_input_data.view_configs)
    metric_structure_tables = build_metric_structure_tables(raw_input_data.view_configs, components_by_taxon)
    pair_lookup_rows = get_pair_lookup_rows(metric_structure_tables)
    pair_lookup_table = PersistentPairLookupTable(pair_lookup_rows)

    filtered_simulation_table = make_filtered_simulation_table(raw_input_data, pair_lookup_table.dataframe)
    missing_pairs = find_pairs_absent_from_simulation_table(pair_lookup_rows, filtered_simulation_table).collect()
    drop_pairs_absent_from_simulation_table(missing_pairs, metric_structure_tables)

    simulation_table_chunks = create_simulation_table_chunks(filtered_simulation_table, Path(tempfile.mkdtemp()))

    for view_config in raw_input_data.view_configs:
        view_building_input = create_view_building_input(
            simulation_table_chunks, view_config, metric_structure_tables[view_config.id]
        )
        metric_views = ViewBuilder(view_building_input).build()
        accumulate_on_disk(metric_views, view_sinker)
        # Drop this config's intermediate parquet files before the next config is built.
        del metric_views


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    configure_logging(verbose=args.verbose, log_dir=args.log_dir)

    try:
        check_options(args)
    except Exception as e:
        raise ValueError(f"Command lines options : {str(e)}") from e

    try:
        logging.info("Starting view building process")
        input_paths = InputPaths(args)
        InputPathsValidator(input_paths).validate()
        view_sinker = ViewSinkerFactory(args.output_dir, args.output_format).make()
        raw_input_data = load_and_validate_input_data(input_paths)
        run_view_building_process(raw_input_data, view_sinker)
    except Exception as e:
        raise ValueError(f"View building failed: {e}") from e

    logging.info(f"View successfully written to {view_sinker.output_path}")


if __name__ == "__main__":
    main()
