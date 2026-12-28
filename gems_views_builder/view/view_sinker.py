# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import polars as pl
from pyarrow.parquet import ParquetFile

from gems_views_builder.common import VERSION, sink_to_parquet


@dataclass
class ViewInformation:
    output_path: Path
    row_count: int


@dataclass
class View:
    dataframe: pl.LazyFrame
    view_information: ViewInformation


class ViewSinker(ABC):
    def __init__(self, output_path: Path):
        self.output_path = output_path

    @abstractmethod
    def sink(self, frame: pl.LazyFrame, file_name: str) -> View:
        pass


class ParquetViewSinker(ViewSinker):
    def sink(self, frame: pl.LazyFrame, file_name: str) -> View:
        file_path = self.output_path / f"{file_name}.parquet"
        view_id, pattern_id = file_name.split("--")
        sink_to_parquet(frame, file_path, metadata=make_parquet_metadata(view_id, pattern_id))
        logging.info("Results merged into parquet file")
        return View(
            dataframe=pl.scan_parquet(file_path),
            view_information=ViewInformation(
                output_path=file_path,
                row_count=ParquetFile(file_path).metadata.num_rows,  # type: ignore[no-untyped-call]
            ),
        )


def make_parquet_metadata(view_id: str, pattern_id: str) -> dict[str, str]:
    return {
        "gems-views:producer-version": VERSION,
        "gems-views:view-id": view_id,
        "gems-views:pattern-id": pattern_id,
    }


def map_to_json(column: str) -> pl.Expr:
    """
    CSV cannot hold Map columns, so we encode them as JSON.
    """
    breakdown = pl.col(column)
    return (
        pl.when(breakdown.is_null())
        .then(pl.lit(None, dtype=pl.String))
        .otherwise(breakdown.struct.json_encode())
        .alias(column)
    )


class CsvViewSinker(ViewSinker):
    def sink(self, frame: pl.LazyFrame, file_name: str) -> View:
        file_path = self.output_path / f"{file_name}.csv"
        frame.with_columns(map_to_json("breakdown_properties")).sink_csv(file_path)
        logging.info("Results merged into csv file")
        dataframe = pl.scan_csv(file_path)
        return View(
            dataframe=dataframe,
            view_information=ViewInformation(output_path=file_path, row_count=count_rows(dataframe)),
        )


def count_rows(frame: pl.LazyFrame) -> int:
    return int(frame.select(pl.len()).collect().item())
