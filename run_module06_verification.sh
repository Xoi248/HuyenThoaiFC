#!/usr/bin/env bash
# Module 06 - Auto Weight Painting & Deformation Optimization verification (macOS / Linux).
# Usage: ./run_module06_verification.sh        Optional: GODOT_PATH=/path/to/Godot_v4.7.2   SKIP_REGRESSION=1 (skips W29)
# Runs: baseline check -> weights (Python, ~10 min) -> render jobs -> Godot import -> W runtime tests -> Godot renders
#       -> overlap W27 -> benchmark -> render metrics -> images + GIFs -> Module 04/05/05.1 regression (W29)
#       -> report metadata/module06_validation_report.json
# Never overwrites the accepted baseline (skeleton, character_definition_v3, mesh_definition_v1_1, textures).
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
RES="$ROOT/tests/auto_weights/results"; rm -rf "$RES"; mkdir -p "$RES"
BASE051="$ROOT/tests/auto_weights/baseline_module05_1"
IMPORT_LOG="$RES/godot_import.log"; RUNTIME_LOG="$RES/godot_mesh_runtime.log"
PY_LOG="$RES/python_weights.log"; REG_LOG="$RES/regression.log"; RUNTIME_LOG="$RES/godot_runtime.log"
EXPECTED="4.7.2"
CANDS=()
[ -n "${GODOT_PATH:-}" ] && CANDS+=("$GODOT_PATH")
for n in godot godot4 Godot; do command -v "$n" >/dev/null 2>&1 && CANDS+=("$(command -v "$n")"); done
for p in /Applications/Godot.app/Contents/MacOS/Godot "$HOME/Applications/Godot.app/Contents/MacOS/Godot" \
         "$ROOT"/tools/godot/Godot* /opt/godot/Godot* "$HOME"/Downloads/Godot*; do
  [ -x "$p" ] && [ -f "$p" ] && CANDS+=("$p")
done
GODOT=""; GV=""
for p in "${CANDS[@]}"; do
  v="$("$p" --version 2>/dev/null | head -1)"; echo "Godot candidate: $p -> $v"
  case "$v" in "$EXPECTED"*) GODOT="$p"; GV="$v"; break;; esac
done
if [ -z "$GODOT" ]; then
  echo "KHONG TIM THAY Godot $EXPECTED. Dat GODOT_PATH, vi du:"
  echo "  GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot ./run_module04_verification.sh"; exit 3
fi
PY="$(command -v python3 || command -v python)"
"$PY" -m pip install --quiet numpy pillow scipy >/dev/null 2>&1
STEPS="[]"
step() { # name log cmd...
  local name="$1" log="$2"; shift 2
  echo; echo "== $name"; echo "   $*"
  touch "$log"; local before; before=$(wc -l < "$log")
  { echo "===== $name | $(date -Iseconds 2>/dev/null || date)"; echo "$*"; } >> "$log"
  local TO=(); command -v timeout >/dev/null 2>&1 && TO=(timeout "${STEP_TIMEOUT:-1800}")
  "${TO[@]}" "$@" >> "$log" 2>&1; local code=$?
  echo "exit=$code" >> "$log"
  local errs; errs=$(tail -n +$((before + 1)) "$log" | grep -cE "SCRIPT ERROR|Parse Error|^ERROR:|Failed to load" || true)
  echo "   exit=$code  error-lines=$errs"
  STEPS=$("$PY" -c 'import json,sys;s=json.loads(sys.argv[1]);s.append({"name":sys.argv[2],"command":sys.argv[3],"exit_code":int(sys.argv[4]),"log":sys.argv[5],"error_lines_in_log_so_far":int(sys.argv[6])});print(json.dumps(s))' "$STEPS" "$name" "$*" "$code" "$(basename "$log")" "$errs")
}
RUNWRAP=(); if [ "$(uname)" = "Linux" ] && [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null; then RUNWRAP=(xvfb-run -a -s "-screen 0 1920x1400x24"); fi
STARTED="$(date -Iseconds 2>/dev/null || date +%Y-%m-%dT%H:%M:%S)"
AW=tools/character_factory/auto_weights
if [ ! -f "$BASE051/mesh_rest_render.png" ]; then echo "THIEU baseline Module 05.1: $BASE051/mesh_rest_render.png"; exit 4; fi
manifest() { "$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module06_verification.sh","started":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"machine":platform.node(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4])},open(sys.argv[5],"w"),indent=2)' "$STARTED" "$GODOT" "$GV" "$STEPS" "$RES/run_manifest_module06.json"; }
step baseline_integrity "$PY_LOG" sha256sum -c "$BASE051/SHA256SUMS"
STEP_TIMEOUT=3000 step python_weights "$PY_LOG" "$PY" $AW/main.py --base assets/characters/base
step python_render_jobs "$PY_LOG" "$PY" $AW/render_jobs.py
step godot_import "$IMPORT_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import
step godot_weight_tests "$RUNTIME_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" -s res://tests/auto_weights/run_weight_tests.gd
STEP_TIMEOUT=3000 step godot_render "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_weights/weighted_render.gd
step godot_overlap "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/character_assembly/overlap_test.gd -- --mesh --mesh-set=v1_1_weighted
step python_overlap "$PY_LOG" "$PY" tools/character_factory/character_assembly/validate_overlap.py --src "$RES/overlap_mesh" --out-dir "$RES"
step godot_benchmark "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_weights/benchmark.gd
step python_render_metrics "$PY_LOG" "$PY" $AW/analyze_weighted_renders.py
step python_previews "$PY_LOG" "$PY" $AW/module06_previews.py
if [ -z "${SKIP_REGRESSION:-}" ]; then
  step regression_snapshot "$REG_LOG" "$PY" $AW/regression_check.py snapshot
  step regression_pin_td_04 "$REG_LOG" "$PY" $AW/regression_check.py pin-td
  STEP_TIMEOUT=3600 step regression_module04 "$REG_LOG" env GODOT_PATH="$GODOT" "$ROOT/run_module04_verification.sh"
  step regression_pin_td_05 "$REG_LOG" "$PY" $AW/regression_check.py pin-td
  STEP_TIMEOUT=3600 step regression_module05 "$REG_LOG" env GODOT_PATH="$GODOT" "$ROOT/run_module05_verification.sh"
  step regression_pin_td_051 "$REG_LOG" "$PY" $AW/regression_check.py pin-td
  STEP_TIMEOUT=3600 step regression_module05_1 "$REG_LOG" env GODOT_PATH="$GODOT" "$ROOT/run_module05_1_verification.sh"
  step regression_restore_td "$REG_LOG" "$PY" $AW/regression_check.py restore-td
  manifest
  step regression_verify "$REG_LOG" "$PY" $AW/regression_check.py verify
  step godot_reimport_after_regression "$IMPORT_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import
fi
manifest
"$PY" $AW/build_module06_report.py
echo; echo "KET QUA: $RES"; echo "Report : $ROOT/assets/characters/base/metadata/module06_validation_report.json"
