# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging
from dataclasses import dataclass

from gems_craft.model.taxonomy import load_taxonomy  # type: ignore

from gems_views_builder.input.library import create_lib_from_yml
from gems_views_builder.input.load import (
    load_calendar,
    load_catalogs,
    load_simulation_tables,
    load_system,
    load_view_configs,
    load_yml_libs,
)
from gems_views_builder.input.raw_input_data import RawInputData
from gems_views_builder.input_paths import InputPaths


@dataclass
class Loader:
    input_paths: InputPaths

    def load(self) -> RawInputData:
        """Perform all input data I/O and return the loaded raw input data."""

        logging.info("Loading inputs from explicit input paths")
        yml_libs = load_yml_libs(self.input_paths.libraries)

        raw_input_data = RawInputData(
            taxonomy=load_taxonomy(self.input_paths.taxonomy),
            view_configs=load_view_configs(self.input_paths.view_configs),
            libraries=[create_lib_from_yml(yml_lib) for yml_lib in yml_libs],
            system=load_system(self.input_paths.system, yml_libs),
            simulation_tables=load_simulation_tables(self.input_paths.simulation_tables),
            calendar=load_calendar(self.input_paths.calendar),
            catalogs=load_catalogs(self.input_paths.catalogs),
        )

        logging.info("All inputs loaded successfully")
        return raw_input_data
