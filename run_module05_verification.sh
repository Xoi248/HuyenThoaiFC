#!/usr/bin/env bash
# Module 05 - Auto Mesh verification (macOS / Linux). Usage: ./run_module05_verification.sh
# Optional: GODOT_PATH=/path/to/Godot_v4.7.2 ./run_module05_verification.sh
# Runs: Module 04 regression (M30, includes Module 03.1) -> baseline copy -> mesh generation -> Godot import -> M00-M27
#       -> renders (M20-M24) -> deformation smoke + GIFs (M29) -> mesh overlap regression (M28) -> comparisons -> mesh_validation_report.json
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
RES="$ROOT/tests/auto_mesh/results"; rm -rf "$RES"; mkdir -p "$RES/baseline_module04"
IMPORT_LOG="$RES/godot_mesh_import.log"; RUNTIME_LOG="$RES/godot_mesh_runtime.log"
PY_LOG="$RES/python_mesh.log"; REG_LOG="$RES/mesh_regression.log"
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
AM=tools/character_factory/auto_mesh
step module04_regression "$REG_LOG" env GODOT_PATH="$GODOT" "$ROOT/run_module04_verification.sh"
step baseline_copy "$PY_LOG" cp "$ROOT/tests/auto_skeleton/results/skeleton_idle_render.png" "$RES/baseline_module04/skeleton_idle_render.png"
step python_mesh_data "$PY_LOG" "$PY" $AM/main.py --base assets/characters/base
step godot_import "$IMPORT_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import
step godot_mesh_tests "$RUNTIME_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" -s res://tests/auto_mesh/run_mesh_tests.gd
step godot_render "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_mesh/render_validation.gd
step godot_deformation_smoke "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_mesh/deformation_smoke_test.gd
step godot_overlap_mesh "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/character_assembly/overlap_test.gd -- --mesh
step python_render_compare "$PY_LOG" "$PY" $AM/validate_mesh_render.py
step python_pack_motion "$PY_LOG" "$PY" $AM/pack_mesh_motion.py
step python_overlap_compare "$PY_LOG" "$PY" tools/character_factory/character_assembly/validate_overlap.py --src tests/auto_mesh/results/overlap_mesh --out-dir tests/auto_mesh/results
step collect_renders "$PY_LOG" "$PY" -c 'import shutil,sys;r=sys.argv[1];[shutil.copy(f"{r}/render/{n}",f"{r}/{n}") for n in ("mesh_rest_render.png","full_character_mesh_overlay.png","mesh_gameplay_scale_preview.png","mesh_multi_instance_preview.png","full_character_mesh_overlay_P14_two_bone.png")]' "$RES"
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module05_verification.sh","started":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"machine":platform.node(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4])},open(sys.argv[5],"w"),indent=2)' \
  "$STARTED" "$GODOT" "$GV" "$STEPS" "$RES/run_manifest_module05.json"
"$PY" $AM/build_mesh_report.py
echo; echo "KET QUA: $RES"; echo "Report : $ROOT/assets/characters/base/metadata/mesh_validation_report.json"
