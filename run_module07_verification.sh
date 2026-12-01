#!/usr/bin/env bash
# Module 07 - Animation Editor & Automated Animation Authoring System (macOS / Linux).
# Usage: ./run_module07_verification.sh [option]          Optional env: GODOT_PATH=/path/to/Godot_v4.7.2
#   (no option) | --all   rig integrity -> probes (batch) -> Godot tests -> editor UI tests -> Python tests -> renders/GIFs
#                         -> benchmark -> regression 03.1-06.2 -> reports
#   --validate            rig integrity + Godot runtime tests + editor UI tests + Python/CLI tests (no renders)
#   --render              render suite + review images + GIFs (+ gif validation, rest pixel regression)
#   --benchmark           Module 07 benchmark + Module 06.2 benchmark re-run (same machine)
#   --regression          rig integrity + Module 06.2 regression runner (03.1 - 06.1) + 06.2 Godot tests
#   --review              reports only, from existing results
# Exit: 0 every step passed, 1 at least one step failed, 2 bad option, 3 Godot 4.7.2 not found.
# Never modifies the accepted rig (skeleton / mesh v1_3 / skin weights v3 / textures) - checked by rig_integrity.py verify.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
OPT="${1:---all}"
AA=tools/animation_authoring
R="$ROOT/tests/animation/results"; mkdir -p "$R"
TMP="${M7_TMP:-$ROOT/tests/animation/results/tmp}"; mkdir -p "$TMP"; touch "$R/.gdignore"
LOG="$R/run_module07.log"; : > "$LOG"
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
  v="$("$p" --version 2>/dev/null | head -1)"
  case "$v" in "$EXPECTED"*) GODOT="$p"; GV="$v"; break;; esac
done
if [ -z "$GODOT" ]; then echo "KHONG TIM THAY Godot $EXPECTED. Dat GODOT_PATH=/duong/dan/Godot"; exit 3; fi
export GODOT_BIN="$GODOT"
PY="$(command -v python3 || command -v python)"
"$PY" -m pip install --quiet numpy pillow scipy >/dev/null 2>&1
RUNWRAP=(); if [ "$(uname)" = "Linux" ] && [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null; then RUNWRAP=(xvfb-run -a -s "-screen 0 1920x1400x24"); fi
STEPS="[]"; FAILED=0
step() {
  local name="$1"; shift
  echo "== $name"; { echo "===== $name | $(date -Iseconds 2>/dev/null || date)"; echo "$*"; } >> "$LOG"
  "$@" >> "$LOG" 2>&1; local code=$?
  echo "exit=$code" >> "$LOG"; echo "   exit=$code"
  [ $code -ne 0 ] && FAILED=$((FAILED + 1))
  STEPS=$("$PY" -c 'import json,sys;s=json.loads(sys.argv[1]);s.append({"name":sys.argv[2],"exit_code":int(sys.argv[3])});print(json.dumps(s))' "$STEPS" "$name" "$code")
}
G=("$GODOT" --headless --audio-driver Dummy --path "$ROOT")
GR=("${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3)
import_godot() { step godot_import "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import; }
validate() {
  step rig_integrity "$PY" $AA/rig_integrity.py verify
  import_godot
  step godot_animation_tests "${G[@]}" -s res://tests/animation/run_animation_tests.gd -- --out=res://tests/animation/results/
  step editor_ui_tests "${GR[@]}" -s res://tests/animation/editor_ui_test.gd -- --out="$TMP/editor"
  step python_cli_tests "$PY" tests/animation/test_anim_core.py
}
render() {
  step render_suite "${GR[@]}" -s res://tests/animation/render_suite.gd -- --out="$TMP/render"
  step review_images "$PY" $AA/review_images.py --render "$TMP/render" --editor "$TMP/editor" --out "$ROOT/review/module07"
}
benchmark() {
  step benchmark_07 "${GR[@]}" -s res://tests/animation/benchmark_07.gd -- --out=res://tests/animation/results/benchmark_07.json
  step benchmark_06_2_rerun "${GR[@]}" -s res://tests/deformation_refine/benchmark_06_1.gd -- --module=06.2 --out=res://tests/animation/results/benchmark_06_2_rerun.json
}
regression() {
  step rig_integrity_pre "$PY" $AA/rig_integrity.py verify
  step regression_06_2_runner env GODOT_PATH="$GODOT" "$ROOT/run_module06_2_verification.sh" --regression
  step godot_mesh_tests_v1_3 "${G[@]}" -s res://tests/auto_mesh/run_mesh_tests.gd -- --mesh-set=v1_3
  step godot_refine_tests_v1_3 "${G[@]}" -s res://tests/deformation_refine/run_refine_tests.gd -- --set=v1_3
  step rig_integrity_post "$PY" $AA/rig_integrity.py verify
}
review() {
  step reports "$PY" $AA/build_module07_report.py
}
case "$OPT" in
  --all) validate; render; benchmark; regression; review;;
  --validate) validate;;
  --render) render;;
  --benchmark) benchmark;;
  --regression) regression;;
  --review) review;;
  *) echo "option khong hop le: $OPT"; exit 2;;
esac
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module07_verification.sh","option":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4]),"failed_steps":int(sys.argv[6]),"windows":"NOT_TESTED (ps1/bat written, never executed on Windows)"},open(sys.argv[5],"w"),indent=2)' \
  "$OPT" "$GODOT" "$GV" "$STEPS" "$R/run_manifest_module07.json" "$FAILED"
echo; echo "KET QUA: $R   (log: $LOG)   buoc loi: $FAILED"
exit $([ $FAILED -eq 0 ] && echo 0 || echo 1)
