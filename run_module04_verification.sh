#!/usr/bin/env bash
# Module 04 - Auto Skeleton verification (macOS / Linux). Usage: ./run_module04_verification.sh
# Optional: GODOT_PATH=/path/to/Godot_v4.7.2 ./run_module04_verification.sh
# Runs: Module 03.1 regression (S28) -> skeleton data generation -> Godot import -> S00-S25 -> S23 render
#       -> pose probes (S27) -> rigged overlap regression (S26) -> Python comparisons -> skeleton_validation_report.json
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
RES="$ROOT/tests/auto_skeleton/results"; mkdir -p "$RES"
IMPORT_LOG="$RES/godot_skeleton_import.log"; RUNTIME_LOG="$RES/godot_skeleton_runtime.log"
PY_LOG="$RES/python_skeleton.log"; REG_LOG="$RES/skeleton_regression.log"
rm -f "$IMPORT_LOG" "$RUNTIME_LOG" "$PY_LOG" "$REG_LOG"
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
  local TO=(); command -v timeout >/dev/null 2>&1 && TO=(timeout 900)
  "${TO[@]}" "$@" >> "$log" 2>&1; local code=$?
  echo "exit=$code" >> "$log"
  local errs; errs=$(tail -n +$((before + 1)) "$log" | grep -cE "SCRIPT ERROR|Parse Error|^ERROR:|Failed to load" || true)
  echo "   exit=$code  error-lines=$errs"
  STEPS=$("$PY" -c 'import json,sys;s=json.loads(sys.argv[1]);s.append({"name":sys.argv[2],"command":sys.argv[3],"exit_code":int(sys.argv[4]),"log":sys.argv[5],"error_lines_in_log_so_far":int(sys.argv[6])});print(json.dumps(s))' "$STEPS" "$name" "$*" "$code" "$(basename "$log")" "$errs")
}
RUNWRAP=(); if [ "$(uname)" = "Linux" ] && [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null; then RUNWRAP=(xvfb-run -a -s "-screen 0 1920x1400x24"); fi
STARTED="$(date -Iseconds 2>/dev/null || date +%Y-%m-%dT%H:%M:%S)"
AS=tools/character_factory/auto_skeleton
step module03_regression "$REG_LOG" env GODOT_PATH="$GODOT" "$ROOT/run_module03_verification.sh"
step python_skeleton_data "$PY_LOG" "$PY" $AS/main.py --base assets/characters/base
step python_joint_coverage "$PY_LOG" "$PY" $AS/coverage_analysis.py --base assets/characters/base
step godot_import "$IMPORT_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import
step godot_skeleton_tests "$RUNTIME_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" -s res://tests/auto_skeleton/run_skeleton_tests.gd
step godot_render "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_skeleton/render_validation.gd
step godot_pose_probe "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_skeleton/pose_probe.gd
step godot_overlap_rigged "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/character_assembly/overlap_test.gd -- --rigged
step python_render_compare "$PY_LOG" "$PY" $AS/validate_skeleton_render.py
step python_pose_sheets_gifs "$PY_LOG" "$PY" $AS/pack_pose_probes.py
step python_overlap_compare "$PY_LOG" "$PY" tools/character_factory/character_assembly/validate_overlap.py --src tests/auto_skeleton/results/overlap_rigged --out-dir tests/auto_skeleton/results
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module04_verification.sh","started":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"machine":platform.node(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4])},open(sys.argv[5],"w"),indent=2)' \
  "$STARTED" "$GODOT" "$GV" "$STEPS" "$RES/run_manifest_module04.json"
"$PY" $AS/build_skeleton_report.py
echo; echo "KET QUA: $RES"; echo "Report : $ROOT/assets/characters/base/metadata/skeleton_validation_report.json"
