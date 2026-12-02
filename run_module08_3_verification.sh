#!/usr/bin/env bash
# Module 08.3 - Transition Finalization & Visual Acceptance (macOS / Linux).
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
OPT="${1:---all}"; ARG="${2:-}"
AA=tools/animation_authoring
R="$ROOT/tests/animation/results"; mkdir -p "$R/football"; touch "$R/.gdignore"
TMP="${M83_TMP:-/tmp/m83}"; mkdir -p "$TMP"
LOG="$R/run_module08_3.log"; : > "$LOG"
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
# Usage: ./run_module08_3_verification.sh [option] [arg]      Optional env: GODOT_PATH=/path/to/Godot_v4.7.2
#   --all            everything below in order (default)
#   --audit          baseline audit of the 15 transitions (08.2 clips + profiles, replica == Godot 08.2 numbers)
#   --bridge         build the 15 bridge tables (transition_bridges_v1.json)            [--bridge "run->normal_shot,..." = only those]
#   --transition K   validate ONE transition K (e.g. run->normal_shot): Godot metric V2, 6 phases
#   --transitions    all 15 Golden transitions (Godot, 6 phases, 1x) + replica parity + continuity / endpoints
#   --sprint         sprint geometry localization (08.2 / 08.3), refinement, Godot batch, sprint regression (contacts, loops, gate)
#   --visual         visual validator: new fixtures + holdouts + sprint renders, merge with lineart_v1
#   --acceptance     Golden gate + Golden visual acceptance dossier (gameplay-scale renders)
#   --ball           ball-contact regression (clip level + after transitions + negatives)
#   --runtime        runtime sequence / interrupts / events / 22 characters / variable dt, frozen playback
#   --holdout        fresh transition holdout (random phases seed 8308, speeds 0.5 / 1 / 1.5 / 2)
#   --regression     rig integrity + isolated 03.1-06.2 chain (policy 1.1) + historical suites (08 / 08.1 / 08.2)
#   --benchmark      08.2 snapshot vs 08.3, 3 runs each, sequential, same machine
#   --render         review images / GIFs
#   --package        reports + tests T00-T51 + module08_3_review_light.zip (+ integrity)
# Exit: 0 every step passed, 1 a step failed, 2 bad option, 3 Godot 4.7.2 not found. A skipped mandatory step is a failure, never a PASS.
audit() { step audit "$PY" $AA/transition_analysis_083.py audit; }
bridge() { if [ -n "$ARG" ]; then step bridge "$PY" $AA/transition_bridge.py build --only "$ARG" --jobs 2; else step bridge "$PY" $AA/transition_bridge.py build --jobs 2; fi; }
one() { step transition_one "${G[@]}" -s res://tests/animation/run_golden_tests_083.gd -- --out=res://tests/animation/results/m083/one_transition.json --only="$ARG"; }
transitions() { step transitions_083 "${G[@]}" -s res://tests/animation/run_golden_tests_083.gd -- --out=res://tests/animation/results/m083/golden_transitions_v083.json
                step transitions_082_rerun "${G[@]}" -s res://tests/animation/run_golden_tests_083.gd -- --out=res://tests/animation/results/m083/golden_transitions_082_rerun.json --no-bridge --football-registry=res://tests/animation/baseline/registry_v3_082_snapshot.json
                step parity "$PY" $AA/transition_analysis_083.py parity; step continuity "$PY" $AA/transition_analysis_083.py continuity; }
sprint() { step sprint_geo_082 "${G[@]}" -s res://tests/animation/sprint_geometry_083.gd -- --out=res://tests/animation/results/m083/sprint_geometry_v082.json
           step sprint_refine "$PY" $AA/sprint_refine_083.py
           step sprint_batch "$PY" $AA/animation_tool.py batch --manifest assets/animations/football_v3_3/football_batch_v3_3.json --out tests/animation/results/football_v3_3/batch_report.json
           step sprint_geo_083 "${G[@]}" -s res://tests/animation/sprint_geometry_083.gd -- --clip=res://assets/animations/football_v3_3/locomotion/sprint.json --out=res://tests/animation/results/m083/sprint_geometry_v083.json
           step sprint_reports "$PY" $AA/golden_083.py sprint_reports; step registry "$PY" $AA/golden_083.py registry; step sprint_geometry "$PY" $AA/golden_083.py sprint_geometry
           step frozen "$PY" $AA/golden_083.py frozen; step contacts "$PY" $AA/golden_083.py contacts; step loops "$PY" $AA/golden_083.py loops; }
visual() { step visual_sprint "$PY" $AA/visual_validator_083.py render --clips sprint; step visual_fixtures "$PY" $AA/visual_validator_083.py render
           step visual_holdout2 "$PY" $AA/visual_validator_083.py holdout2; step visual_merge "$PY" $AA/visual_validator_083.py merge; }
acceptance() { step golden_gate "$PY" $AA/golden_083.py gate; step golden_visual "$PY" $AA/golden_visual_083.py; }
ball() { step ball "$PY" $AA/ball_regression_083.py; }
runtime() { step runtime "${G[@]}" -s res://tests/animation/run_transition_runtime_083.gd -- --out=res://tests/animation/results/m083/transition_runtime.json
            step frozen_playback "${G[@]}" -s res://tests/animation/frozen_playback_083.gd -- --out=res://tests/animation/results/m083/frozen_playback.json; }
holdout() { for sp in 0.5 1.0 1.5 2.0; do step holdout_$sp "${G[@]}" -s res://tests/animation/run_golden_tests_083.gd -- --out=res://tests/animation/results/m083/golden_transitions_holdout_$sp.json --phases=0.0613,0.1427,0.2238,0.3391,0.4174,0.4952,0.5866,0.6487,0.7323,0.8105,0.8761,0.9548 --speed=$sp; done; }
regression() { step rig_integrity "$PY" $AA/rig_integrity.py verify; step isolated_chain "$PY" $AA/isolated_regression_083.py
               step godot_m08 "${G[@]}" -s res://tests/animation/run_football_tests.gd -- --out=res://tests/animation/results/m083/football_godot_tests_v3.json
               step godot_m081 "${G[@]}" -s res://tests/animation/run_football_tests_081.gd -- --out=res://tests/animation/results/m083/godot_081_v3.json
               step python_m08 env FOOTBALL_LIB_VERSION=3 "$PY" tests/animation/football_python_tests.py
               step golden_tests_082 "$PY" tests/animation/football_python_tests_082.py; }
benchmark() { for i in 1 2 3; do step bench_083_$i "${GR[@]}" -s res://tests/animation/benchmark_083.gd -- --out=res://tests/animation/results/m083/benchmark_083_$i.json
              step bench_082_$i "${GR[@]}" -s res://tests/animation/benchmark_083.gd -- --out=res://tests/animation/results/m083/benchmark_082_$i.json --football-registry=res://tests/animation/baseline/registry_v3_082_snapshot.json; done; }
render() { step review_assets "$PY" $AA/review_083.py; }
package() { step reports "$PY" $AA/build_module08_3_report.py; step tests_083 "$PY" tests/animation/football_python_tests_083.py; step package "$PY" $AA/package_083.py
            step tests_083_final "$PY" tests/animation/football_python_tests_083.py; }
case "$OPT" in
  --all) audit; bridge; sprint; transitions; visual; acceptance; runtime; ball; holdout; regression; benchmark; render; package;;
  --audit) audit;; --bridge) bridge;; --transition) one;; --transitions) transitions;; --sprint) sprint;; --visual) visual;; --acceptance) acceptance;;
  --ball) ball;; --runtime) runtime;; --holdout) holdout;; --regression) regression;; --benchmark) benchmark;; --render) render;; --package) package;;
  *) echo "tuy chon khong hop le: $OPT"; exit 2;;
esac
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module08_3_verification.sh","option":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4]),"failed_steps":int(sys.argv[6]),"windows":"NOT_TESTED (ps1/bat written, never executed on Windows)"},open(sys.argv[5],"w"),indent=2)' \
  "$OPT" "$GODOT" "$GV" "$STEPS" "$R/run_manifest_module08_3.json" "$FAILED"
echo "failed steps: $FAILED (manifest: tests/animation/results/run_manifest_module08_3.json)"
[ $FAILED -eq 0 ] && exit 0 || exit 1
