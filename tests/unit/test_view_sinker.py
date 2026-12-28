# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

from pathlib import Path

import polars as pl
import pytest

from gems_views_builder.common import VERSION
from gems_views_builder.view import (
    CsvViewSinker,
    ParquetViewSinker,
    View,
    ViewInformation,
    ViewSinker,
    ViewSinkerFactory,
)


@pytest.mark.parametrize(
    ("output_format", "expected_type"),
    [
        ("parquet", ParquetViewSinker),
        ("csv", CsvViewSinker),
    ],
)
def test_view_sinker_factory(tmp_path: Path, output_format: str, expected_type: type[ViewSinker]) -> None:
    sinker = ViewSinkerFactory(tmp_path, output_format).make()
    assert isinstance(sinker, expected_type)


def test_view_sinker_factory_invalid_format(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Invalid output format"):
        ViewSinkerFactory(tmp_path, "xml").make()


def make_output_frame() -> pl.LazyFrame:
    return pl.DataFrame(
        {
            "metric_id": ["M", "M", "M"],
            "breakdown_properties": pl.Series(
                [{"technology": "gas", "company": None}, {}, None],
                dtype=pl.Map(pl.String, pl.String),
            ),
        }
    ).lazy()


def test_csv_view_sinker_writes_breakdown_properties_as_json(tmp_path: Path) -> None:
    # Act
    view = CsvViewSinker(tmp_path).sink(make_output_frame(), "view")

    assert view.dataframe.collect()["breakdown_properties"].to_list() == [
        '{"technology":"gas","company":null}',
        "{}",
        None,
    ]
    assert len(view.dataframe.collect()["breakdown_properties"].to_list()) == 3


def test_parquet_view_sinker_keeps_breakdown_properties_as_map(tmp_path: Path) -> None:
    # Act
    view = ParquetViewSinker(tmp_path).sink(make_output_frame(), "view--hourly")

    # Assert
    assert view.dataframe.collect_schema()["breakdown_properties"] == pl.Map(pl.String, pl.String)
    assert len(view.dataframe.collect()["breakdown_properties"].to_list()) == 3


@pytest.mark.parametrize("output_format", ["csv", "parquet"])
def test_view_sinker_returns_output_path_and_row_count(tmp_path: Path, output_format: str) -> None:
    # Arrange
    sinker = ViewSinkerFactory(tmp_path, output_format).make()

    # Act
    view = sinker.sink(make_output_frame(), "view--hourly")

    # Assert
    assert view.view_information.output_path == tmp_path / f"view--hourly.{output_format}"
    assert view.view_information.row_count == 3
    assert view.view_information.output_path.exists()
    assert view.dataframe.collect().height == 3
    assert isinstance(view.view_information, ViewInformation)
    assert isinstance(view, View)


def test_parquet_view_sinker_writes_metadata(tmp_path: Path) -> None:
    # Act
    view = ParquetViewSinker(tmp_path).sink(make_output_frame(), "view--hourly")

    # Assert
    metadata = pl.read_parquet_metadata(view.view_information.output_path)
    assert metadata["gems-views:producer-version"] == VERSION
    assert metadata["gems-views:view-id"] == "view"
    assert metadata["gems-views:pattern-id"] == "hourly"
