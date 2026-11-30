#!/usr/bin/env bash
# Module 06.1 - Deformation Refinement, Corrective Skinning & Optimization verification (macOS / Linux).
# Usage: ./run_module06_1_verification.sh [option]          Optional env: GODOT_PATH=/path/to/Godot_v4.7.2
#   (no option) | --all      full pipeline (audit -> mesh -> weights -> Godot tests -> renders -> holdout -> motions -> benchmark
#                            -> images/GIFs -> regression -> reports)
#   --joint=NAME             one joint only (elbow_near, elbow_far, knee_near, knee_far, neck, head, shoulder_near, shoulder_far,
#                            hip_near, hip_far, waist, spine, chest, wrist_*, ankle_*): Godot sweep renders + audit for that joint
#   --regression             Module 04 / 05 / 05.1 / 06 regression (accepted data restored byte-exact afterwards)
#   --production             production poses + sweeps/combos (Godot) + rest pixel check (A02)
#   --holdout                holdout validation (old Module 06 holdout + new holdout_v2 + near-limit + stress group)
#   --benchmark              Godot benchmark 1/11/22 characters x rest/animated/combined, cold/warm build
#   --review                 images + GIFs + reports from existing results
#   --rebuild-cache          delete offline caches (weight optimisation + render keys) then run --all
#   --no-cache               --all ignoring every offline cache (independent verification; caches are not deleted)
# Never overwrites: source image, Module 01/02/02.1 textures, Module 05/05.1 meshes, Module 06 weights, skeleton, landmarks.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
OPT="${1:---all}"
DR=tools/character_factory/deformation_refine; AW=tools/character_factory/auto_weights
RES="$ROOT/tests/deformation_refine/results"; mkdir -p "$RES"
LOG="$RES/run_module06_1.log"; : > "$LOG"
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
step() { # name cmd...
  local name="$1"; shift
  echo "== $name"; { echo "===== $name | $(date -Iseconds 2>/dev/null || date)"; echo "$*"; } >> "$LOG"
  "$@" >> "$LOG" 2>&1; local code=$?
  echo "exit=$code" >> "$LOG"; echo "   exit=$code"
  [ $code -ne 0 ] && FAILED=$((FAILED + 1))
  STEPS=$("$PY" -c 'import json,sys;s=json.loads(sys.argv[1]);s.append({"name":sys.argv[2],"exit_code":int(sys.argv[3])});print(json.dumps(s))' "$STEPS" "$name" "$code")
}
NOCACHE=""
case "$OPT" in
  --rebuild-cache) rm -rf tests/deformation_refine/cache/weight_opt; find "$RES" -name "_render_cache_keys.json" -delete; OPT=--all;;
  --no-cache) NOCACHE="--no-cache"; OPT=--all;;
