# Module 08 - Football Animation Library & Motion Quality System (Windows / PowerShell). Mirrors run_module08_verification.sh.
# Usage: powershell -ExecutionPolicy Bypass -File run_module08_verification.ps1 [-Mode all|core|extended|generate-one|validate-one|validate-all|ground|ik|transitions|events|visual|regression|benchmark|render|package] [-Id animation_id]
# Exit: 0 all steps passed, 1 a step failed, 2 bad mode, 3 Godot 4.7.2 not found.  STATUS: written, NOT_TESTED on Windows.
# Note: --regression uses tools/animation_authoring/isolated_regression_08.py, which runs the Module 06.2 bash runner (needs Git Bash / WSL on Windows).
param([string]$Mode = "all", [string]$Id = "", [string]$GodotPath = $env:GODOT_PATH)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$AA = "tools\animation_authoring"
$R = Join-Path $Root "tests\animation\results"; New-Item -ItemType Directory -Force -Path (Join-Path $R "football") | Out-Null
New-Item -ItemType File -Force -Path (Join-Path $R ".gdignore") | Out-Null
$Tmp = Join-Path $env:TEMP "m8"; New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
$Log = Join-Path $R "run_module08_windows.log"; Set-Content $Log ""
$cands = New-Object System.Collections.Generic.List[string]
if ($GodotPath) { $cands.Add($GodotPath) }
foreach ($n in "godot", "godot4", "godot.exe", "godot4.exe") { $c = Get-Command $n -ErrorAction SilentlyContinue; if ($c) { $cands.Add($c.Source) } }
Get-ChildItem -ErrorAction SilentlyContinue "$Root\tools\godot\Godot*.exe", "$env:USERPROFILE\Downloads\Godot*\Godot*console.exe", "C:\Godot\Godot*.exe" | ForEach-Object { $cands.Add($_.FullName) }
$Godot = $null
foreach ($p in $cands) { $v = (& $p --version 2>$null | Select-Object -First 1); if ("$v".StartsWith("4.7.2")) { $Godot = $p; break } }
if (-not $Godot) { Write-Host "KHONG TIM THAY Godot 4.7.2. Dat `$env:GODOT_PATH" -ForegroundColor Red; exit 3 }
$env:GODOT_BIN = $Godot; $env:GODOT_PATH = $Godot
$Py = (Get-Command python -ErrorAction SilentlyContinue).Source; if (-not $Py) { $Py = (Get-Command py).Source }
& $Py -m pip install --quiet numpy pillow scipy | Out-Null
$script:Failed = 0
function Step([string]$Name, [string[]]$Cmd) {
    Write-Host "== $Name"; Add-Content $Log "===== $Name | $(Get-Date -Format o)`n$($Cmd -join ' ')"
    $exe = $Cmd[0]; $a2 = @(); if ($Cmd.Length -gt 1) { $a2 = $Cmd[1..($Cmd.Length - 1)] }
    & $exe @a2 *>> $Log; $code = $LASTEXITCODE
    Add-Content $Log "exit=$code"; Write-Host "   exit=$code"
    if ($code -ne 0) { $script:Failed++ }
}
$G = @($Godot, "--headless", "--audio-driver", "Dummy", "--path", $Root)
$GR = @($Godot, "--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3")
$P0 = "idle,walk,run,sprint,run_start,run_stop,dribble_run,receive_ball,short_pass,long_pass,normal_shot,power_shot,standing_tackle,jump,landing,celebration,gk_ready,gk_catch"
$P1 = "dribble_walk,trap_ball,turn_with_ball,through_pass,volley,sliding_tackle,block,interception,header,disappointed,hit_reaction,gk_dive"
function ImportG { Step "godot_import" ($G + @("--import")) }
function BatchAll { Step "godot_batch" @($Py, "$AA\animation_tool.py", "batch", "--manifest", "assets/animations/football/football_batch.json", "--out", "tests/animation/results/football/batch_report.json") }
function Gate { Step "quality_gate" @($Py, "$AA\football_gate.py"); Step "registry" @($Py, "$AA\football_library.py", "registry") }
function Generate([string]$ids) { Step "specs" @($Py, "$AA\football_specs.py"); Step "build_clips" @($Py, "$AA\football_library.py", "build", "--only", $ids, "--jobs", "2"); ImportG; BatchAll; Gate }
function Visual { Step "visual_validator" @($Py, "$AA\visual_validator.py", "--clips", "all", "--out", "tests/animation/results/visual"); Step "visual_fixtures" @($Py, "$AA\visual_validator.py", "--fixtures", "--out", "tests/animation/results/visual") }
function Runtime { ImportG; Step "godot_football_tests" ($G + @("-s", "res://tests/animation/run_football_tests.gd", "--", "--out=res://tests/animation/results/football_godot_tests.json")) }
function PyTests { Step "kick_regression" @($Py, "$AA\kick_regression_08.py"); Step "football_python_tests" @($Py, "tests\animation\football_python_tests.py") }
function Regression { Step "rig_integrity" @($Py, "$AA\rig_integrity.py", "verify"); ImportG
    Step "module07_godot_suite" ($G + @("-s", "res://tests/animation/run_animation_tests.gd", "--", "--out=res://tests/animation/results/"))
    Step "module07_python_suite" @($Py, "tests\animation\test_anim_core.py")
    Step "isolated_regression" @($Py, "$AA\isolated_regression_08.py"); Step "rig_integrity_post" @($Py, "$AA\rig_integrity.py", "verify") }
function Bench { Step "benchmark_08" ($GR + @("-s", "res://tests/animation/benchmark_08.gd", "--", "--out=res://tests/animation/results/benchmark_08.json"))
    Step "benchmark_07_rerun" ($GR + @("-s", "res://tests/animation/benchmark_07.gd", "--", "--out=res://tests/animation/results/benchmark_07_rerun.json")) }
function Render { Step "football_ui_capture" ($GR + @("-s", "res://tests/animation/football_ui_capture.gd", "--", "--out=$Tmp\ui")); Step "baseline_audit" @($Py, "$AA\baseline_audit_08.py"); Step "review" @($Py, "$AA\review_08.py", "--ui", "$Tmp\ui") }
function Package { Step "reports" @($Py, "$AA\build_module08_report.py"); Step "package" @($Py, "$AA\package_08.py") }
switch ($Mode) {
    "all" { Generate "$P0,$P1"; Visual; Gate; Runtime; PyTests; Regression; Bench; Render; Gate; PyTests; Package }
    "core" { Generate $P0 }
    "extended" { Generate $P1 }
    "generate-one" { if (-not $Id) { exit 2 }; Generate $Id }
    "validate-one" { if (-not $Id) { exit 2 }; ImportG; BatchAll; Step "visual_one" @($Py, "$AA\visual_validator.py", "--clips", $Id, "--out", "$Tmp\visual_$Id"); Gate }
    "validate-all" { ImportG; BatchAll; Visual; Gate }
    { $_ -in "ground", "transitions", "events" } { Runtime }
    "ik" { PyTests }
    "visual" { Visual }
    "regression" { Regression }
    "benchmark" { Bench }
    "render" { Render }
    "package" { Package }
    default { Write-Host "mode khong hop le: $Mode"; exit 2 }
}
Write-Host ""; Write-Host "KET QUA: $R   (log: $Log)   buoc loi: $script:Failed"
if ($script:Failed -eq 0) { exit 0 } else { exit 1 }
