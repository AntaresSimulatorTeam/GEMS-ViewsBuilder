# Changelog

All notable changes to this project are documented in this file.

## [Unreleased]

### Added

- `ViewSinker.sink()` returns a `View` with `view_information`: the written file path and the number of rows. 
- Parquet row count is read from the file footer
- CSV row count is counted from the written file.

### Changed

- View files are named `<view_config_id>--<aggregation_pattern_id>.parquet` (or `.csv`), with no timestamp.
- **Breaking:** `View` now requires `view_information`. Code that builds a `View` with only a dataframe must also pass `ViewInformation`.
- **Breaking:** `accumulate_on_disk()`, `run_view_building_process()`, and `main()` now return the list of written `View` objects instead of `None`.

## [0.1.1] - 2026-10-30

### Changed

- GemsPy 0.3.0 is now required.

### Fixed

- Library checks against the taxonomy import `check_library_against_taxonomy` from `gems_craft.model.validation`, where GemsPy 0.3.0 moved it.

## [0.1.0] - 2026-10-27

### Added

- One run can load several view configs and write a view for each of them.
- Catalogs, libraries are collected from directories. Simulation tables are collected from a glob, and every table in that glob must use the same extension.
- Each simulation table is checked for the expected columns before views are built.

### Changed

- A view config no longer lists its catalogs. The catalogs it uses are the ones named by its metrics (`<catalog_id>.<metric_id>`). Catalogs remain CLI args.
- A view config no longer has a `calendar` field. Calendar remains a CLI arg.
- `--output` is now `--output-dir`.
- Parquet/CSV files are exported one per view config and aggregation pattern (`<view_config_id>--<aggregation_pattern_id>--<timestamp>.parquet`).
- `spatial_filter` in a view config is now `location_filter`.
- Time aggregation is computed once per granularity, including when both scenario settings use that granularity.

## [0.0.1] - 2026-09-21

### Added

- First release of the GEMS Views builder.

[0.1.1]: https://github.com/AntaresSimulatorTeam/GEMS-ViewsBuilder/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/AntaresSimulatorTeam/GEMS-ViewsBuilder/compare/v0.0.1...v0.1.0
[0.0.1]: https://github.com/AntaresSimulatorTeam/GEMS-ViewsBuilder/releases/tag/v0.0.1
