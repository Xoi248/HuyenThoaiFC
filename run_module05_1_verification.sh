#!/usr/bin/env bash
# Module 05.1 - Targeted Joint Coverage Repair (hip_near) verification (macOS / Linux). Usage: ./run_module05_1_verification.sh
# Optional: GODOT_PATH=/path/to/Godot_v4.7.2 ./run_module05_verification.sh
# Runs: Module 04 regression (M30) -> leg_near_v3 reconstruction -> mesh v1.1 (leg_near only) -> temporary hip weights
#       -> texture checks (C01-C06, C10) -> Godot import -> M00-M27 on v1.1 -> renders M20-M24 -> deformation/GIF M29
#       -> overlap M28/C12 -> hip probes C08/C09 + GIFs -> report metadata/module05_1_validation_report.json
# NEVER overwrites the accepted Module 05 files (mesh_definition.json, character_definition.json, V2 textures, results/).
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
RES="$ROOT/tests/auto_mesh/results_v1_1"; rm -rf "$RES"; mkdir -p "$RES"
BASE05="$ROOT/tests/auto_mesh/baseline_module05"
IMPORT_LOG="$RES/godot_import.log"; RUNTIME_LOG="$RES/godot_mesh_runtime.log"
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
MS="-- --mesh-set=v1_1"
if [ ! -f "$BASE05/mesh_rest_render.png" ]; then echo "THIEU baseline Module 05: $BASE05/mesh_rest_render.png"; exit 4; fi
step baseline_integrity "$PY_LOG" sha256sum -c "$BASE05/SHA256SUMS"
step module04_regression "$REG_LOG" env GODOT_PATH="$GODOT" "$ROOT/run_module04_verification.sh"
step hip_reconstruction "$PY_LOG" "$PY" $AM/hip_reconstruction.py
step python_mesh_v1_1 "$PY_LOG" "$PY" $AM/main.py --base assets/characters/base --character-definition character_definition_v3.json --only leg_near --parent-mesh mesh_definition.json --config-override $AM/mesh_config_v1_1.json --suffix _v1_1 --mesh-set-id base_body_v2_hybrid_mesh_v1_1
step hip_weights_v1_1 "$PY_LOG" sh -c "cd $AM && '$PY' hip_coordinated_weights.py --base ../../../assets/characters/base"
step hip_weights_v1_compare "$PY_LOG" sh -c "cd $AM && '$PY' hip_coordinated_weights.py --base ../../../assets/characters/base --mesh mesh_definition.json --smoke-in mesh_smoke_test_weights.json --smoke-out mesh_smoke_test_weights_v1_hip_compare.json"
step python_coverage_indicator "$PY_LOG" "$PY" tools/character_factory/auto_skeleton/coverage_analysis.py --character-definition character_definition_v3.json --only hip_near --out debug/auto_mesh_v1_1/joint_coverage_analysis_hip_near_v3.json
step python_texture_checks "$PY_LOG" "$PY" $AM/module05_1_texture_checks.py
step godot_import "$IMPORT_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import
step godot_mesh_tests_v1_1 "$RUNTIME_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" -s res://tests/auto_mesh/run_mesh_tests.gd $MS
step godot_render_v1_1 "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_mesh/render_validation.gd $MS
step godot_deformation_v1_1 "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_mesh/deformation_smoke_test.gd $MS
step godot_overlap_v1_1 "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/character_assembly/overlap_test.gd -- --mesh --mesh-set=v1_1
step godot_hip_probe "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/auto_mesh/hip_deformation_probe.gd
step python_render_compare_v1_1 "$PY_LOG" "$PY" $AM/validate_mesh_render.py --render "$RES/render" --baseline "$ROOT/tests/auto_mesh/results/baseline_module04/skeleton_idle_render.png" --out "$RES"
step python_pack_mesh_motion_v1_1 "$PY_LOG" "$PY" $AM/pack_mesh_motion.py --src "$RES/deform" --out "$RES"
step python_overlap_compare_v1_1 "$PY_LOG" "$PY" tools/character_factory/character_assembly/validate_overlap.py --src "$RES/overlap_mesh" --out-dir "$RES"
step python_hip_analysis "$PY_LOG" "$PY" $AM/analyze_hip_probes.py
step python_previews "$PY_LOG" "$PY" $AM/module05_1_previews.py
step python_pack_hip_motion "$PY_LOG" "$PY" $AM/pack_hip_motion.py
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module05_1_verification.sh","started":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"machine":platform.node(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4])},open(sys.argv[5],"w"),indent=2)' \
  "$STARTED" "$GODOT" "$GV" "$STEPS" "$RES/run_manifest_module05_1.json"
"$PY" $AM/build_module05_1_report.py
echo; echo "KET QUA: $RES"; echo "Report : $ROOT/assets/characters/base/metadata/module05_1_validation_report.json"
