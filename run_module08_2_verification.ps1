# Module 08.2 - Golden Motion Quality Gate (Windows PowerShell). NOT_TESTED on Windows (written, never executed there).
# Usage: .\run_module08_2_verification.ps1 [-Option --golden|--analysis|--transitions|--tests|--regression|--package]
# --visual / --render / --benchmark need Godot rendering (xvfb on Linux): run the .sh runner. The isolated chain needs a Linux mount
# namespace: on Windows --regression is reported BLOCKED, never PASS.
param([string]$Option = "--golden")
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path; Set-Location $Root
$Godot = $env:GODOT_PATH; if (-not $Godot) { $Godot = (Get-Command godot -ErrorAction SilentlyContinue).Source }
if (-not $Godot -or -not ((& $Godot --version) -match "^4\.7\.2")) { Write-Host "KHONG TIM THAY Godot 4.7.2 (dat GODOT_PATH)"; exit 3 }
$Py = (Get-Command python -ErrorAction SilentlyContinue).Source; if (-not $Py) { $Py = (Get-Command py).Source }
$AA = "tools/animation_authoring"; $Failed = 0
function Step($Name, [scriptblock]$Cmd) { Write-Host "== $Name"; & $Cmd; $c = $LASTEXITCODE; Write-Host "   exit=$c"; if ($c -ne 0) { $script:Failed++ } }
$G = @("--headless", "--audio-driver", "Dummy", "--path", $Root)
switch ($Option) {
  "--golden" { Step specs { & $Py "$AA/football_specs_v3.py" }; Step build { & $Py "$AA/football_library.py" build --version 3 --jobs 2 }; Step batch { & $Py "$AA/animation_tool.py" batch --manifest assets/animations/football_v3/football_batch_v3.json --out tests/animation/results/football_v3/batch_report.json }; Step registry { & $Py "$AA/football_library.py" registry --version 3 } }
  "--analysis" { Step analysis { & $Py "$AA/golden_082.py" all } }
  "--transitions" { Step tr_v2 { & $Godot @G -s res://tests/animation/run_golden_tests_082.gd -- --out=res://tests/animation/results/m082/golden_transitions_v2.json --football-registry=v2 }; Step tr_v3 { & $Godot @G -s res://tests/animation/run_golden_tests_082.gd -- --out=res://tests/animation/results/m082/golden_transitions_v3.json --football-registry=v3 } }
  "--tests" { Step m08 { & $Godot @G -s res://tests/animation/run_football_tests.gd -- --out=res://tests/animation/results/m082/football_godot_tests_v3.json }; Step m081 { & $Godot @G -s res://tests/animation/run_football_tests_081.gd -- --out=res://tests/animation/results/m082/godot_081_v3.json }; Step gate { & $Py "$AA/golden_082.py" gate }; $env:FOOTBALL_LIB_VERSION = "3"; Step gate3 { & $Py "$AA/football_gate.py" }; Step py_m08 { & $Py tests/animation/football_python_tests.py }; Remove-Item Env:FOOTBALL_LIB_VERSION; Step golden_tests { & $Py tests/animation/football_python_tests_082.py } }
  "--regression" { Step rig { & $Py "$AA/rig_integrity.py" verify }; Write-Host "isolated chain: BLOCKED on Windows (needs a Linux mount namespace)"; $Failed++ }
  "--package" { Step reports { & $Py "$AA/build_module08_2_report.py" }; Step package { & $Py "$AA/package_082.py" } }
  default { Write-Host "Option $Option: run the .sh runner on Linux / macOS"; $Failed++ }
}
Write-Host "failed steps: $Failed"; if ($Failed -eq 0) { exit 0 } else { exit 1 }
