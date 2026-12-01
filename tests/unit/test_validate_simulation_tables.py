# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import pytest
from polars import DataFrame

from gems_views_builder.input.simulation_table import FILTERED_SIMULATION_TABLE_SCHEMA, SimulationTable
from gems_views_builder.validation.simulation_tables import validate_columns, validate_simulation_tables
from tests.common import SIMULATION_TABLE_ROW, make_filtered_simulation_table_row, make_simulation_table_row


def test_validate_simulation_tables_consistency_pass() -> None:
    # Arrange
    simulation_table = SimulationTable(dataframe=DataFrame([SIMULATION_TABLE_ROW]).lazy())

    # Act + Assert
    validate_simulation_tables([simulation_table])


def test_validate_simulation_tables_consistency_fails_when_there_are_missing_columns() -> None:
    # Arrange
    row = make_simulation_table_row()
    del row["basis_status"]
    simulation_table = SimulationTable(dataframe=DataFrame([row]).lazy())

    # Act + Assert
    with pytest.raises(ValueError, match=r"SimulationTable has invalid columns: Missing columns:.*basis_status"):
        validate_simulation_tables([simulation_table])


def test_validate_filter_simulation_table_consistency_pass() -> None:
    # Arrange
    row = make_filtered_simulation_table_row()
    dataframe = DataFrame([row]).lazy()

    # Act + Assert
    validate_columns(dataframe, frozenset(FILTERED_SIMULATION_TABLE_SCHEMA), "Filtered simulation table")


def test_validate_filter_simulation_table_consistency_fails_when_there_are_missing_columns() -> None:
    # Arrange
    row = make_filtered_simulation_table_row()
    del row["granular_date"]
    dataframe = DataFrame([row]).lazy()

    # Act + Assert
    with pytest.raises(
        ValueError, match=r"Filtered simulation table has invalid columns: Missing columns:.*granular_date"
    ):
        validate_columns(dataframe, frozenset(FILTERED_SIMULATION_TABLE_SCHEMA), "Filtered simulation table")
