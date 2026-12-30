# Functional tests

Studies, reference results and known differences for
[GEMS-ViewsBuilder#251](https://github.com/AntaresSimulatorTeam/GEMS-ViewsBuilder/issues/251): run
GEMS-ViewsBuilder (GVB) on what Antares Simulator and GemsPy really write, with the production GVB
inputs, and compare the Views with the legacy outputs of Antares Simulator.

The tests are run with pytest (see [Tests](#tests)); `scripts/run.sh` does the same work from the command
line.

One power system, written three times:

| Pipeline | Study | Producer | What it checks |
|---|---|---|---|
| `simulator` | `study/legacy` | Antares Simulator | catalogs and GVB on the legacy components of the Simulator |
| `simulator-hybrid` | `study/hybrid` | Antares Simulator | the same, with six objects modelled as GEMS components |
| `gemspy` | `study/gems` | GemsPy | the full GEMS version |

The reference results are the legacy outputs (`economy/mc-ind`, `economy/mc-all`) of `study/legacy`,
for the three pipelines:

- when the `simulator` pipeline runs, the Views are compared with the legacy outputs of **this run**, so
  that GVB is compared with results of the same solve. The comparison prints how many of these values
  differ from the committed ones, `study/legacy/reference-outputs/`; it does not fail on it;
- otherwise, when no `simulator` run is available (without Antares Simulator, or `run.sh gemspy`), the
  Views are compared with `study/legacy/reference-outputs/`.

`compare_views.py --reference` always uses the committed outputs.

## Contents

```
├── study/                        all that is needed to run; no generated file is missing
│   ├── legacy/                   Antares study
│   │   ├── reference-outputs/    its legacy outputs
│   │   └── views/                GVB inputs: catalogs/, view-configs/, calendar.csv, taxonomy.yml, libraries/
│   ├── hybrid/                   Antares study with GEMS components (input/system.yml, input/model-libraries/)
│   │   └── views/                GVB inputs: catalogs/, view-configs/, calendar.csv, taxonomy.yml
│   ├── gems/                     GEMS study
│   │   ├── input/                system, model-libraries, taxonomy, data-series, optim-config
│   │   └── views/                GVB inputs: catalogs/, view-configs/, calendar.csv
│   ├── known_differences.yml     differences with the legacy outputs, and why
│   └── empty_views.yml           View files expected without row, and why
├── scripts/                      run and compare
│   ├── run.sh                    run the pipelines, then the three checks below
│   ├── check_views.py            one View file per pattern of the view configs, no unexpected empty file
│   ├── check_studies.py          same GVB inputs, every library model used, same weekly cost
│   ├── compare_views.py          Views vs legacy outputs, with known_differences.yml
│   ├── convert_gemspy_tables.py  GemsPy's Simulation Tables in the column types of GVB
│   ├── legacy_outputs.py         reader of the legacy outputs
│   └── view_configs.py           reader of the patterns of the view configs
├── generation/                   how study/ was made; not needed to run
├── conftest.py                   runs each pipeline once per session, on a copy of scripts/ and study/
└── test_*.py                     the tests, see below
```

Each study is self-contained: it has all the inputs of its pipeline, and can be run or copied alone. The
catalogs, view configs, calendar, taxonomy and library are therefore present three times.
`check_studies.py` fails if they are not identical: change them in the three studies.

Changes from the layout proposed in the issue:

| Change | Why |
|---|---|
| `study/hybrid/` added, with the pipeline `simulator-hybrid` | GEMS components in a Simulator run take another path than legacy ones |
| No common `views/` folder: one in each study | Each study is self-contained |
| `views/libraries/` added in `legacy` | GVB needs the library, and a legacy study has none. The other studies have it in `input/model-libraries/` |
| No `gems/parameters.yml` | GemsPy does not read it (it is a file of antares-modeler) |
| The taxonomy of `gems` is in `input/`, not in `views/` | GemsPy refuses the library without it, and GVB reads the same file |
| More fields in `known_differences.yml` | See [Known differences](#known-differences) |

## Tests

```bash
export ANTARES_SOLVER=<antares-solver>     # without it, the simulator pipelines are skipped
uv run pytest tests/functional             # the three pipelines, about 40 s
uv run pytest tests/functional -m gemspy   # one pipeline: simulator, simulator_hybrid or gemspy
```

Each pipeline runs once per session, with `scripts/run.sh`, on a copy of `scripts/` and `study/` in a
temporary folder: the repository is not changed. The pipelines that the selected tests need start at the
same time. Without Antares Simulator, the tests of `simulator` and `simulator-hybrid` are skipped, except in
CI (`CI` set), where they fail. The unit test workflow ignores `tests/functional`.

| File | Checks, per pipeline |
|---|---|
| `test_simulation_tables.py` | the Simulation Tables as written by the producer: columns and types of GVB's schema, no empty required value, each scenario in one table |
| `test_gvb_runs.py` | phase 1: producer and GVB succeed; the View files of the view configs; their columns |
| `test_views_match_legacy.py` | phase 2: the Views match the legacy outputs, except `known_differences.yml`; details in `<work>/comparison/<pipeline>/` |
| `test_studies.py` | GVB inputs identical in the studies; every model used; weekly cost of `simulator-hybrid` and `gemspy` within 100 ppm of the legacy study |

Two tests are expected failures (strict: they fail when the cause is fixed, to remove the marker):

- the types of GemsPy's Simulation Tables (`Int64` instead of `UInt32`);
- the columns of the View files: GVB adds a column `maintain_order` to the View files of the patterns by
  year (`*_ind`), not to those with scenario statistics (`*_all`) (`select(..., maintain_order=True)` in
  `time_aggregator.py`).

### When a test fails

The failure message says what differs; the details are in the temporary folder of the session (in CI, the
artifact of the job).

| Failing test | Look at | Then |
|---|---|---|
| `test_pipeline_runs` | the end of the log of the pipeline, in the message | a failure of the producer, of GVB, or the Simulator writes other view configs than the committed ones: fix the cause |
| `test_columns_and_types_are_those_of_gvb`, `test_required_columns_have_values`, `test_one_table_per_scenario` | the column, type or scenario in the message | the producer changed its Simulation Tables: adapt GVB or report it to the producer |
| `test_view_files` | the missing, unexpected or empty View files in the message | a GVB regression, or a change of the view configs (update `empty_views.yml` if a file is empty on purpose) |
| `test_views_match_legacy_outputs` | the table of differences in no entry, and `comparison/<pipeline>/differences.parquet` (every difference, with its cause) | see below |
| `test_same_weekly_cost_as_the_legacy_study`, `test_every_model_has_a_component`, `test_gvb_inputs_identical_in_the_studies` | the message | the studies no longer describe the same problem, or a copy of the GVB inputs was changed alone |
| an expected failure that passes (`XPASS(strict)`) | the reason of the marker | the cause is fixed: remove the marker (see [Changes to expect](#changes-to-expect)) |

For a difference with the legacy outputs, decide where it comes from:

- **GVB** (the `simulator` pipeline is the strict check): a regression, fix GVB. Do not add an entry;
- **a new version of Antares Simulator or GemsPy**, or a change of the study: if the new values are right,
  add an entry to `known_differences.yml`, with the cause and the issue;
- **an upstream fix**: the entry of the difference that disappeared is listed under *entries to clean up*;
  remove it, or the values it no longer needs.

### CI

`.github/workflows/functional-tests.yml` runs on every push to `main`, on the pull requests that change
`tests/functional/` or the workflow, and by hand (*Run workflow*, with an optional Antares Simulator tag). It
downloads (and caches) the Antares Simulator release of `versions.json`, then runs one job per pipeline
(`pytest tests/functional -m <pipeline>`):

| Job | Fails the workflow |
|---|---|
| `simulator` | yes: the strict check of GVB |
| `simulator-hybrid`, `gemspy` | no, for information: they check few metrics (see `equivalent-optima` below) |

On failure, a job uploads its temporary folder (outputs, logs, Views, `comparison/`), without the study inputs.

To change the version of Antares Simulator: change the tag in `versions.json` (the release must have an
`antares-<version>-Ubuntu-22.04.tar.gz` asset), run the tests, and update `known_differences.yml` and, if
the legacy outputs change, `study/legacy/reference-outputs/` in the same pull request.

## Run from the command line

Requirements:

| Tool | Version | Remark |
|---|---|---|
| Antares Simulator | 10.3.0-rc5, the tag of `versions.json` (release; `develop` c016f4d365 gives the same values) | 10.2 is not enough: Views inputs, hour of the year in the Simulation Tables |
| GemsPy | 0.4.0 | installed with GVB |
| GEMS-ViewsBuilder | `main` | |

> **GemsPy 0.4.0 writes the integer columns of its Simulation Tables in `Int64`, GVB requires `UInt32`.**
> `run.sh` gives GVB a copy of the tables cast to the types of GVB (`convert_gemspy_tables.py`). The
> script fails if a value does not fit, and says when no cast is needed any more: it can then be removed.

```bash
export ANTARES_SOLVER=<antares-solver>
export GVB=<GVB env>/bin/gems-views-builder GEMSPY=<GVB env>/bin/gemspy PYTHON=<GVB env>/bin/python
scripts/run.sh                    # the three pipelines, less than 1 min
scripts/run.sh simulator          # one of them
```

`run.sh` runs the studies in place, without a copy. A run only adds `output/<run>/` (and `logs/` for the
Simulator) to a study, both ignored by git; the Views are in `output/<run>/views/output/`. The `output/` and
`logs/` folders of the studies to run are deleted first: copy the results to keep elsewhere. `work/` (or
`$WORK`) is also emptied, and has for each pipeline its log and a link to the output folder of the run.

`run.sh` fails if:

- a producer or GVB fails (`work/<pipeline>.log`);
- a View file of the view configs is missing, or has no row and is not in `empty_views.yml`;
- a view config that the Simulator writes differs from the one of `views/view-configs/`;
- the GVB inputs are not identical in the three studies;
- a library model has no component (except those listed in `check_studies.py`), or a weekly cost is more
  than 100 ppm away from the legacy study;
- a difference is not in `known_differences.yml`, or an entry of this file no longer matches one.

With `CHECKS=0`, `run.sh` only runs the pipelines: this is how the tests use it.

Results: `work/comparison/summary.csv` (one row per pipeline, view and metric) and
`work/comparison/differences.parquet` (every difference, with its cause). Expected result:

| Pipeline | Values compared | Differences, all listed | Largest gap on the weekly cost |
|---|---|---|---|
| `simulator` | 236,538 | 40,166 | reference |
| `simulator-hybrid` | 236,589 | 70,579 | 11 ppm |
| `gemspy` | 244,037 | 55,360 | 21 ppm |

The Simulator writes three stages of Simulation Tables. GVB must read one only, otherwise it adds them
up: `peak-shaving`, the last one, corresponds to the legacy outputs.

## What the studies model

Economy mode, weekly optimisation, 3 Monte-Carlo years, unit commitment `fast`. Simulated period: 3
weeks, days 29 to 49 (29 January to 18 February 2029, the year starts on a Monday), so with a change of
month. Synthetic series, drawn with a fixed seed.

- **Areas** `fr`, `be`, `de`; **districts** `west` (fr + be) and `europe` (all).
- **Links** `be_fr` (3 GW), `be_de` (2 GW), `de_fr` (3 GW, hurdle cost 0.5 EUR/MWh).
- **Thermal**: 9 clusters (nuclear, lignite, hard coal, gas, oil), most with minimum stable power,
  start-up and fixed costs, plus the peaker and the CHP below.
- **Renewables**: 6 clusters in production factor, plus the solar farm below.
- **Six objects** modelled as GEMS components in the hybrid study:

| Object | Legacy study | GEMS component (hybrid study) |
|---|---|---|
| peaker, `fr`, gas, 2 x 300 MW | thermal cluster `peaker` | `fr_gems_peaker` |
| battery, `be`, 1 GW / 4 GWh | short-term storage `battery` | `be_gems_battery` |
| solar farm, `de`, 2.5 GW | renewable cluster `solar_farm` (power generation) | `de_gems_solar_farm` |
| CHP, `de`, 4 x 500 MW, must-run | thermal cluster `chp` (mixed fuel) | `de_gems_chp` |
| misc. generation, `be`, 8 technologies | misc. generation columns | `be_gems_<technology>` |
| hydro reservoir, `fr`, 500 MW, 50 GWh | hydro storage | `fr_gems_hydro` |

Events: 5 hours of loss of load in `fr` and 14 hours of peaker (one year), congestion on every link in
both directions. The output settings give all the granularities, by year and in synthesis, with different
filters for each area and link: 9 patterns for the area view, 10 for the link view.

Components of each model of `antares_legacy_models` 2.6.0:

| Model | legacy | hybrid | gems |
|---|---|---|---|
| `area`, `load`, `link` | 3 each | 3 each | 3 each |
| `renewable` | 7 | 7 | 7 |
| `miscellaneous_generation` | 8 | 8 | 8 |
| `thermal` | 11 | 10 | 0: `thermal_fast` instead |
| `thermal_must_run` | 0: the Simulator declares the CHP as `thermal` | 1 | 1 |
| `short_term_storage` | 1 | 1 | 1 |
| `long_term_storage` | 1 | 1 | 1 |
| `thermal_fast` (second library, GEMS study only) | | | 10 |

**Not covered**: spilled energy (always 0), loss of load in two areas in the same hour, minimum up and
down times above 1 hour, unit commitment `accurate`, water values (`H_VAL`, `H_COST`), binding
constraints. The hydro inputs neutralise the legacy hydro heuristic (constant inflows and rule curves),
which `long_term_storage` does not reproduce (converter #178).

## How the studies were generated

The generated studies are versioned, and CI must not generate them: the reference results must not change with
the version of the Simulator under test. After a change in `generation/` or a new version of the converter,
rebuild, check with `run.sh` and commit `study/` in the same pull request.

`generation/build.sh` rebuilds `study/`, except `known_differences.yml` and `empty_views.yml`, in about 30 s. It also
removes the outputs of the previous runs. It needs the environment of the
[converter](https://github.com/AntaresSimulatorTeam/AntaresLegacyModels-to-GEMS-Converter) (`main`
f225558, with antares_craft 0.21.0) and `antares-solver`:

```bash
export CONVERTER_PYTHON=<converter env>/bin/python CONVERTER=<converter env>/bin/antares-to-gems
export ANTARES_SOLVER=<antares-solver>
generation/build.sh
```

1. **Legacy study**: antares_craft, from the definition in `study_data.py`. The time-series numbers are
   fixed in the scenario builder.
2. **Hybrid study**: the same, with the six objects in `input/system.yml` instead of the legacy inputs.
3. **GEMS study**: the converter in FULL mode on the legacy study, then the manual steps listed below.
4. **Reference outputs**: one run of the legacy study.
5. **GVB inputs**, the same in each study:

| File | Origin |
|---|---|
| `libraries/`, `catalogs/`, `taxonomy.yml` | converter package, unchanged. The taxonomy is the flattened one: GVB does not read nested categories yet (#54) |
| `view_config_{area,link,thermal,sts,renewable}.yml` | written by the Simulator for the legacy study, from its output settings. Also valid for the GEMS study, whose areas and links are renamed (below) |
| `view_config_digest_{area,link}.yml` | converter package, with the two districts added as extra locations |
| `calendar.csv` | written by the build: no producer writes it yet (Antares_Simulator #4115). GVB wants indices from 0, the simulation starts at hour 672: the hours before have block -1, which matches nothing |

The converter does not do everything the GEMS study needs. `build_gems_study.py` does the rest: these are
**manual steps after the converter**, and its output alone does not give this study.

| Manual step | Converter issue |
|---|---|
| areas and links renamed without the suffixes of the converter: `fr_node` → `fr`, `be_fr_link` → `be_fr` | #231 |
| property `name` of the clusters and storages set to the component id: `ccgt` → `fr_thermal_ccgt` | #231 |
| time scope, scenarios, weekly blocks in `optim-config.yml` | #179 |
| `input/taxonomy.yml` | none |
| districts, as properties of the areas | none |
| removal of the hydro storages of areas without reservoir | #59 |
| the `fast` unit commitment | below |

The first two follow the naming rule of the Simulator, which adds no `_node` or `_link`. The converter is to
conform to it (#231).

### The fast unit commitment

Legacy `fast` solves each week twice: first without minimum stable power, start-up or fixed costs, then
with a minimum generation computed from the first solution. GemsPy has the same heuristic, but the
converter always produces the linear relaxation of `accurate`, without a warning. To compare the same
model, `generation/thermal_fast/` and `build_gems_study.py` add:

- the model `thermal_fast` and its template (converter PR #170, #176);
- `integer-strategy: heuristic / fast` on the components, and the heuristic in `optim-config.yml` (no
  issue; without them GemsPy ignores the minimum stable power).

GemsPy requires both results of the heuristic to be used, and its examples also limit the *maximum*
generation. Legacy does not, and no unit could then start in the second solve. The maximum is therefore
bound to an unused variable, `heuristic_max_generation` (no issue).

The Simulator documentation lists the heuristics of antares-modeler as under development: this study has been
run with GemsPy only.

## Known differences

`study/known_differences.yml` keeps the format of the issue, with more fields so that an entry hides
nothing else than the difference it describes; its header describes them. In short: `metric`, `pipeline`
and `reason` are required; `view`, `location`, `breakdown`, `granularity` and `scenario` narrow the entry;
all accept lists. Two fields need an explanation:

- `kind`: `value` (default), `missing` (legacy prints a value, the view has no row) or `extra` (the
  opposite, or a row without date). Rows that legacy never prints, such as the standard deviation of
  `LOLP`, are counted apart and are not differences.
- `varies: true`: the difference depends on which optimal solution the solver returns. The entry is not
  an error when it matches; its metrics without any difference in a run are listed, to review whether the
  entry is still needed.

A value matches within the rounding of the legacy output. For `simulator-hybrid` and `gemspy`, which solve
another problem, 1e-4 relative or 1e-3 absolute is also accepted.

| Cause | Pipelines | Metrics | Explanation | To fix in |
|---|---|---|---|---|
| `must-run-not-written` | simulator | thermal metrics, emissions, costs, `RES_LOAD` in `de` and `europe` | no Simulation Table row for must-run clusters | Antares_Simulator #4123 (PR) |
| `link-outputs-not-written` | simulator, hybrid | `HURDLE_COST`, `MARG_COST` of `be_fr`, `be_de` | no row for links without hurdle cost | Antares_Simulator #4118, GVB #160 |
| `link-marginal-cost` | all | `MARG_COST` | another definition than legacy | Antares_Simulator #4119, converter #225 |
| `thermal-min-generation` | simulator, hybrid | `MIN_GEN`, `PROFIT` | wrong minimum generation | Antares_Simulator #4120 |
| `storage-cashflow-rounding` | simulator | `CASHFLOW` | rounded to the euro every hour | Antares_Simulator #4121 |
| `district-row-balance` | all | `ROW_BAL` of districts, by year | legacy prints 0, but the right sum in the synthesis | Antares_Simulator, no issue |
| `district-must-run-group` | hybrid, gemspy | `DTG_BY_TECHNOLOGY`, mixed fuel, `europe` | legacy leaves out of districts the groups with must-run clusters only | Antares_Simulator, no issue |
| `constant-parameter-undated` | hybrid | `AVL_DTG` | a constant parameter gives a row without date | no issue (GVB #84 is close) |
| `unit-commitment-costs` | all | `NODU`, `NP_COST`, `OP_COST`, `OV_COST` | legacy smooths the units on over the year | accepted |
| `probability-aggregation` | all | `LOLP`, `CONG_PROB_*` | legacy: share of years with such an hour; Views: share of hours | accepted, converter #159 |
| `absent-object` | all | hydro and misc. generation, `MIN_GEN` | legacy prints 0 for an object that does not exist | accepted |
| `renewable-rounding` | gemspy | `RES_GENERATION`, `RES_LOAD`, `UNSP_ENRG` | legacy rounds renewables to the MW | accepted |
| `equivalent-optima` | hybrid, gemspy | dispatch, prices, flows, storages | several solutions have the same cost | accepted |

**What each pipeline really tests.** Without any difference:

- `simulator`: load, prices, balance, renewables, storages, flows, congestion fees, unsupplied energy,
  loss-of-load hours. It is the strict check of GVB.
- `simulator-hybrid`: load, renewables, residual load, unsupplied energy, loss-of-load hours.
- `gemspy`: load, available thermal power, spilled energy, loss-of-load hours.

`equivalent-optima` covers all the metrics that depend on the dispatch: for `simulator-hybrid` and `gemspy`,
an error of GVB on these metrics only would not be seen, except through the `simulator` pipeline. To shorten
this list, the studies need a single optimal solution (e.g. a small cost on the storages and links).

## Other things a test must handle

- **Ids.** The component ids are the same in the three pipelines (`fr`, `be_fr`, `fr_thermal_ccgt`), except
  the six objects of the hybrid study. For the GEMS study, this comes from the manual renaming: a direct
  output of the converter has `fr_node` and `be_fr_link`, which the `location-filter` of the view configs
  does not match.
- **Cluster names.** The property `name`, shown in `breakdown_properties`, is the component id
  (`fr_thermal_ccgt`) in the three pipelines; the legacy outputs have `ccgt`, which `compare_views.py` uses.
  For the GEMS study, this also comes from a manual step: the converter writes `ccgt`, and GVB would then add
  up the clusters of the same name in a district (`ccgt` of `fr`, `be` and `de` in one row of `europe`).
- **Empty view.** `view_storage--month_ind` has no row: its filter keeps `fr`, which has no storage. It
  is listed in `study/empty_views.yml`.
- **`scenario_id`** has the integer type of the Simulation Table, `UInt32` (GemsPy's tables are converted
  first). The column order differs between `*_ind` and `*_all` files.
- **Districts** are in `metric_location` with the areas, in the cluster views too, where legacy prints
  nothing.
- **Percentages.** `LOLP` and `CONG_PROB_*` are fractions in the Views and percentages in legacy.
- **District `LOLD` and `NPCAP_HOURS`.** Legacy counts an hour once, the Views once per area. It does not
  show here: no hour has a loss of load in two areas.

## Changes to expect

These pull requests and issues will change the results or the way to run. Update the study,
`known_differences.yml` or this file when they are released:

- Antares_Simulator #4117 (link ids `be@fr`: the links of the GEMS study must then be renamed the same way, in
  `build_gems_study.py`) and #4115 (calendar), both merged and in v10.3.0-rc7, not in the rc5 used here;
  #4123 (must-run clusters);
- converter #170 (`thermal_fast`; the GEMS study can then use it), #186 (renamed library fields) and #231 (ids
  and `name` of the Simulator: `build_gems_study.py` then stops, remove the two manual steps);
- GemsPy #395 (integer columns in `UInt32`): remove `convert_gemspy_tables.py`, its call in `run.sh` and the
  expected-failure marker of `test_columns_and_types_are_those_of_gvb` (the conversion script and the test
  say when);
- GVB: the column `maintain_order` of the View files fixed: remove the expected-failure marker of
  `test_view_columns`;
- Antares Simulator 10.3.0 released: change the tag in `versions.json` (see [CI](#ci));
- a single optimal solution in the studies: remove the `equivalent-optima` entries that no longer match, and
  make `simulator-hybrid` and `gemspy` fail the workflow (`blocking: true` in `functional-tests.yml`).
