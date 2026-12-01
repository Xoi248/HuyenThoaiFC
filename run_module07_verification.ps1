# Module 07 - Animation Editor & Automated Animation Authoring System (Windows / PowerShell). Mirrors run_module07_verification.sh.
# Usage: powershell -ExecutionPolicy Bypass -File run_module07_verification.ps1 [-Mode all|validate|render|benchmark|regression|review]
# Optional: $env:GODOT_PATH = "C:\Godot\Godot_v4.7.2-stable_win64_console.exe"
# Exit: 0 all steps passed, 1 a step failed, 2 bad mode, 3 Godot 4.7.2 not found.
# STATUS: written but NOT_TESTED on Windows (no Windows machine available in the Module 07 run).
# Note: the regression mode calls the 06.2 bash runner only on macOS/Linux; on Windows it runs run_module06_2_verification.ps1 -Mode regression.
param([string]$Mode = "all", [string]$GodotPath = $env:GODOT_PATH)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$AA = "tools\animation_authoring"
$R = Join-Path $Root "tests\animation\results"; New-Item -ItemType Directory -Force -Path $R | Out-Null
New-Item -ItemType File -Force -Path (Join-Path $R ".gdignore") | Out-Null
$Tmp = Join-Path $R "tmp"; New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
$Log = Join-Path $R "run_module07_windows.log"; Set-Content $Log ""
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
$G = @($Godot, "--headless", "--audio-driver", "Dummy", "--path", $Root)
$GR = @($Godot, "--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3")
function Validate {
    Step "rig_integrity" @($Py, "$AA\rig_integrity.py", "verify")
    Step "godot_import" ($G + @("--import"))
    Step "godot_animation_tests" ($G + @("-s", "res://tests/animation/run_animation_tests.gd", "--", "--out=res://tests/animation/results/"))
    Step "editor_ui_tests" ($GR + @("-s", "res://tests/animation/editor_ui_test.gd", "--", "--out=$Tmp\editor"))
    Step "python_cli_tests" @($Py, "tests\animation\test_anim_core.py")
}
function Render {
    Step "render_suite" ($GR + @("-s", "res://tests/animation/render_suite.gd", "--", "--out=$Tmp\render"))
    Step "review_images" @($Py, "$AA\review_images.py", "--render", "$Tmp\render", "--editor", "$Tmp\editor", "--out", "$Root\review\module07")
}
function Bench {
    Step "benchmark_07" ($GR + @("-s", "res://tests/animation/benchmark_07.gd", "--", "--out=res://tests/animation/results/benchmark_07.json"))
    Step "benchmark_06_2_rerun" ($GR + @("-s", "res://tests/deformation_refine/benchmark_06_1.gd", "--", "--module=06.2", "--out=res://tests/animation/results/benchmark_06_2_rerun.json"))
}
function Regression {
    Step "rig_integrity_pre" @($Py, "$AA\rig_integrity.py", "verify")
    Step "regression_06_2_runner" @("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "$Root\run_module06_2_verification.ps1", "-Mode", "regression")
    Step "godot_mesh_tests_v1_3" ($G + @("-s", "res://tests/auto_mesh/run_mesh_tests.gd", "--", "--mesh-set=v1_3"))
    Step "godot_refine_tests_v1_3" ($G + @("-s", "res://tests/deformation_refine/run_refine_tests.gd", "--", "--set=v1_3"))
    Step "rig_integrity_post" @($Py, "$AA\rig_integrity.py", "verify")
}
function Review { Step "reports" @($Py, "$AA\build_module07_report.py") }
switch ($Mode) {
    "all" { Validate; Render; Bench; Regression; Review }
    "validate" { Validate }
    "render" { Render }
    "benchmark" { Bench }
    "regression" { Regression }
    "review" { Review }
    default { Write-Host "mode khong hop le: $Mode"; exit 2 }
}
Write-Host ""; Write-Host "KET QUA: $R   (log: $Log)   buoc loi: $script:Failed"
if ($script:Failed -eq 0) { exit 0 } else { exit 1 }
