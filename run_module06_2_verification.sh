#!/usr/bin/env bash
# Module 06.2 - Targeted Texture Repair & Final Rig Validation (macOS / Linux).
# Usage: ./run_module06_2_verification.sh [option]          Optional env: GODOT_PATH=/path/to/Godot_v4.7.2
#   (no option) | --all   rebuild neck_v3 -> mesh v1_3 neck -> local weights -> hybrid assembly (+06.2I hard caps)
#                         -> Godot tests -> renders -> holdout -> motions/GIFs -> benchmark -> regression -> reports
#   --validate            final candidate only (no regeneration): Godot tests, compare, rest, holdout, motions, benchmark, reports
#   --regression          Module 04 / 05 / 05.1 / 06 regression + 06.1 runtime tests + 06.1 outputs unchanged
#   --review              images + GIFs + reports from existing results
# Never overwrites: source image, Module 01/02/02.1 textures, neck_v2, Module 05/05.1 meshes, Module 06 / 06.1 weights, skeleton.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
OPT="${1:---all}"
DR=tools/character_factory/deformation_refine; AW=tools/character_factory/auto_weights
R2="$ROOT/tests/deformation_refine/results_06_2"; mkdir -p "$R2"; touch "$R2/.gdignore"
X=tests/deformation_refine/jobs/extra_06_2.json
LOG="$R2/run_module06_2.log"; : > "$LOG"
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
step() { # name cmd...   (rest_pixel_check returns 1 when the rest pose differs: reported, not a crash)
  local name="$1"; shift
  echo "== $name"; { echo "===== $name | $(date -Iseconds 2>/dev/null || date)"; echo "$*"; } >> "$LOG"
  "$@" >> "$LOG" 2>&1; local code=$?
  echo "exit=$code" >> "$LOG"; echo "   exit=$code"
  [ $code -ne 0 ] && [ "$name" != "rest_pixel_check" ] && FAILED=$((FAILED + 1))
  STEPS=$("$PY" -c 'import json,sys;s=json.loads(sys.argv[1]);s.append({"name":sys.argv[2],"exit_code":int(sys.argv[3])});print(json.dumps(s))' "$STEPS" "$name" "$code")
}
import_godot() { step godot_import "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import; }
G=("$GODOT" --headless --audio-driver Dummy --path "$ROOT")
GR=("${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3)
generate() {
  step input_manifest_verify "$PY" $DR/input_manifest.py verify
  step defect_localization "$PY" $DR/defect_localization.py
  step neck_analyse "$PY" $DR/neck_reconstruction.py analyse --variant v12_w2 --tag iter0
  step neck_build "$PY" $DR/neck_reconstruction.py build --from-analysis iter0 --hide-alpha 252
  step mesh_v1_3_neck "$PY" $DR/mesh_v1_3.py --suffix _v1_3_neck --parts neck
  import_godot
  step weights_v3_neck_b "$PY" $AW/main.py --base assets/characters/base --config $AW/weight_config_v3.json --character-definition character_definition_v4.json \
       --mesh mesh_definition_v1_3_neck.json --mesh-set-id base_body_v2_hybrid_mesh_v1_3_neck --weight-set-id base_body_v2_hybrid_mesh_v1_3_neck_skin_v3_neck_b --optimize-parts neck --freeze-from skin_weights_definition_v2.json \
       --out skin_weights_definition_v3_neck_b.json --initial-out skin_weights_initial_v3_neck_b.json --pyval-out weights_python_validation_v3_neck_b.json \
       --pose-sets-out tests/deformation_refine/results_06_2/pose_sets_v3_neck_b.json
  step hybrid_v13_pre "$PY" $DR/hybrid_rig.py $DR/hybrids/v13_pre.json
  step weights_v3_limbs_d "$PY" $AW/main.py --base assets/characters/base --config $AW/weight_config_v3_limbs.json --character-definition character_definition_v4.json \
       --mesh mesh_definition_v13_pre.json --mesh-set-id base_body_v2_hybrid_mesh_v13_pre --optimize-parts arm_far,leg_far --freeze-from skin_weights_definition_v13_pre.json \
       --out skin_weights_definition_v3_limbs_d.json --initial-out skin_weights_initial_v3_limbs_d.json --pyval-out weights_python_validation_v3_limbs_d.json \
       --pose-sets-out tests/deformation_refine/results_06_2/pose_sets_v3_limbs_d.json
  step hybrid_final "$PY" $DR/hybrid_rig.py $DR/hybrids/final_v1_3.json
}
validate() {
  import_godot
  step godot_mesh_tests_v1_3 "${G[@]}" -s res://tests/auto_mesh/run_mesh_tests.gd -- --mesh-set=v1_3
  step godot_mesh_tests_v1_3_weighted "${G[@]}" -s res://tests/auto_mesh/run_mesh_tests.gd -- --mesh-set=v1_3_weighted
  step godot_overlap_v3 "${GR[@]}" -s res://tests/character_assembly/overlap_test.gd -- --mesh --mesh-set=v1_3_weighted
  step python_overlap_v3 "$PY" tools/character_factory/character_assembly/validate_overlap.py --src "$R2/weighted_v3/overlap_mesh" --out-dir "$R2/weighted_v3"
  step godot_refine_tests_v1_3 "${G[@]}" -s res://tests/deformation_refine/run_refine_tests.gd -- --set=v1_3
  step d11_consistency "$PY" -c "import sys;sys.path.insert(0,'$DR');from pathlib import Path;import post_metrics as pm;R=Path('$R2');o=pm.d11(R/'d11_godot_vertices_v1_3.json','mesh_definition_v1_3.json','skin_weights_definition_v3.json',R/'d11_consistency_v1_3.json');sys.exit(o['status']!='PASS')"
  step weight_validation "$PY" $DR/weight_validation_06_2.py
  step compare_main "$PY" $DR/compare_variants.py --variants m06,v12_w2,v13 --name main_06_2 --extra $X
  step rest_pixel_check "$PY" $DR/rest_check.py --variants m06,v12_w2,v13 --extra $X
  cp tests/deformation_refine/results/rest_check.json "$R2/rest_check.json"
  step stress_analysis "$PY" $DR/stress_analysis.py --variants m06,v12_w2,v13 --extra $X
  step holdout "$PY" $DR/holdout_06_2.py
  step motions48 "$PY" $DR/motions_06_1.py --variants m06,v12_w2,v13 --out-dir "$R2/motions48" --frames 48 --extra $X
  step benchmark "${GR[@]}" -s res://tests/deformation_refine/benchmark_06_1.gd -- --module=06.2 --out=res://tests/deformation_refine/results_06_2/benchmark.json
}
regression() {
  step regression_backup "$PY" $DR/regression_06_1.py backup
  step regression_module06_runner env GODOT_PATH="$GODOT" "$ROOT/run_module06_verification.sh"
  step regression_verify "$PY" $DR/regression_06_1.py verify
  step regression_06_1_runtime "${G[@]}" -s res://tests/deformation_refine/run_refine_tests.gd
  step regression_06_1_outputs "$PY" $DR/regression_06_2.py
  import_godot
}
review() {
  step variant_selection "$PY" $DR/variant_selection_06_2.py
  step images "$PY" $DR/images_06_2.py
  step gifs "$PY" $DR/gifs_06_1.py --variants m06,v12_w2,v13 --labels "Module 06,Module 06.1,Module 06.2" --src "$R2/motions48" --min-frames 48 \
       --out "$ROOT/review/module06_2/gifs" --validation-out "$R2/gif_validation.json"
  step report "$PY" $DR/build_module06_2_report.py
}
case "$OPT" in
  --all) generate; validate; regression; review;;
  --validate) validate; review;;
  --regression) regression;;
  --review) review;;
  *) echo "option khong hop le: $OPT"; exit 2;;
esac
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module06_2_verification.sh","option":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4]),"windows":"NOT_TESTED (ps1/bat written, never executed on Windows)"},open(sys.argv[5],"w"),indent=2)' \
  "$OPT" "$GODOT" "$GV" "$STEPS" "$R2/run_manifest_module06_2.json"
echo; echo "KET QUA: $R2   (log: $LOG)   buoc loi: $FAILED"
exit $([ $FAILED -eq 0 ] && echo 0 || echo 1)
