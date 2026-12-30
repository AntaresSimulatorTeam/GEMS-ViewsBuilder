#!/usr/bin/env bash
# Rebuild study/{legacy,hybrid,gems}. known_differences.yml and empty_views.yml are written by hand and
# are not touched.
# The outputs of the previous runs (study/*/output) are removed with the old studies.
# Not needed to run the studies: scripts/run.sh uses the files of study/ as they are.
#
# Env: CONVERTER_PYTHON, CONVERTER   python and antares-to-gems of the converter environment
#                                    (it has antares_craft)
#      ANTARES_SOLVER                run once on the legacy study, for the reference outputs and the
#                                    view configs that the Simulator generates
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
STUDY="$HERE/../study"
PY="${CONVERTER_PYTHON:-python3}"
export CONVERTER="${CONVERTER:-antares-to-gems}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
export PYTHONDONTWRITEBYTECODE=1

PACKAGE="$("$PY" -c 'import antares_gems_converter as c, pathlib; print(pathlib.Path(c.__file__).parent)')"
"$PY" "$HERE/build_antares_studies.py" "$WORK" "$PACKAGE/libs/antares_historic/antares_legacy_models.yml"
"$PY" "$HERE/build_gems_study.py" "$WORK" "$PACKAGE"

"${ANTARES_SOLVER:-antares-solver}" --output=all --parquet -i "$WORK/legacy" > "$WORK/solver.log" 2>&1 \
  || { tail -30 "$WORK/solver.log"; exit 1; }
# the study itself must stay without output
mv "$WORK/legacy/output" "$WORK/output"
rm -rf "$WORK/legacy/logs"
output="$(ls -d "$WORK"/output/*/)"
mkdir "$WORK/legacy/reference-outputs"
cp -r "$output/economy" "$output/annualSystemCost.txt" "$WORK/legacy/reference-outputs/"
"$PY" "$HERE/build_views_inputs.py" "$PACKAGE" "$output" "$WORK"

mkdir -p "$STUDY"
for part in legacy hybrid gems; do
  # git keeps no empty folder, and the studies must be the same after a clone
  find "$WORK/$part" -type d -empty -delete
  rm -rf "${STUDY:?}/$part"
  mv "$WORK/$part" "$STUDY/$part"
done
echo "written: $(cd "$STUDY" && pwd)"
