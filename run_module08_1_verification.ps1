# Module 08.1 - Football Motion Refinement & Contact Continuity (Windows PowerShell). NOT_TESTED on Windows (written, never executed there).
# Usage: .\run_module08_1_verification.ps1 [-Option --all|--audit|--contact|--golden|--library|--visual|--tests|--regression|--benchmark|--render|--package]
# The isolated 03.1-06.2 chain (--regression) needs a Linux mount namespace (unshare); on Windows it is reported BLOCKED, never PASS.
param([string]$Option = "--all")
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path; Set-Location $Root
$Godot = $env:GODOT_PATH; if (-not $Godot) { $Godot = (Get-Command godot -ErrorAction SilentlyContinue).Source }
if (-not $Godot -or -not ((& $Godot --version) -match "^4\.7\.2")) { Write-Host "KHONG TIM THAY Godot 4.7.2 (dat GODOT_PATH)"; exit 3 }
$Py = (Get-Command python -ErrorAction SilentlyContinue).Source; if (-not $Py) { $Py = (Get-Command py).Source }
$AA = "tools/animation_authoring"; $Failed = 0; $Steps = @()
function Step($Name, [scriptblock]$Cmd) { Write-Host "== $Name"; & $Cmd; $c = $LASTEXITCODE; Write-Host "   exit=$c"; if ($c -ne 0) { $script:Failed++ }; $script:Steps += @{name=$Name; exit_code=$c} }
$G = @("--headless", "--audio-driver", "Dummy", "--path", $Root)
switch ($Option) {
  "--audit" { Step audit { & $Py "$AA/audit_081.py" --label module08_baseline } }
  "--contact" { Step contact { & $Py "$AA/audit_081.py" --registry assets/animations/registry/football_animation_registry_v2.json --label candidate_v2 }; Step kick { & $Py "$AA/kick_regression_081.py" } }
  "--library" { Step specs { & $Py "$AA/football_specs_v2.py" }; Step build { & $Py "$AA/football_library.py" build --version 2 --jobs 2 }; Step batch { & $Py "$AA/animation_tool.py" batch --manifest assets/animations/football_v2/football_batch_v2.json --out tests/animation/results/football_v2/batch_report.json }; Step registry { & $Py "$AA/football_library.py" registry --version 2 } }
  "--tests" { Step godot_m081 { & $Godot @G -s res://tests/animation/run_football_tests_081.gd -- --out=res://tests/animation/results/m081/godot_081_v2.json }; $env:FOOTBALL_LIB_VERSION = "2"; Step gate { & $Py "$AA/football_gate.py" }; Step py_m08 { & $Py tests/animation/football_python_tests.py }; Remove-Item Env:FOOTBALL_LIB_VERSION; Step py_m081 { & $Py tests/animation/football_python_tests_081.py } }
  "--regression" { Step rig { & $Py "$AA/rig_integrity.py" verify }; Write-Host "isolated chain: BLOCKED on Windows (needs a Linux mount namespace)"; $Failed++ }
  "--package" { Step reports { & $Py "$AA/build_module08_1_report.py" }; Step package { & $Py "$AA/package_081.py" } }
  default { Write-Host "--all / --visual / --render / --benchmark: run the .sh runner on Linux / macOS (Godot renders under xvfb). Option: $Option"; $Failed++ }
}
Write-Host "failed steps: $Failed"; if ($Failed -eq 0) { exit 0 } else { exit 1 }
