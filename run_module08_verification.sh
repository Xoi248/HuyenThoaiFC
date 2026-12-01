#!/usr/bin/env bash
# Module 08 - Football Animation Library & Motion Quality System (macOS / Linux).
# Usage: ./run_module08_verification.sh [option] [animation_id]        Optional env: GODOT_PATH=/path/to/Godot_v4.7.2
#   --all                 full verification: generate library -> batch export/validate -> visual -> tests -> regression -> benchmark -> renders -> reports
#   --core | --extended   generate the P0 core / P1 extended clips (specs -> canonical clips -> Godot batch -> registry)
#   --generate-one ID     generate one animation (spec -> clip -> Godot validate/evaluate/export -> registry)
#   --validate-one ID     FULL validation of one clip (Godot batch + visual validator + gate)
#   --validate-all        BATCH validation of all 30 clips (Godot batch + visual + gate + registry)
#   --ground | --ik | --transitions | --events    Godot runtime suite (F03-F53) / kick foot-lock regression + Python suite
#   --visual              visual deformation validator (30 clips + negative fixtures)
#   --regression          rig integrity + Module 07 suites + isolated Module 03.1-06.2 regression (temporary git worktree)
#   --benchmark           Module 08 benchmark + Module 07 benchmark re-run (same machine)
#   --render              review images + GIFs (Godot renders + UI captures)
#   --package             reports + review manifest + module08_review_light.zip
# Exit: 0 every step passed, 1 a step failed, 2 bad option, 3 Godot 4.7.2 not found. A skipped mandatory step is a failure, never a PASS.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
OPT="${1:---all}"; ARG="${2:-}"
AA=tools/animation_authoring
R="$ROOT/tests/animation/results"; mkdir -p "$R/football"; touch "$R/.gdignore"
TMP="${M8_TMP:-/tmp/m8}"; mkdir -p "$TMP"
LOG="$R/run_module08.log"; : > "$LOG"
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
P0="idle,walk,run,sprint,run_start,run_stop,dribble_run,receive_ball,short_pass,long_pass,normal_shot,power_shot,standing_tackle,jump,landing,celebration,gk_ready,gk_catch"
P1="dribble_walk,trap_ball,turn_with_ball,through_pass,volley,sliding_tackle,block,interception,header,disappointed,hit_reaction,gk_dive"
one_manifest() { "$PY" -c 'import json,sys;r=json.load(open("assets/animations/registry/football_animation_registry.json"));e=[a for a in r["animations"] if a["animation_id"]==sys.argv[1]];assert e,"unknown id";json.dump({"clips":[e[0]["source_clip"]],"steps":["validate","evaluate","export"],"out_dir":"tests/animation/results/football","resource_dir":"assets/animations/runtime/football"},open(sys.argv[2],"w"))' "$1" "$TMP/one_$1.json"; }
import_godot() { step godot_import "${G[@]}" --import; }
batch_all() { step godot_batch "$PY" $AA/animation_tool.py batch --manifest assets/animations/football/football_batch.json --out tests/animation/results/football/batch_report.json; }
gate() { step quality_gate "$PY" $AA/football_gate.py; step registry "$PY" $AA/football_library.py registry; }
generate() { step specs "$PY" $AA/football_specs.py; step build_clips "$PY" $AA/football_library.py build --only "$1" --jobs 2; import_godot; batch_all; gate; }
runtime_tests() { import_godot; step godot_football_tests "${G[@]}" -s res://tests/animation/run_football_tests.gd -- --out=res://tests/animation/results/football_godot_tests.json; }
ui_tests() { step football_ui_capture "${GR[@]}" -s res://tests/animation/football_ui_capture.gd -- --out="$TMP/ui"; }
py_tests() { step kick_regression "$PY" $AA/kick_regression_08.py; step football_python_tests "$PY" tests/animation/football_python_tests.py; }
visual() { step visual_validator "$PY" $AA/visual_validator.py --clips all --out tests/animation/results/visual; step visual_fixtures "$PY" $AA/visual_validator.py --fixtures --out tests/animation/results/visual; }
regression() {
  step rig_integrity "$PY" $AA/rig_integrity.py verify
  import_godot
  step module07_godot_suite "${G[@]}" -s res://tests/animation/run_animation_tests.gd -- --out=res://tests/animation/results/
  step module07_python_suite "$PY" tests/animation/test_anim_core.py
  step isolated_regression_03_1_to_06_2 "$PY" $AA/isolated_regression_08.py
  step rig_integrity_post "$PY" $AA/rig_integrity.py verify
}
benchmark() {
  step benchmark_08 "${GR[@]}" -s res://tests/animation/benchmark_08.gd -- --out=res://tests/animation/results/benchmark_08.json
  step benchmark_07_rerun "${GR[@]}" -s res://tests/animation/benchmark_07.gd -- --out=res://tests/animation/results/benchmark_07_rerun.json
}
render() { ui_tests; step baseline_audit "$PY" $AA/baseline_audit_08.py; step review_images_gifs "$PY" $AA/review_08.py --ui "$TMP/ui"; }
package() { step reports "$PY" $AA/build_module08_report.py; step package "$PY" $AA/package_08.py; }
case "$OPT" in
  --all) generate "$P0,$P1"; visual; gate; runtime_tests; py_tests; regression; benchmark; render; gate; py_tests; package;;
  --core) generate "$P0";;
  --extended) generate "$P1";;
  --generate-one) [ -z "$ARG" ] && { echo "thieu animation_id"; exit 2; }; step specs "$PY" $AA/football_specs.py; step build_clip "$PY" $AA/football_library.py build --only "$ARG" --jobs 1
                  import_godot; one_manifest "$ARG"; step godot_batch_one "$PY" $AA/animation_tool.py batch --manifest "$TMP/one_$ARG.json" --out "$TMP/one_$ARG.report.json"; gate;;
  --validate-one) [ -z "$ARG" ] && { echo "thieu animation_id"; exit 2; }; import_godot; one_manifest "$ARG"
                  step godot_batch_one "$PY" $AA/animation_tool.py batch --manifest "$TMP/one_$ARG.json" --out "$TMP/one_$ARG.report.json"
                  step visual_one "$PY" $AA/visual_validator.py --clips "$ARG" --out "$TMP/visual_$ARG"; gate;;
  --validate-all) import_godot; batch_all; visual; gate;;
  --ground|--transitions|--events) runtime_tests;;
  --ik) py_tests;;
  --visual) visual;;
  --regression) regression;;
  --benchmark) benchmark;;
  --render) render;;
  --package) package;;
  *) echo "option khong hop le: $OPT"; exit 2;;
esac
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module08_verification.sh","option":sys.argv[1],"arg":sys.argv[7],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4]),"failed_steps":int(sys.argv[6]),"windows":"NOT_TESTED (ps1/bat written, never executed on Windows)"},open(sys.argv[5],"w"),indent=2)' \
  "$OPT" "$GODOT" "$GV" "$STEPS" "$R/run_manifest_module08.json" "$FAILED" "$ARG"
echo; echo "KET QUA: $R   (log: $LOG)   buoc loi: $FAILED"
exit $([ $FAILED -eq 0 ] && echo 0 || echo 1)
