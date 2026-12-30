#!/usr/bin/env bash
# Run the pipelines on the studies, in place, then compare the Views with the legacy outputs.
#
#   simulator          antares-solver on study/legacy, then GVB
#   simulator-hybrid   antares-solver on study/hybrid, then GVB
#   gemspy             GemsPy on study/gems, then GVB
#
# The results are in study/<study>/output/<run>, with the Views in views/output. The output/ and logs/
# folders of the studies to run are deleted first.
#
# Usage: run.sh [pipeline]...     (default: the three; they run at the same time, about 1 min)
# Env:   ANTARES_SOLVER, GEMSPY, GVB (executables), PYTHON (with polars and pyyaml: the GVB environment)
#        WORK   work folder, emptied first (default: work/ next to study/; it must be absent or have
#               been created by this script). It has, for each pipeline, its log and a link to the
#               output folder of this run
#        STAGE  Simulator stage read by GVB. Only one, otherwise GVB adds the stages up. The last one,
#               peak-shaving, gives the results of the legacy outputs.
#        CHECKS 0: run the pipelines only, without the checks and the comparison (pytest runs them)
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
STUDY="$HERE/study"
WORK="${WORK:-$HERE/work}"
STAGE="${STAGE:-peak-shaving}"
PYTHON="${PYTHON:-python3}"
export PYTHONDONTWRITEBYTECODE=1

run_producer() {  # run_producer <pipeline> <study folder> <command>...: links the output folder in WORK
  local pipeline="$1" study="$2" out
  shift 2
  rm -rf "${study:?}/output" "${study:?}/logs"
  "$@"
  out="$(find "$study/output" -mindepth 1 -maxdepth 1 -type d)"
  [[ -d "$out" ]] || { echo "one folder expected in $study/output, found: ${out:-none}" >&2; return 1; }
  ln -s "$out" "$WORK/$pipeline"
}

gvb() {  # gvb <pipeline> <study folder> <system file> <libraries folder> <taxonomy> <simulation table glob>
  mkdir -p "$WORK/$1/views/output" "$WORK/$1/views/logs"
  "${GVB:-gems-views-builder}" --system "$3" --libraries-dir "$4" --taxonomy "$5" \
    --catalogs-dir "$2/views/catalogs" --view-configs "$2/views/view-configs/view_config_*.yml" \
    --calendar "$2/views/calendar.csv" --simulation-tables "$6" \
    --output-dir "$WORK/$1/views/output" --log-dir "$WORK/$1/views/logs"
}

run_simulator() {  # run_simulator <pipeline> <study folder> <libraries folder>
  local out="$WORK/$1" config
  run_producer "$1" "$2" "${ANTARES_SOLVER:-antares-solver}" --output=all --parquet -i "$2"
  # the committed view configs must be those that the Simulator writes
  for config in area link thermal sts renewable; do
    diff "$2/views/view-configs/view_config_$config.yml" "$out/views/input/view_config_$config.yml"
  done
  gvb "$1" "$2" "$out/views/input/system-for-views.yml" "$3" "$2/views/taxonomy.yml" \
    "$out/simulation-tables/*$STAGE*.parquet"
}

run_gemspy() {  # run_gemspy <pipeline> <study folder>
  run_producer "$1" "$2" "${GEMSPY:-gemspy}" --study "$2"
  # GemsPy writes Int64 where GVB requires UInt32: GVB reads a converted copy (see the script)
  "$PYTHON" "$HERE/scripts/convert_gemspy_tables.py" "$WORK/$1/simulation_table" "$WORK/$1/views/simulation_table"
  gvb "$1" "$2" "$2/input/system.yml" "$2/input/model-libraries" "$2/input/taxonomy.yml" \
    "$WORK/$1/views/simulation_table/scenario-*.parquet"
}

pipelines=("$@")
[[ ${#pipelines[@]} -eq 0 ]] && pipelines=(simulator simulator-hybrid gemspy)
if [[ -e "$WORK" ]]; then
  [[ -f "$WORK/.created-by-run-sh" ]] || { echo "$WORK exists and was not created by run.sh" >&2; exit 2; }
  rm -rf "$WORK"
fi
mkdir -p "$WORK"
touch "$WORK/.created-by-run-sh"

declare -A pids
for pipeline in "${pipelines[@]}"; do
  case "$pipeline" in
    simulator) command=(run_simulator simulator "$STUDY/legacy" "$STUDY/legacy/views/libraries") ;;
    simulator-hybrid) command=(run_simulator simulator-hybrid "$STUDY/hybrid" "$STUDY/hybrid/input/model-libraries") ;;
    gemspy) command=(run_gemspy gemspy "$STUDY/gems") ;;
    *) echo "unknown pipeline: $pipeline" >&2; exit 2 ;;
  esac
  # a new shell: `set -e` has no effect in a function called with `||`
  ( set -e; "${command[@]}" ) > "$WORK/$pipeline.log" 2>&1 &
  pids[$pipeline]=$!
done
failed=0
for pipeline in "${pipelines[@]}"; do
  if wait "${pids[$pipeline]}"; then
    echo "$pipeline: done"
  else
    failed=1
    echo "$pipeline: FAILED, end of $WORK/$pipeline.log:"
    tail -15 "$WORK/$pipeline.log"
  fi
done
[[ $failed -eq 0 ]] || exit 1
[[ "${CHECKS:-1}" == 0 ]] && exit 0

status=0
"$PYTHON" "$HERE/scripts/check_views.py" "$STUDY" "$WORK" || status=1
"$PYTHON" "$HERE/scripts/check_studies.py" "$STUDY" "$WORK" || status=1
"$PYTHON" "$HERE/scripts/compare_views.py" "$STUDY" "$WORK" || status=1
exit $status
