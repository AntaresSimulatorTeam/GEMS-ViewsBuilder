# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

"""Compare the Views of each pipeline with the legacy outputs, except known_differences.yml.

Each view row is matched with the legacy value of the same view, location, metric, breakdown,
granularity, date and scenario (MC year or statistic). The legacy values compared are those of the
patterns of the view configs, whether GVB wrote the View file or not. A difference is of one of three
kinds:

  value     both sides have the row and the values differ by more than the tolerance;
  missing   legacy prints a value, the view has no row (or a null value);
  extra     the view has a row and legacy prints no value, although it prints the metric for this
            location, granularity and scenario; or the row has no date.

View rows that legacy never prints (e.g. the standard deviation of LOLP) are counted as `not_printed`,
they are not differences.

Tolerance: the rounding of the printed value. For the pipelines that solve another problem than the
legacy study (simulator-hybrid, gemspy), also 1e-4 relative or 1e-3 absolute (solver precision).

Reports the differences that are in no entry of known_differences.yml, and the entries (or values
listed in an entry) that no longer match any difference. Exits with 1 if there are any.

Usage: python compare_views.py <study folder> <work folder of run.sh> [--reference]
       --reference: compare with study/legacy/reference-outputs, even if the work folder has the
       outputs of an Antares Simulator run
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl
import yaml
from legacy_outputs import read_legacy_outputs  # type: ignore[import-not-found]
from view_configs import Pattern, read_patterns  # type: ignore[import-not-found]

PIPELINES = ["simulator", "simulator-hybrid", "gemspy"]
# folder of the view configs, the same in each study (checked by check_studies.py)
VIEW_CONFIGS = "legacy/views/view-configs"
KEYS = ["view", "location", "metric", "breakdown", "granularity", "date", "scenario"]
# the Views give a fraction, legacy a percentage
PERCENTAGES = ["LOLP", "CONG_PROB_DIR", "CONG_PROB_INDIR"]
# fields of an entry that select rows; an absent field selects every value
SELECTORS = ["view", "metric", "location", "breakdown", "granularity", "scenario"]
FIELDS = {"pipeline", "kind", "reason", "cause", "varies", *SELECTORS}


def normalise_breakdown(pairs: str, location: str) -> str:
    """'name=fr_thermal_ccgt' -> 'name=ccgt', as in the legacy outputs."""
    return re.sub(rf"(^|,)name={location}_(thermal|renewable|short_term_storage|gems)_", r"\1name=", pairs)


def breakdown_pairs(column: str) -> pl.Expr:
    """Map {"name": "ccgt", "technology": "gas"} -> 'name=ccgt,technology=gas' (sorted keys)."""
    entry = pl.element().struct
    return (
        pl.col(column)
        .map.entries()
        .list.eval(pl.concat_str(entry.field("key"), pl.lit("="), entry.field("value")))
        .list.sort()
        .list.join(",")
        .fill_null("")
    )


def compared_view(view: str) -> str:
    """The digest views have the same metrics as the area and link views, and are compared as such."""
    return view.replace("view_digest_", "view_")


def read_views(folder: Path, patterns: list[Pattern]) -> pl.DataFrame:
    """Rows of every view file, with the keys of the legacy outputs."""
    granularities = {p.file_stem: p.granularity for p in patterns}
    frames = []
    for path in sorted(folder.glob("*.parquet")):
        if path.stem not in granularities:
            raise ValueError(f"{path}: no such pattern in the view configs")
        view = path.stem.split("--")[0]
        frames.append(
            pl.read_parquet(path).select(
                pl.lit(path.stem).alias("file"),
                pl.lit(compared_view(view)).alias("view"),
                pl.col("metric_location").alias("location"),
                pl.col("metric_id").alias("metric"),
                breakdown_pairs("breakdown_properties").alias("breakdown"),
                pl.lit(granularities[path.stem]).alias("granularity"),
                pl.col("view_date").cast(pl.Datetime("us")).alias("date"),
                pl.coalesce(pl.col("scenario_stat").cast(pl.String), pl.col("scenario_id").cast(pl.String)).alias(
                    "scenario"
                ),
                pl.col("metric_value").cast(pl.Float64).alias("view_value"),
            )
        )
    views = pl.concat(frames)
    names = views.select("breakdown", "location").unique()
    names = names.with_columns(
        pl.Series("normalised", [normalise_breakdown(b, loc) for b, loc in names.iter_rows()], dtype=pl.String)
    )
    return (
        views.join(names, on=["breakdown", "location"], how="left")
        .drop("breakdown")
        .rename({"normalised": "breakdown"})
        .with_columns(
            pl.when(pl.col("metric").is_in(PERCENTAGES))
            .then(pl.col("view_value") * 100)
            .otherwise(pl.col("view_value"))
            .alias("view_value")
        )
    )


def compare(pipeline: str, legacy: pl.DataFrame, views: pl.DataFrame, patterns: list[Pattern]) -> pl.DataFrame:
    """One row per view row or legacy value, with `kind`: value, missing, extra, not_printed, or null
    when they match. The legacy values expected are those of the patterns of the view configs, so that
    a View file that GVB does not write gives `missing` differences."""
    requested = pl.DataFrame(
        [(compared_view(p.view), p.granularity, p.per_year) for p in patterns],
        schema={"view": pl.String, "granularity": pl.String, "per_year": pl.Boolean},
        orient="row",
    ).unique()
    expected = (
        legacy.with_columns(_per_year().alias("per_year"))
        .join(requested, on=["view", "granularity", "per_year"], how="semi")
        .drop("per_year")
    )
    printed = expected.select("view", "location", "metric", "granularity", "scenario").unique()
    tolerance = pl.col("rounding")
    if pipeline != "simulator":
        tolerance = pl.max_horizontal(tolerance, 1e-4 * pl.col("legacy_value").abs(), pl.lit(1e-3))
    return (
        views.join(expected, on=KEYS, how="full", coalesce=True)
        .join(printed.with_columns(printed=pl.lit(True)), on=printed.columns, how="left")
        .with_columns(
            pl.lit(pipeline).alias("pipeline"),
            (pl.col("view_value") - pl.col("legacy_value")).abs().alias("gap"),
        )
        .with_columns(
            pl.when(pl.col("legacy_value").is_not_null() & pl.col("view_value").is_null())
            .then(pl.lit("missing"))
            .when(pl.col("gap") > tolerance)
            .then(pl.lit("value"))
            .when(pl.col("legacy_value").is_null() & (pl.col("printed").fill_null(False) | pl.col("date").is_null()))
            .then(pl.lit("extra"))
            .when(pl.col("legacy_value").is_null())
            .then(pl.lit("not_printed"))
            .alias("kind")
        )
        .drop("printed", "rounding")
    )


def _per_year() -> pl.Expr:
    return pl.col("scenario").str.contains(r"^\d+$")


def as_list(value: Any) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else [str(value)]


def load_known_differences(path: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = yaml.safe_load(path.read_text())
    for number, entry in enumerate(entries, start=1):
        if unknown := set(entry) - FIELDS:
            raise ValueError(f"{path.name}, entry {number}: unknown fields {sorted(unknown)}")
        if absent := {"metric", "pipeline", "reason"} - set(entry):
            raise ValueError(f"{path.name}, entry {number}: missing fields {sorted(absent)}")
        if wrong := set(as_list(entry["pipeline"])) - {*PIPELINES, "all"}:
            raise ValueError(f"{path.name}, entry {number}: unknown pipeline {sorted(wrong)}")
    return entries


def apply_known_differences(
    differences: pl.DataFrame, entries: list[dict[str, Any]], pipelines: list[str]
) -> tuple[pl.DataFrame, list[str], list[str]]:
    """Adds `causes` (null: in no entry). Returns the messages of the entries to clean up, and of the
    metrics of `varies: true` entries that matched no difference in this run (not an error)."""
    # `scenario` of an entry: a statistic, or `year` for the values of each MC year
    rows = differences.with_columns(
        pl.when(_per_year()).then(pl.lit("year")).otherwise(pl.col("scenario")).alias("entry_scenario")
    )
    columns, obsolete, unmatched = [], [], []
    for number, entry in enumerate(entries, start=1):
        listed = as_list(entry["pipeline"])
        selected = [p for p in pipelines if p in listed or "all" in listed]
        if not selected:
            continue
        mask = pl.col("pipeline").is_in(selected) & pl.col("kind").is_in(as_list(entry.get("kind", "value")))
        for field in SELECTORS:
            if field in entry:
                column = "entry_scenario" if field == "scenario" else field
                mask &= pl.col(column).is_in(as_list(entry[field]))
        cause = entry.get("cause", f"entry {number}")
        columns.append(pl.when(mask).then(pl.lit(cause)).alias(f"entry_{number}"))
        if entry.get("varies", False):
            matched = set(rows.filter(mask)["metric"])
            if gone := [m for m in as_list(entry["metric"]) if m not in matched]:
                unmatched.append(f"entry {number} ({cause}): no difference for {', '.join(gone)}")
        else:
            # each metric must still differ for each value listed in the other fields
            matching = rows.filter(mask)
            wanted = {f: as_list(entry[f]) for f in ("kind", *SELECTORS) if f in entry} | {"pipeline": selected}
            for metric in wanted.pop("metric"):
                part = matching.filter(metric=metric)
                for field, values in wanted.items():
                    found = set(part["entry_scenario" if field == "scenario" else field])
                    if gone := [v for v in values if v not in found]:
                        obsolete.append(f"entry {number} ({cause}): {metric} has no difference for {field} {gone}")
    rows = rows.with_columns(columns)
    names = [f"entry_{n}" for n in range(1, len(entries) + 1) if f"entry_{n}" in rows.columns]
    if names:
        causes = pl.concat_list(names).list.drop_nulls().list.unique().list.sort()
        rows = rows.with_columns(pl.when(causes.list.len() > 0).then(causes.list.join(", ")).alias("causes"))
    else:
        rows = rows.with_columns(pl.lit(None, dtype=pl.String).alias("causes"))
    return rows.drop(*names, "entry_scenario"), obsolete, unmatched


def summarise(compared: pl.DataFrame, differences: pl.DataFrame) -> pl.DataFrame:
    by = ["pipeline", "view", "metric"]
    counts = compared.group_by(by).agg(
        compared=pl.col("gap").is_not_null().sum(),
        **{kind: (pl.col("kind") == kind).sum() for kind in ("value", "missing", "extra", "not_printed")},
        max_gap=pl.col("gap").max(),
    )
    causes = differences.group_by(by).agg(
        not_listed=pl.col("causes").is_null().sum(),
        causes=pl.col("causes").drop_nulls().str.split(", ").explode().unique().sort().str.join(", "),
    )
    return counts.join(causes, on=by, how="left").with_columns(pl.col("not_listed").fill_null(0)).sort(by)


@dataclass
class Comparison:
    summary: pl.DataFrame  # one row per pipeline, view and metric
    differences: pl.DataFrame  # every difference, with `causes` (null: in no entry)
    obsolete: list[str]  # entries of known_differences.yml that no longer match a difference
    unmatched: list[str]  # metrics of `varies: true` entries that matched no difference

    def unlisted(self) -> pl.DataFrame:
        """The differences that are in no entry, grouped."""
        return (
            self.differences.filter(pl.col("causes").is_null())
            .group_by("pipeline", "kind", "view", "metric")
            .agg(
                pl.len().alias("rows"),
                pl.col("gap").max().alias("max_gap"),
                *(pl.col(c).unique().sort().str.join(",") for c in ("location", "breakdown", "granularity")),
            )
            .sort("pipeline", "kind", "view", "metric")
        )

    def report(self) -> str:
        """The differences in no entry and the entries to clean up, empty if none."""
        parts = []
        if (unlisted := self.unlisted()).height:
            with pl.Config(
                tbl_rows=-1, tbl_cols=-1, tbl_width_chars=250, fmt_str_lengths=80, tbl_hide_dataframe_shape=True
            ):
                parts.append(f"DIFFERENCES NOT IN known_differences.yml:\n{unlisted}")
        if self.obsolete:
            parts.append("ENTRIES OF known_differences.yml TO CLEAN UP:\n" + "\n".join(self.obsolete))
        return "\n\n".join(parts)

    def write(self, target: Path) -> None:
        target.mkdir(parents=True, exist_ok=True)
        self.summary.write_csv(target / "summary.csv")
        self.differences.write_parquet(target / "differences.parquet")


def reference_outputs(study: Path, work: Path, use_reference: bool) -> pl.DataFrame:
    """The legacy outputs to compare with: those of the Simulator run of the work folder, if any and
    unless `use_reference`, otherwise the committed ones. Prints how many values the run changes."""
    reference = study / "legacy/reference-outputs"
    legacy: pl.DataFrame = read_legacy_outputs(reference)
    if not (work / "simulator").is_dir():
        return legacy
    run: pl.DataFrame = read_legacy_outputs(work / "simulator")
    changed = (
        run.join(legacy, on=KEYS, how="full", coalesce=True)
        .filter(~pl.col("legacy_value").eq_missing(pl.col("legacy_value_right")))
        .height
    )
    print(f"legacy outputs of this run: {changed} of {run.height} values differ from {reference}")
    return legacy if use_reference else run


def compare_pipelines(study: Path, work: Path, pipelines: list[str], use_reference: bool = False) -> Comparison:
    """Compare the Views of the pipelines with the legacy outputs, and apply known_differences.yml."""
    legacy = reference_outputs(study, work, use_reference)
    patterns = read_patterns(study / VIEW_CONFIGS)
    compared = pl.concat(
        [compare(p, legacy, read_views(work / p / "views/output", patterns), patterns) for p in pipelines]
    )
    entries = load_known_differences(study / "known_differences.yml")
    differences, obsolete, unmatched = apply_known_differences(
        compared.filter(pl.col("kind").is_in(["value", "missing", "extra"])), entries, pipelines
    )
    return Comparison(summarise(compared, differences), differences, obsolete, unmatched)


def main(study: Path, work: Path, use_reference: bool) -> int:
    pipelines = [p for p in PIPELINES if (work / p).is_dir()]
    comparison = compare_pipelines(study, work, pipelines, use_reference)
    target = work / "comparison"
    comparison.write(target)
    for pipeline in pipelines:
        part = comparison.summary.filter(pipeline=pipeline)
        listed = comparison.differences.filter(pipeline=pipeline)
        print(
            f"{pipeline}: {part['compared'].sum()} values compared, {listed.height} differences, "
            f"{part['not_listed'].sum()} not in known_differences.yml"
        )
    if report := comparison.report():
        print(f"\n{report}")
    if comparison.unmatched:
        print("\nEntries with `varies: true` that matched no difference in this run (to review, not an error):")
        print("\n".join(comparison.unmatched))
    print(f"details: {target}/summary.csv, {target}/differences.parquet")
    return 1 if report else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare the Views with the legacy outputs.")
    parser.add_argument("study", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--reference", action="store_true")
    arguments = parser.parse_args()
    sys.exit(main(arguments.study, arguments.work, arguments.reference))
