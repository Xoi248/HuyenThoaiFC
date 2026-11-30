# Module 06.1 - Deformation Refinement verification (Windows / PowerShell). Mirrors run_module06_1_verification.sh.
# Usage: powershell -ExecutionPolicy Bypass -File run_module06_1_verification.ps1 [-Mode all|joint|regression|production|holdout|benchmark|review|rebuild-cache|no-cache] [-Joint elbow_far]
# Optional: $env:GODOT_PATH = "C:\Godot\Godot_v4.7.2-stable_win64_console.exe"
# STATUS: written but NOT_TESTED on Windows (no Windows machine available in the 06.1 run).
param([string]$Mode = "all", [string]$Joint = "", [string]$GodotPath = $env:GODOT_PATH)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$DR = "tools\character_factory\deformation_refine"; $AW = "tools\character_factory\auto_weights"
$Res = Join-Path $Root "tests\deformation_refine\results"; New-Item -ItemType Directory -Force -Path $Res | Out-Null
$Log = Join-Path $Res "run_module06_1_windows.log"; Set-Content $Log ""
$Expected = "4.7.2"
$cands = New-Object System.Collections.Generic.List[string]
if ($GodotPath) { $cands.Add($GodotPath) }
foreach ($n in "godot", "godot4", "godot.exe", "godot4.exe") { $c = Get-Command $n -ErrorAction SilentlyContinue; if ($c) { $cands.Add($c.Source) } }
Get-ChildItem -ErrorAction SilentlyContinue "$Root\tools\godot\Godot*.exe", "$env:USERPROFILE\Downloads\Godot*\Godot*console.exe", "C:\Godot\Godot*.exe" | ForEach-Object { $cands.Add($_.FullName) }
$Godot = $null
foreach ($p in $cands) { $v = (& $p --version 2>$null | Select-Object -First 1); if ("$v".StartsWith($Expected)) { $Godot = $p; break } }
if (-not $Godot) { Write-Host "KHONG TIM THAY Godot $Expected. Dat `$env:GODOT_PATH" -ForegroundColor Red; exit 3 }
$env:GODOT_BIN = $Godot
$Py = (Get-Command python -ErrorAction SilentlyContinue).Source; if (-not $Py) { $Py = (Get-Command py).Source }
& $Py -m pip install --quiet numpy pillow scipy | Out-Null
$script:Failed = 0
function Step([string]$Name, [string[]]$Cmd) {
    Write-Host "== $Name"; Add-Content $Log "===== $Name | $(Get-Date -Format o)`n$($Cmd -join ' ')"
    $exe = $Cmd[0]; $args2 = @(); if ($Cmd.Length -gt 1) { $args2 = $Cmd[1..($Cmd.Length - 1)] }
    & $exe @args2 *>> $Log; $code = $LASTEXITCODE
    Add-Content $Log "exit=$code"; Write-Host "   exit=$code"
    if ($code -ne 0) { $script:Failed++ }
}
$NoCache = @()
if ($Mode -eq "rebuild-cache") { Remove-Item -Recurse -Force -ErrorAction SilentlyContinue "tests\deformation_refine\cache\weight_opt"; Get-ChildItem -Recurse $Res -Filter "_render_cache_keys.json" | Remove-Item; $Mode = "all" }
if ($Mode -eq "no-cache") { $NoCache = @("--no-cache"); $Mode = "all" }
function ImportGodot { Step "godot_import" @($Godot, "--headless", "--audio-driver", "Dummy", "--path", $Root, "--import") }
function Production { Step "compare_variants_main" (@($Py, "$DR\compare_variants.py", "--variants", "m06,v12_w1,v12_w2", "--name", "main") + $NoCache); Step "rest_pixel_check" @($Py, "$DR\rest_check.py", "--variants", "m06,v12_w1,v12_w2") }
function GodotTests {
    Step "godot_mesh_tests_v1_2" @($Godot, "--headless", "--audio-driver", "Dummy", "--path", $Root, "-s", "res://tests/auto_mesh/run_mesh_tests.gd", "--", "--mesh-set=v1_2")
    Step "godot_mesh_tests_v1_2_weighted" @($Godot, "--headless", "--audio-driver", "Dummy", "--path", $Root, "-s", "res://tests/auto_mesh/run_mesh_tests.gd", "--", "--mesh-set=v1_2_weighted")
    Step "godot_refine_tests" @($Godot, "--headless", "--audio-driver", "Dummy", "--path", $Root, "-s", "res://tests/deformation_refine/run_refine_tests.gd")
    Step "godot_overlap_v2" @($Godot, "--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/character_assembly/overlap_test.gd", "--", "--mesh", "--mesh-set=v1_2_weighted")
    Step "python_overlap_v2" @($Py, "tools\character_factory\character_assembly\validate_overlap.py", "--src", "$Res\weighted_v2\overlap_mesh", "--out-dir", "$Res\weighted_v2")
}
function Holdout { Step "holdout_validation" (@($Py, "$DR\holdout_eval.py", "--final", "v12_w2") + $NoCache) }
function Bench { Step "godot_benchmark" @($Godot, "--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/deformation_refine/benchmark_06_1.gd") }
function Review {
    Step "motions" (@($Py, "$DR\motions_06_1.py", "--final", "v12_w2") + $NoCache)
    foreach ($s in "post_metrics.py", "images_06_1.py", "gifs_06_1.py", "td_update.py", "build_module06_1_report.py") { Step $s @($Py, "$DR\$s") }
}
function Regression {
    Step "regression_backup" @($Py, "$DR\regression_06_1.py", "backup")
    Step "regression_module06_runner" @("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "$Root\run_module06_verification.ps1")
    Step "regression_verify" @($Py, "$DR\regression_06_1.py", "verify")
    ImportGodot
}
switch ($Mode) {
    "all" {
        Step "input_manifest_verify" @($Py, "$DR\input_manifest.py", "verify")
        foreach ($p in 1, 2, 3) { Step "mesh_v1_2_candidate_p$p" @($Py, "$DR\mesh_v1_2.py", "--pad", "$p", "--suffix", "_v1_2_p$p") }
        foreach ($p in 2, 3) { Step "weights_method_v1_p$p" (@($Py, "$AW\main.py", "--base", "assets/characters/base", "--mesh", "mesh_definition_v1_2_p$p.json", "--mesh-set-id", "base_body_v2_hybrid_mesh_v1_2",
            "--out", "skin_weights_definition_v1_2_p${p}_method_v1.json", "--initial-out", "skin_weights_initial_v1_2_p$p.json", "--pyval-out", "weights_python_validation_v1_2_p${p}_method_v1.json",
            "--pose-sets-out", "tests/deformation_refine/results/pose_sets_p$p.json") + $NoCache) }
        ImportGodot
        Step "padding_selection" @($Py, "$DR\select_padding.py", $Godot)
        Step "weights_v2" (@($Py, "$AW\main.py", "--base", "assets/characters/base", "--config", "$AW\weight_config_v2.json", "--mesh", "mesh_definition_v1_2.json", "--mesh-set-id", "base_body_v2_hybrid_mesh_v1_2",
            "--out", "skin_weights_definition_v2.json", "--initial-out", "skin_weights_initial_v2.json", "--pyval-out", "weights_python_validation_v2.json", "--pose-sets-out", "tests/deformation_refine/results/pose_sets_v2.json") + $NoCache)
        ImportGodot; GodotTests; Production; Holdout; Bench; Regression; Review
    }
    "joint" { ImportGodot; Step "joint_$Joint" @($Py, "$DR\compare_variants.py", "--variants", "m06,v12_w1,v12_w2", "--name", "joint_$Joint", "--joints", $Joint, "--no-tint") }
    "regression" { Regression }
    "production" { ImportGodot; Production }
    "holdout" { ImportGodot; Holdout }
    "benchmark" { ImportGodot; Bench }
    "review" { Review }
    default { Write-Host "Mode khong hop le: $Mode"; exit 2 }
}
Write-Host "KET QUA: $Res  (log: $Log)  buoc loi: $script:Failed"
if ($script:Failed -eq 0) { exit 0 } else { exit 1 }
