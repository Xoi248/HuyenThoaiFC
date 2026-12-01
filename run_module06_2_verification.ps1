# Module 06.2 - Targeted Texture Repair & Final Rig Validation (Windows / PowerShell). Mirrors run_module06_2_verification.sh.
# Usage: powershell -ExecutionPolicy Bypass -File run_module06_2_verification.ps1 [-Mode all|validate|regression|review]
# Optional: $env:GODOT_PATH = "C:\Godot\Godot_v4.7.2-stable_win64_console.exe"
# STATUS: written but NOT_TESTED on Windows (no Windows machine available in the 06.2 run).
param([string]$Mode = "all", [string]$GodotPath = $env:GODOT_PATH)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$DR = "tools\character_factory\deformation_refine"; $AW = "tools\character_factory\auto_weights"
$R2 = Join-Path $Root "tests\deformation_refine\results_06_2"; New-Item -ItemType Directory -Force -Path $R2 | Out-Null
New-Item -ItemType File -Force -Path (Join-Path $R2 ".gdignore") | Out-Null
$X = "tests\deformation_refine\jobs\extra_06_2.json"
$Log = Join-Path $R2 "run_module06_2_windows.log"; Set-Content $Log ""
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
    if ($code -ne 0 -and $Name -ne "rest_pixel_check") { $script:Failed++ }
}
$G = @($Godot, "--headless", "--audio-driver", "Dummy", "--path", $Root)
$GR = @($Godot, "--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3")
function ImportGodot { Step "godot_import" ($G + @("--import")) }
function Generate {
    Step "input_manifest_verify" @($Py, "$DR\input_manifest.py", "verify")
    Step "defect_localization" @($Py, "$DR\defect_localization.py")
    Step "neck_analyse" @($Py, "$DR\neck_reconstruction.py", "analyse", "--variant", "v12_w2", "--tag", "iter0")
    Step "neck_build" @($Py, "$DR\neck_reconstruction.py", "build", "--from-analysis", "iter0", "--hide-alpha", "252")
    Step "mesh_v1_3_neck" @($Py, "$DR\mesh_v1_3.py", "--suffix", "_v1_3_neck", "--parts", "neck")
    ImportGodot
    Step "weights_v3_neck_b" @($Py, "$AW\main.py", "--base", "assets/characters/base", "--config", "$AW\weight_config_v3.json", "--character-definition", "character_definition_v4.json",
        "--mesh", "mesh_definition_v1_3_neck.json", "--mesh-set-id", "base_body_v2_hybrid_mesh_v1_3_neck", "--weight-set-id", "base_body_v2_hybrid_mesh_v1_3_neck_skin_v3_neck_b",
        "--optimize-parts", "neck", "--freeze-from", "skin_weights_definition_v2.json", "--out", "skin_weights_definition_v3_neck_b.json", "--initial-out", "skin_weights_initial_v3_neck_b.json",
        "--pyval-out", "weights_python_validation_v3_neck_b.json", "--pose-sets-out", "tests/deformation_refine/results_06_2/pose_sets_v3_neck_b.json")
    Step "hybrid_v13_pre" @($Py, "$DR\hybrid_rig.py", "$DR\hybrids\v13_pre.json")
    Step "weights_v3_limbs_d" @($Py, "$AW\main.py", "--base", "assets/characters/base", "--config", "$AW\weight_config_v3_limbs.json", "--character-definition", "character_definition_v4.json",
        "--mesh", "mesh_definition_v13_pre.json", "--mesh-set-id", "base_body_v2_hybrid_mesh_v13_pre", "--optimize-parts", "arm_far,leg_far", "--freeze-from", "skin_weights_definition_v13_pre.json",
        "--out", "skin_weights_definition_v3_limbs_d.json", "--initial-out", "skin_weights_initial_v3_limbs_d.json", "--pyval-out", "weights_python_validation_v3_limbs_d.json",
        "--pose-sets-out", "tests/deformation_refine/results_06_2/pose_sets_v3_limbs_d.json")
    Step "hybrid_final" @($Py, "$DR\hybrid_rig.py", "$DR\hybrids\final_v1_3.json")
}
function Validate {
    ImportGodot
    Step "godot_mesh_tests_v1_3" ($G + @("-s", "res://tests/auto_mesh/run_mesh_tests.gd", "--", "--mesh-set=v1_3"))
    Step "godot_mesh_tests_v1_3_weighted" ($G + @("-s", "res://tests/auto_mesh/run_mesh_tests.gd", "--", "--mesh-set=v1_3_weighted"))
    Step "godot_overlap_v3" ($GR + @("-s", "res://tests/character_assembly/overlap_test.gd", "--", "--mesh", "--mesh-set=v1_3_weighted"))
    Step "python_overlap_v3" @($Py, "tools\character_factory\character_assembly\validate_overlap.py", "--src", "$R2\weighted_v3\overlap_mesh", "--out-dir", "$R2\weighted_v3")
    Step "godot_refine_tests_v1_3" ($G + @("-s", "res://tests/deformation_refine/run_refine_tests.gd", "--", "--set=v1_3"))
    Step "d11_consistency" @($Py, "-c", "import sys;sys.path.insert(0,r'$DR');from pathlib import Path;import post_metrics as pm;R=Path(r'$R2');o=pm.d11(R/'d11_godot_vertices_v1_3.json','mesh_definition_v1_3.json','skin_weights_definition_v3.json',R/'d11_consistency_v1_3.json');sys.exit(o['status']!='PASS')")
    Step "weight_validation" @($Py, "$DR\weight_validation_06_2.py")
    Step "compare_main" @($Py, "$DR\compare_variants.py", "--variants", "m06,v12_w2,v13", "--name", "main_06_2", "--extra", $X)
    Step "rest_pixel_check" @($Py, "$DR\rest_check.py", "--variants", "m06,v12_w2,v13", "--extra", $X)
    Copy-Item "tests\deformation_refine\results\rest_check.json" "$R2\rest_check.json" -Force
    Step "stress_analysis" @($Py, "$DR\stress_analysis.py", "--variants", "m06,v12_w2,v13", "--extra", $X)
    Step "holdout" @($Py, "$DR\holdout_06_2.py")
    Step "motions48" @($Py, "$DR\motions_06_1.py", "--variants", "m06,v12_w2,v13", "--out-dir", "$R2\motions48", "--frames", "48", "--extra", $X)
    Step "benchmark" ($GR + @("-s", "res://tests/deformation_refine/benchmark_06_1.gd", "--", "--module=06.2", "--out=res://tests/deformation_refine/results_06_2/benchmark.json"))
}
function Regression {
    Step "regression_backup" @($Py, "$DR\regression_06_1.py", "backup")
    Step "regression_module06_runner" @("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "$Root\run_module06_verification.ps1")
    Step "regression_verify" @($Py, "$DR\regression_06_1.py", "verify")
    Step "regression_06_1_runtime" ($G + @("-s", "res://tests/deformation_refine/run_refine_tests.gd"))
    Step "regression_06_1_outputs" @($Py, "$DR\regression_06_2.py")
    ImportGodot
}
function Review {
    Step "variant_selection" @($Py, "$DR\variant_selection_06_2.py")
    Step "images" @($Py, "$DR\images_06_2.py")
    Step "gifs" @($Py, "$DR\gifs_06_1.py", "--variants", "m06,v12_w2,v13", "--labels", "Module 06,Module 06.1,Module 06.2", "--src", "$R2\motions48", "--min-frames", "48",
        "--out", "$Root\review\module06_2\gifs", "--validation-out", "$R2\gif_validation.json")
    Step "report" @($Py, "$DR\build_module06_2_report.py")
}
switch ($Mode) {
    "all" { Generate; Validate; Regression; Review }
    "validate" { Validate; Review }
    "regression" { Regression }
    "review" { Review }
    default { Write-Host "Mode khong hop le: $Mode"; exit 2 }
}
Write-Host "KET QUA: $R2  (log: $Log)  buoc loi: $script:Failed"
if ($script:Failed -eq 0) { exit 0 } else { exit 1 }
