# Simulation table file format

GVB reads simulation tables written by GemsPy, Antares Simulator or any other tool.
This page defines how the file must be written. For the meaning of each column, see the
[GEMS documentation](https://gems-energy.readthedocs.io/en/latest/user-guide/outputs/simulation-table/).

Files are `.parquet` or `.csv`. All files of one run must use the same extension.

| Column | Type | Can be empty |
|---|---|---|
| `block` | `UInt32` | no |
| `component` | `String` | yes |
| `output` | `String` | no |
| `absolute_time_index` | `UInt32` | yes, for time-independent outputs |
| `block_time_index` | `UInt32` | yes, for time-independent outputs |
| `scenario_index` | `UInt32` | yes, for scenario-independent outputs |
| `value` | `Float64` | yes, for constraints |
| `basis_status` | `String` | yes |

## Parquet

Column types must match the table exactly.

## CSV

The header must contain the column names above. An empty value is written as an empty cell
(nothing between the two commas), not as `None` or `null`.
