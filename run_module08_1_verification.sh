#!/usr/bin/env bash
# Module 08.1 - Football Motion Refinement & Contact Continuity (macOS / Linux).
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
OPT="${1:---all}"; ARG="${2:-}"
AA=tools/animation_authoring
R="$ROOT/tests/animation/results"; mkdir -p "$R/football"; touch "$R/.gdignore"
TMP="${M81_TMP:-/tmp/m81}"; mkdir -p "$TMP"
LOG="$R/run_module08_1.log"; : > "$LOG"
EXPECTED="4.7.2"
CANDS=()
[ -n "${GODOT_PATH:-}" ] && CANDS+=("$GODOT_PATH")
for n in godot godot4 Godot; do command -v "$n" >/dev/null 2>&1 && CANDS+=("$(command -v "$n")"); done
for p in /Applications/Godot.app/Contents/MacOS/Godot "$HOME/Applications/Godot.app/Contents/MacOS/Godot" "$ROOT"/tools/godot/Godot* /opt/godot/Godot* "$HOME"/Downloads/Godot*; do
  [ -x "$p" ] && [ -f "$p" ] && CANDS+=("$p")
done
GODOT=""; GV=""
for p in "${CANDS[@]}"; do v="$("$p" --version 2>/dev/null | head -1)"; case "$v" in "$EXPECTED"*) GODOT="$p"; GV="$v"; break;; esac; done
if [ -z "$GODOT" ]; then echo "KHONG TIM THAY Godot $EXPECTED. Dat GODOT_PATH=/duong/dan/Godot"; exit 3; fi
export GODOT_BIN="$GODOT" GODOT_PATH="$GODOT"
PY="$(command -v python3 || command -v python)"
"$PY" -m pip install --quiet numpy pillow scipy >/dev/null 2>&1
WRAP=(); if [ "$(uname)" = "Linux" ] && [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null; then WRAP=(xvfb-run -a -s "-screen 0 1920x1400x24"); fi
G=("$GODOT" --headless --audio-driver Dummy --path "$ROOT")
GR=("${WRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3)
STEPS="[]"; FAILED=0
step() {
  local name="$1"; shift
  echo "== $name"; { echo "===== $name | $(date -Iseconds 2>/dev/null || date)"; echo "$*"; } >> "$LOG"
  "$@" >> "$LOG" 2>&1; local code=$?
  echo "exit=$code" >> "$LOG"; echo "   exit=$code"
  [ $code -ne 0 ] && FAILED=$((FAILED + 1))
  STEPS=$("$PY" -c 'import json,sys;s=json.loads(sys.argv[1]);s.append({"name":sys.argv[2],"exit_code":int(sys.argv[3])});print(json.dumps(s))' "$STEPS" "$name" "$code")
}
# Usage: ./run_module08_1_verification.sh [option]          Optional env: GODOT_PATH=/path/to/Godot_v4.7.2
#   --all          everything below in order (default)
#   --audit        baseline audit (F11/F12/F27 reproduced on the Module 08 library, root-cause classification)
#   --contact      contact / loop continuity audit of the candidate (v2) + kick regression
#   --golden       golden six: regenerate + validate (idle carried over)
#   --library      full library v2: specs -> clips -> Godot batch (validate / evaluate / export) -> registry
#   --visual       visual validator v2 (FULL sampling, 2 shards) + negative fixtures + joint-local v2.1
#   --tests        Module 08 tests on v2 (Python + Godot) + Module 08.1 tests (R00-R54, Godot + Python) + quality gate
#   --regression   rig integrity + Module 07 suite + portable isolated 03.1-06.2 chain (mount namespace, TD-34)
#   --benchmark    benchmark Module 08 (v1 registry) vs 08.1 (v2), same machine
#   --render       review images + GIFs
#   --package      reports + manifests + module08_1_review_light.zip
# Exit: 0 every step passed, 1 a step failed, 2 bad option, 3 Godot 4.7.2 not found. A skipped mandatory step is a failure, never a PASS.
V2REG=assets/animations/registry/football_animation_registry_v2.json
audit() { step audit_baseline "$PY" $AA/audit_081.py --label module08_baseline; }
contact() { step audit_candidate "$PY" $AA/audit_081.py --registry $V2REG --label candidate_v2; step kick_regression "$PY" $AA/kick_regression_081.py; }
library() { step specs_v2 "$PY" $AA/football_specs_v2.py; step build_v2 "$PY" $AA/football_library.py build --version 2 --jobs 2 ${1:+--only $1}
            step godot_import "${G[@]}" --import; step godot_batch_v2 "$PY" $AA/animation_tool.py batch --manifest assets/animations/football_v2/football_batch_v2.json --out tests/animation/results/football_v2/batch_report.json
            step registry_v2 "$PY" $AA/football_library.py registry --version 2; }
visual() { step visual_s0 "$PY" $AA/visual_validator_v2.py --shard 0/2 --out tests/animation/results/visual_v2/s0 & step visual_s1 "$PY" $AA/visual_validator_v2.py --shard 1/2 --out tests/animation/results/visual_v2/s1; wait
           step visual_merge "$PY" -c 'import json;from pathlib import Path;d=Path("tests/animation/results/visual_v2");a=json.loads((d/"s0/visual_validation_v2.shard0.json").read_text());b=json.loads((d/"s1/visual_validation_v2.shard1.json").read_text());[v.__setitem__("frames_dir","s0/frames") for v in a["clips"].values()];[v.__setitem__("frames_dir","s1/frames") for v in b["clips"].values()];a["clips"].update(b["clips"]);(d/"visual_validation_v2.json").write_text(json.dumps(a,indent=1))'
           step visual_fixtures "$PY" $AA/visual_validator_v2.py --fixtures; step visual_v2_1 "$PY" $AA/visual_exposure_roi.py; }
tests() { step godot_m08_suite_v2 "${G[@]}" -s res://tests/animation/run_football_tests.gd -- --out=res://tests/animation/results/m081/football_godot_tests_v2.json
          step godot_m081_v2 "${G[@]}" -s res://tests/animation/run_football_tests_081.gd -- --out=res://tests/animation/results/m081/godot_081_v2.json
          step godot_m081_v1 "${G[@]}" -s res://tests/animation/run_football_tests_081.gd -- --out=res://tests/animation/results/m081/godot_081_v1.json --football-registry=v1
          step gate_v2 env FOOTBALL_LIB_VERSION=2 "$PY" $AA/football_gate.py
          step python_m08_suite_v2 env FOOTBALL_LIB_VERSION=2 "$PY" tests/animation/football_python_tests.py
          step python_m081 "$PY" tests/animation/football_python_tests_081.py; }
regression() { step rig_integrity "$PY" $AA/rig_integrity.py verify
               step module07_suite "${G[@]}" -s res://tests/animation/run_animation_tests.gd -- --out=res://tests/animation/results/m081/m07/
               step isolated_chain "$PY" $AA/isolated_regression_081.py; }
benchmark() { step bench_v1 "${GR[@]}" -s res://tests/animation/benchmark_08.gd -- --out=res://tests/animation/results/m081/benchmark_v1.json --football-registry=v1
              step bench_v2 "${GR[@]}" -s res://tests/animation/benchmark_08.gd -- --out=res://tests/animation/results/m081/benchmark_v2.json; }
render() { step review_assets "$PY" $AA/review_081.py; }
package() { step reports "$PY" $AA/build_module08_1_report.py; step package "$PY" $AA/package_081.py; }
case "$OPT" in
  --all) audit; library; contact; visual; tests; regression; benchmark; render; package;;
  --audit) audit;; --contact) contact;; --golden) library walk,run,sprint,short_pass,normal_shot; contact;; --library) library; contact;;
  --visual) visual;; --tests) tests;; --regression) regression;; --benchmark) benchmark;; --render) render;; --package) package;;
  *) echo "tuy chon khong hop le: $OPT"; exit 2;;
esac
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module08_1_verification.sh","option":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4]),"failed_steps":int(sys.argv[6]),"windows":"NOT_TESTED (ps1/bat written, never executed on Windows)"},open(sys.argv[5],"w"),indent=2)' \
  "$OPT" "$GODOT" "$GV" "$STEPS" "$R/run_manifest_module08_1.json" "$FAILED"
echo "failed steps: $FAILED (manifest: tests/animation/results/run_manifest_module08_1.json)"
[ $FAILED -eq 0 ] && exit 0 || exit 1
