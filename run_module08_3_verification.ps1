# Module 08.3 - Transition Finalization & Visual Acceptance (Windows PowerShell). NOT_TESTED on Windows (written, never executed there).
# Usage: .\run_module08_3_verification.ps1 [-Option --audit|--bridge|--transitions|--sprint|--acceptance|--ball|--runtime|--holdout|--regression|--package]
# --visual / --render / --benchmark need Godot rendering (xvfb on Linux): run the .sh runner. The isolated chain needs a Linux mount
# namespace: on Windows --regression is reported BLOCKED, never PASS.
param([string]$Option = "--transitions")
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path; Set-Location $Root
$Godot = $env:GODOT_PATH; if (-not $Godot) { $Godot = (Get-Command godot -ErrorAction SilentlyContinue).Source }
if (-not $Godot -or -not ((& $Godot --version) -match "^4\.7\.2")) { Write-Host "KHONG TIM THAY Godot 4.7.2 (dat GODOT_PATH)"; exit 3 }
$Py = (Get-Command python -ErrorAction SilentlyContinue).Source; if (-not $Py) { $Py = (Get-Command py).Source }
$AA = "tools/animation_authoring"; $Failed = 0
function Step($Name, [scriptblock]$Cmd) { Write-Host "== $Name"; & $Cmd; $c = $LASTEXITCODE; Write-Host "   exit=$c"; if ($c -ne 0) { $script:Failed++ } }
$G = @("--headless", "--audio-driver", "Dummy", "--path", $Root)
$R = "res://tests/animation/results/m083"
switch ($Option) {
  "--audit" { Step audit { & $Py "$AA/transition_analysis_083.py" audit } }
  "--bridge" { Step bridge { & $Py "$AA/transition_bridge.py" build --jobs 2 } }
  "--transitions" { Step tr { & $Godot @G -s res://tests/animation/run_golden_tests_083.gd -- --out=$R/golden_transitions_v083.json }; Step parity { & $Py "$AA/transition_analysis_083.py" parity }; Step continuity { & $Py "$AA/transition_analysis_083.py" continuity } }
  "--sprint" { Step geo { & $Godot @G -s res://tests/animation/sprint_geometry_083.gd -- --clip=res://assets/animations/football_v3_3/locomotion/sprint.json --out=$R/sprint_geometry_v083.json }; Step frozen { & $Py "$AA/golden_083.py" frozen }; Step contacts { & $Py "$AA/golden_083.py" contacts }; Step loops { & $Py "$AA/golden_083.py" loops } }
  "--acceptance" { Step gate { & $Py "$AA/golden_083.py" gate } }
  "--ball" { Step ball { & $Py "$AA/ball_regression_083.py" } }
  "--runtime" { Step rt { & $Godot @G -s res://tests/animation/run_transition_runtime_083.gd -- --out=$R/transition_runtime.json }; Step fp { & $Godot @G -s res://tests/animation/frozen_playback_083.gd -- --out=$R/frozen_playback.json } }
  "--holdout" { foreach ($sp in @("0.5", "1.0", "1.5", "2.0")) { Step "holdout_$sp" { & $Godot @G -s res://tests/animation/run_golden_tests_083.gd -- --out=$R/golden_transitions_holdout_$sp.json --phases=0.0391,0.1188,0.1874,0.2766,0.3572,0.4411,0.5297,0.6045,0.6812,0.7633,0.8449,0.9235 --speed=$sp } } }
  "--regression" { Step rig { & $Py "$AA/rig_integrity.py" verify }; Write-Host "isolated chain: BLOCKED on Windows (needs a Linux mount namespace)"; $Failed++ }
  "--package" { Step reports { & $Py "$AA/build_module08_3_report.py" }; Step tests { & $Py tests/animation/football_python_tests_083.py }; Step package { & $Py "$AA/package_083.py" } }
  default { Write-Host "Option $Option: run the .sh runner on Linux / macOS"; $Failed++ }
}
Write-Host "failed steps: $Failed"; if ($Failed -eq 0) { exit 0 } else { exit 1 }
