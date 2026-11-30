#!/usr/bin/env bash
# Module 03.1 - Godot runtime verification (macOS / Linux). Usage: ./run_module03_verification.sh
# Optional: GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot ./run_module03_verification.sh
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
RES="$ROOT/tests/character_assembly/results"; mkdir -p "$RES"
IMPORT_LOG="$RES/godot_import.log"; RUNTIME_LOG="$RES/godot_runtime.log"; PY_LOG="$RES/python_validation.log"
rm -f "$IMPORT_LOG" "$RUNTIME_LOG" "$PY_LOG"
EXPECTED="4.7.2"
CANDS=()
[ -n "${GODOT_PATH:-}" ] && CANDS+=("$GODOT_PATH")
for n in godot godot4 Godot; do command -v "$n" >/dev/null 2>&1 && CANDS+=("$(command -v "$n")"); done
for p in /Applications/Godot.app/Contents/MacOS/Godot /Applications/Godot_v4.7.2*.app/Contents/MacOS/Godot \
         "$HOME/Applications/Godot.app/Contents/MacOS/Godot" "$ROOT"/tools/godot/Godot* /opt/godot/Godot* "$HOME"/Downloads/Godot*; do
  [ -x "$p" ] && [ -f "$p" ] && CANDS+=("$p")
done
GODOT=""; GV=""
for p in "${CANDS[@]}"; do
  v="$("$p" --version 2>/dev/null | head -1)"; echo "Godot candidate: $p -> $v"
  case "$v" in "$EXPECTED"*) GODOT="$p"; GV="$v"; break;; esac
done
if [ -z "$GODOT" ]; then
  echo "KHONG TIM THAY Godot $EXPECTED. Dat GODOT_PATH, vi du:"
  echo "  GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot ./run_module03_verification.sh"; exit 3
fi
PY="$(command -v python3 || command -v python)"
[ -n "$PY" ] && "$PY" -m pip install --quiet numpy pillow scipy >/dev/null 2>&1
STEPS="[]"
step() { # name log cmd...
  local name="$1" log="$2"; shift 2
  echo; echo "== $name"; echo "   $*"
  local t0=$(date +%s.%N 2>/dev/null || date +%s)
  { echo "===== $name | $(date -Iseconds 2>/dev/null || date) "; echo "$*"; } >> "$log"
  local TO=(); command -v timeout >/dev/null 2>&1 && TO=(timeout 600)   # Godot never quits if a test coroutine errors
  "${TO[@]}" "$@" >> "$log" 2>&1; local code=$?
  [ "$code" = "124" ] && echo "   TIMEOUT (Godot did not quit; see $log)"
  echo "exit=$code" >> "$log"
  local errs=$(grep -cE "SCRIPT ERROR|Parse Error|ERROR:|Failed to load" "$log" || true)
  echo "   exit=$code"
  STEPS=$("$PY" -c 'import json,sys;s=json.loads(sys.argv[1]);s.append({"name":sys.argv[2],"command":sys.argv[3],"exit_code":int(sys.argv[4]),"log":sys.argv[5],"error_lines_in_log_so_far":int(sys.argv[6])});print(json.dumps(s))' "$STEPS" "$name" "$*" "$code" "$(basename "$log")" "$errs")
}
STARTED="$(date -Iseconds 2>/dev/null || date +%Y-%m-%dT%H:%M:%S)"
step godot_import "$IMPORT_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" --import
step godot_tests_T00_T11 "$RUNTIME_LOG" "$GODOT" --headless --audio-driver Dummy --path "$ROOT" -s res://tests/character_assembly/run_assembly_tests.gd
RUNWRAP=(); if [ "$(uname)" = "Linux" ] && [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null; then RUNWRAP=(xvfb-run -a -s "-screen 0 1920x1400x24"); fi
step godot_render_T12_gameplay_multi "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/character_assembly/render_validation.gd
step godot_overlap_TD09 "$RUNTIME_LOG" "${RUNWRAP[@]}" "$GODOT" --audio-driver Dummy --path "$ROOT" --rendering-driver opengl3 -s res://tests/character_assembly/overlap_test.gd
CA=tools/character_factory/character_assembly
step python_definition "$PY_LOG" "$PY" $CA/validate_definition.py --definition assets/characters/base/metadata/character_definition.json --out tests/character_assembly/python_definition_report.json
step python_gifs_T13 "$PY_LOG" "$PY" $CA/validate_gifs.py --gifs assets/characters/base/debug/reconstruction_v2/gifs --out assets/characters/base/debug/reconstruction_v2/gifs/gif_validation_report.json
step python_render_compare_T12 "$PY_LOG" "$PY" $CA/validate_render.py --out-dir tests/character_assembly/results
step python_overlap_compare "$PY_LOG" "$PY" $CA/validate_overlap.py
"$PY" -c 'import json,sys,platform;json.dump({"runner":"run_module03_verification.sh","started":sys.argv[1],"finished":__import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),"godot_executable":sys.argv[2],"godot_version":sys.argv[3],"os":platform.platform(),"machine":platform.node(),"python":sys.version.split()[0],"steps":json.loads(sys.argv[4])},open(sys.argv[5],"w"),indent=2)' \
  "$STARTED" "$GODOT" "$GV" "$STEPS" "$RES/run_manifest.json"
"$PY" $CA/build_assembly_report_v2.py
echo; echo "KET QUA: $RES"; echo "Report : $ROOT/assets/characters/base/metadata/assembly_validation_report_v2.json"; ls -la "$RES"
