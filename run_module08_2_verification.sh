#!/usr/bin/env bash
# Module 08.2 - Golden Motion Quality Gate (macOS / Linux).
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
OPT="${1:---all}"; ARG="${2:-}"
AA=tools/animation_authoring
R="$ROOT/tests/animation/results"; mkdir -p "$R/football"; touch "$R/.gdignore"
TMP="${M82_TMP:-/tmp/m82}"; mkdir -p "$TMP"
LOG="$R/run_module08_2.log"; : > "$LOG"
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
# Usage: ./run_module08_2_verification.sh [option]          Optional env: GODOT_PATH=/path/to/Godot_v4.7.2
#   --all          everything below in order (default)
#   --golden       Golden specs v3 -> 5 clips -> Godot batch (validate / evaluate / export) -> registry v3 (24 clips + gk_recover frozen)
#   --analysis     frozen manifest + regeneration proof, contact boundaries (global vs Golden), loop seams, Golden gate
#   --transitions  Golden transition test (15 transitions x 6 phases) on v2 (08.1 profiles) and v3 (08.2 profiles)
#   --visual       visual validator v3 (2 shards: fixtures + static tear envelope + Golden Six at 30 Hz) + merge
#   --tests        Module 08 Godot / Python suites + 08.1 Godot suite on v3, quality gate v3, Golden tests G00-G45
#   --regression   rig integrity + isolated 03.1-06.2 chain with comparison policy v1 (TD-34)
#   --benchmark    benchmark 08.1 (v2) vs 08.2 (v3), sequential, same machine
#   --render       review images, plots, GIFs
#   --package      reports + module08_2_review_light.zip
# Exit: 0 every step passed, 1 a step failed, 2 bad option, 3 Godot 4.7.2 not found. A skipped mandatory step is a failure, never a PASS.
golden() { step specs_v3 "$PY" $AA/football_specs_v3.py; step build_v3 "$PY" $AA/football_library.py build --version 3 --jobs 2
           step godot_import "${G[@]}" --import; step godot_batch_v3 "$PY" $AA/animation_tool.py batch --manifest assets/animations/football_v3/football_batch_v3.json --out tests/animation/results/football_v3/batch_report.json
           step registry_v3 "$PY" $AA/football_library.py registry --version 3; }
analysis() { step golden_analysis "$PY" $AA/golden_082.py all; }
transitions() { step transitions_v2 "${G[@]}" -s res://tests/animation/run_golden_tests_082.gd -- --out=res://tests/animation/results/m082/golden_transitions_v2.json --football-registry=v2
                step transitions_v3 "${G[@]}" -s res://tests/animation/run_golden_tests_082.gd -- --out=res://tests/animation/results/m082/golden_transitions_v3.json --football-registry=v3; }
visual() { step visual_s0 "$PY" $AA/visual_validator_v3.py --shard 0/2 --clips walk,idle,run,sprint,short_pass,normal_shot --out tests/animation/results/visual_v3/s0 &
           step visual_s1 "$PY" $AA/visual_validator_v3.py --shard 1/2 --clips walk,idle,run,sprint,short_pass,normal_shot --out tests/animation/results/visual_v3/s1; wait
           step visual_merge "$PY" $AA/visual_validator_v3.py --merge tests/animation/results/visual_v3/s0/visual_v3.shard0.json tests/animation/results/visual_v3/s1/visual_v3.shard1.json --out tests/animation/results/visual_v3; }
tests() { step godot_m08_v3 "${G[@]}" -s res://tests/animation/run_football_tests.gd -- --out=res://tests/animation/results/m082/football_godot_tests_v3.json
          step godot_m081_v3 "${G[@]}" -s res://tests/animation/run_football_tests_081.gd -- --out=res://tests/animation/results/m082/godot_081_v3.json
          step golden_gate "$PY" $AA/golden_082.py gate
          step gate_v3 env FOOTBALL_LIB_VERSION=3 "$PY" $AA/football_gate.py
          step python_m08_v3 env FOOTBALL_LIB_VERSION=3 "$PY" tests/animation/football_python_tests.py
          step golden_tests "$PY" tests/animation/football_python_tests_082.py; }
regression() { step rig_integrity "$PY" $AA/rig_integrity.py verify; step isolated_chain "$PY" $AA/isolated_regression_082.py; }
benchmark() { step bench_v3 "${GR[@]}" -s res://tests/animation/benchmark_08.gd -- --out=res://tests/animation/results/m082/benchmark_v3_b.json --football-registry=v3
              step bench_v2 "${GR[@]}" -s res://tests/animation/benchmark_08.gd -- --out=res://tests/animation/results/m082/benchmark_v2_b.json --football-registry=v2; }
render() { step review_assets "$PY" $AA/review_082.py; }
package() { step reports "$PY" $AA/build_module08_2_report.py; step golden_tests "$PY" tests/animation/football_python_tests_082.py; step package "$PY" $AA/package_082.py; }
case "$OPT" in
  --all) golden; analysis; transitions; visual; tests; regression; benchmark; render; package;;
  --golden) golden;; --analysis) analysis;; --transitions) transitions;; --visual) visual;; --tests) tests;; --regression) regression;;
  --benchmark) benchmark;; --render) render;; --package) package;;
  *) echo "tuy chon khong hop le: $OPT"; exit 2;;
esac
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module08_2_verification.sh","option":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4]),"failed_steps":int(sys.argv[6]),"windows":"NOT_TESTED (ps1/bat written, never executed on Windows)"},open(sys.argv[5],"w"),indent=2)' \
  "$OPT" "$GODOT" "$GV" "$STEPS" "$R/run_manifest_module08_2.json" "$FAILED"
echo "failed steps: $FAILED (manifest: tests/animation/results/run_manifest_module08_2.json)"
[ $FAILED -eq 0 ] && exit 0 || exit 1