esac
import_godot() { step godot_import "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import; }
production() {
  step compare_variants_main "$PY" $DR/compare_variants.py --variants m06,v12_w1,v12_w2 --name main $NOCACHE
  step rest_pixel_check "$PY" $DR/rest_check.py --variants m06,v12_w1,v12_w2
}
godot_tests() {
  step godot_mesh_tests_v1_2 "$GODOT" --headless --audio-driver Dummy --path "$ROOT" -s res://tests/auto_mesh/run_mesh_tests.gd -- --mesh-set=v1_2
  step godot_mesh_tests_v1_2_weighted "$GODOT" --headless --audio-driver Dummy --path "$ROOT" -s res://tests/auto_mesh/run_mesh_tests.gd -- --mesh-set=v1_2_weighted
  step godot_refine_tests "$GODOT" --headless --audio-driver Dummy --path "$ROOT" -s res://tests/deformation_refine/run_refine_tests.gd
  step godot_overlap_v2 "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/character_assembly/overlap_test.gd -- --mesh --mesh-set=v1_2_weighted
  step python_overlap_v2 "$PY" tools/character_factory/character_assembly/validate_overlap.py --src "$RES/weighted_v2/overlap_mesh" --out-dir "$RES/weighted_v2"
}
holdout() { step holdout_validation "$PY" $DR/holdout_eval.py --final v12_w2 $NOCACHE; }
bench() { step godot_benchmark "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/deformation_refine/benchmark_06_1.gd; }
review() {
  step motions "$PY" $DR/motions_06_1.py --final v12_w2 $NOCACHE
  step post_metrics "$PY" $DR/post_metrics.py
  step images "$PY" $DR/images_06_1.py --final v12_w2
  step gifs "$PY" $DR/gifs_06_1.py --final v12_w2
  step td_update "$PY" $DR/td_update.py
  step report "$PY" $DR/build_module06_1_report.py
}
regression() {
  step regression_backup "$PY" $DR/regression_06_1.py backup
  step regression_module06_runner env GODOT_PATH="$GODOT" "$ROOT/run_module06_verification.sh"
  step regression_verify "$PY" $DR/regression_06_1.py verify
  import_godot
}
case "$OPT" in
  --all)
    step input_manifest_verify "$PY" $DR/input_manifest.py verify
    step baseline_audit_jobs "$PY" $DR/jobs_06_1.py
    STEP_T=1 step baseline_audit_render "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/deformation_refine/refine_render.gd -- --jobs=res://tests/deformation_refine/jobs/audit_jobs.json --out=res://tests/deformation_refine/results/audit_render/
    step baseline_audit "$PY" $DR/deformation_audit.py --jobs tests/deformation_refine/jobs/audit_jobs.json --render "$RES/audit_render" --out "$RES/audit"
    step baseline_outputs "$PY" $DR/audit_outputs.py
    for p in 1 2 3; do step mesh_v1_2_candidate_p$p "$PY" $DR/mesh_v1_2.py --pad $p --suffix _v1_2_p$p; done
    for p in 2 3; do step weights_method_v1_p$p "$PY" $AW/main.py --base assets/characters/base --mesh mesh_definition_v1_2_p$p.json --mesh-set-id base_body_v2_hybrid_mesh_v1_2 \
         --out skin_weights_definition_v1_2_p${p}_method_v1.json --initial-out skin_weights_initial_v1_2_p$p.json --pyval-out weights_python_validation_v1_2_p${p}_method_v1.json \
         --pose-sets-out tests/deformation_refine/results/pose_sets_p$p.json $NOCACHE; done
    import_godot
    step padding_selection "$PY" $DR/select_padding.py "$GODOT"
    step weights_method_v1_v1_2 "$PY" $AW/main.py --base assets/characters/base --mesh mesh_definition_v1_2.json --mesh-set-id base_body_v2_hybrid_mesh_v1_2 \
         --weight-set-id base_body_v2_hybrid_mesh_v1_2_skin_v1_method --out skin_weights_definition_v1_2_method_v1.json --initial-out skin_weights_initial_v1_2_method_v1.json \
         --pyval-out weights_python_validation_v1_2_method_v1.json --pose-sets-out tests/deformation_refine/results/pose_sets_v1_2_method_v1.json $NOCACHE
    step weights_v2 "$PY" $AW/main.py --base assets/characters/base --config $AW/weight_config_v2.json --mesh mesh_definition_v1_2.json --mesh-set-id base_body_v2_hybrid_mesh_v1_2 \
         --out skin_weights_definition_v2.json --initial-out skin_weights_initial_v2.json --pyval-out weights_python_validation_v2.json --pose-sets-out tests/deformation_refine/results/pose_sets_v2.json $NOCACHE
    step corrective_experimental "$PY" $DR/corrective.py
    import_godot
    godot_tests; production; holdout; bench; regression; review;;
  --joint=*)
    J="${OPT#--joint=}"; import_godot
    step joint_$J "$PY" $DR/compare_variants.py --variants m06,v12_w1,v12_w2 --name joint_$J --joints "$J" --no-tint;;
  --regression) regression;;
  --production) import_godot; production;;
  --holdout) import_godot; holdout;;
  --benchmark) import_godot; bench;;
  --review) review;;
  *) echo "option khong hop le: $OPT"; exit 2;;
esac
"$PY" -c 'import json,sys,platform,datetime;json.dump({"runner":"run_module06_1_verification.sh","option":sys.argv[1],"finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4]),"windows":"NOT_TESTED (ps1/bat written, never executed on Windows)"},open(sys.argv[5],"w"),indent=2)' \
  "$OPT" "$GODOT" "$GV" "$STEPS" "$RES/run_manifest_module06_1.json"
echo; echo "KET QUA: $RES   (log: $LOG)   buoc loi: $FAILED"
exit $([ $FAILED -eq 0 ] && echo 0 || echo 1)
