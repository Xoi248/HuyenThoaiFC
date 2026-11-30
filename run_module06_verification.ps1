# Module 06 - Auto Weight Painting & Deformation Optimization verification (Huyen Thoai FC Character Factory)
# Usage (from the repo root):   powershell -ExecutionPolicy Bypass -File run_module06_verification.ps1  [-SkipRegression]
# Never overwrites the accepted Module 05 files (mesh_definition.json, character_definition.json, V2 textures, tests\auto_mesh\results).
# Optional:  $env:GODOT_PATH = "C:\Godot\Godot_v4.7.2-stable_win64_console.exe"
# Nothing here edits scenes, scripts or textures; it only runs Godot + Python and writes results.

param(
    [switch]$SkipRegression,[string]$GodotPath = $env:GODOT_PATH, [switch]$AllowOtherVersion, [int]$TimeoutSec = 3600)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Res = Join-Path $Root "tests\auto_weights\results"
$Base051 = Join-Path $Root "tests\auto_weights\baseline_module05_1"
if (-not (Test-Path (Join-Path $Base051 "mesh_rest_render.png"))) { Write-Host "THIEU baseline Module 05.1: $Base051" -ForegroundColor Red; exit 4 }
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $Res
New-Item -ItemType Directory -Force -Path $Res | Out-Null
$ImportLog = Join-Path $Res "godot_import.log"
$RuntimeLog = Join-Path $Res "godot_mesh_runtime.log"
$RegLog = Join-Path $Res "mesh_regression.log"
Remove-Item -ErrorAction SilentlyContinue $ImportLog, $RuntimeLog, $RegLog
$Expected = "4.7.2"

# ---------------------------------------------------------------- 1. find Godot
function Find-Godot {
    param([string]$Hint)
    $c = New-Object System.Collections.Generic.List[string]
    if ($Hint) { $c.Add($Hint) }
    foreach ($n in "godot", "godot4", "godot.exe", "godot4.exe") {
        $cmd = Get-Command $n -ErrorAction SilentlyContinue
        if ($cmd) { $c.Add($cmd.Source) }
    }
    $dirs = @("$Root\tools\godot", "$Root\godot", "C:\Godot", "C:\Tools\Godot", "$env:ProgramFiles\Godot",
              "${env:ProgramFiles(x86)}\Godot", "$env:LOCALAPPDATA\Godot", "$env:LOCALAPPDATA\Programs\Godot",
              "$env:USERPROFILE\Godot", "$env:USERPROFILE\Downloads", "$env:USERPROFILE\Desktop",
              "$env:USERPROFILE\scoop\apps\godot\current", "${env:ProgramFiles(x86)}\Steam\steamapps\common\Godot Engine")
    foreach ($d in $dirs) {
        if ($d -and (Test-Path $d)) {
            Get-ChildItem -Path $d -Recurse -Depth 2 -Filter "Godot*.exe" -ErrorAction SilentlyContinue |
                Sort-Object { if ($_.Name -match "console") { 0 } else { 1 } }, Name -Descending |
                ForEach-Object { $c.Add($_.FullName) }
        }
    }
    # prefer the *_console.exe next to a GUI exe (prints to the terminal / logs)
    $out = @()
    foreach ($p in $c) {
        if (-not (Test-Path $p)) { continue }
        $console = $p -replace "(?<!_console)\.exe$", "_console.exe"
        if (($console -ne $p) -and (Test-Path $console)) { $out += $console } else { $out += $p }
    }
    return $out | Select-Object -Unique
}

$cands = @(Find-Godot -Hint $GodotPath)
if ($cands.Count -eq 0) {
    Write-Host ""
    Write-Host "KHONG TIM THAY GODOT." -ForegroundColor Red
    Write-Host "Dat duong dan Godot 4.7.2 (ban console) roi chay lai, vi du:"
    Write-Host '  $env:GODOT_PATH = "C:\Godot\Godot_v4.7.2-stable_win64_console.exe"'
    Write-Host '  powershell -ExecutionPolicy Bypass -File run_module06_verification.ps1'
    Write-Host "Tai ban chinh thuc: https://godotengine.org/download/archive/4.7.2-stable/"
    exit 3
}

$Godot = $null; $GodotVersion = $null
foreach ($p in $cands) {
    $v = (& $p --version 2>$null | Select-Object -First 1)
    if ($v) { $v = $v.Trim() }
    Write-Host "Godot candidate: $p -> $v"
    if ($v -and $v.StartsWith($Expected)) { $Godot = $p; $GodotVersion = $v; break }
    if (-not $Godot -and $v) { $fallback = $p; $fallbackV = $v }
}
if (-not $Godot) {
    if ($AllowOtherVersion -and $fallback) { $Godot = $fallback; $GodotVersion = $fallbackV
        Write-Host "CANH BAO: dung Godot $GodotVersion (project nham 4.7.2)" -ForegroundColor Yellow }
    else { Write-Host "Khong co Godot $Expected. Dat GODOT_PATH toi Godot $Expected (hoac chay voi -AllowOtherVersion)." -ForegroundColor Red; exit 3 }
}
Write-Host "Using Godot: $Godot ($GodotVersion)" -ForegroundColor Green

# ---------------------------------------------------------------- python
$Py = $null; $PyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) { $Py = "py"; $PyArgs = @("-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $Py = "python" }
elseif (Get-Command python3 -ErrorAction SilentlyContinue) { $Py = "python3" }
if ($Py) { & $Py @PyArgs -m pip install --quiet numpy pillow scipy 2>&1 | Out-Null }

# ---------------------------------------------------------------- runner
$Steps = New-Object System.Collections.Generic.List[object]
function Run-Step {
    param([string]$Name, [string]$Exe, [string[]]$StepArgs, [string]$Log)
    $out = [System.IO.Path]::GetTempFileName(); $err = [System.IO.Path]::GetTempFileName()
    $quoted = $StepArgs | ForEach-Object { if ($_ -match "\s") { '"' + $_ + '"' } else { $_ } }
    $cmdLine = "`"$Exe`" " + ($quoted -join " ")
    Write-Host ""; Write-Host "== $Name" -ForegroundColor Cyan; Write-Host "   $cmdLine"
    $t0 = Get-Date
    $proc = Start-Process -FilePath $Exe -ArgumentList $quoted -NoNewWindow -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err -WorkingDirectory $Root
    $null = $proc.Handle   # keep the handle so ExitCode is available after exit (PowerShell 5.1 quirk)
    # a GDScript error inside a test coroutine means quit() is never called -> never wait forever
    if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
        try { $proc.Kill() } catch {}
        $code = "TIMEOUT"
        Write-Host "   TIMEOUT after $TimeoutSec s (Godot did not quit; see log for SCRIPT ERROR)" -ForegroundColor Red
    } else { $proc.WaitForExit(); $code = $proc.ExitCode }
    Add-Content -Path $Log -Value "===== $Name | $(Get-Date -Format o) | exit=$code`n$cmdLine"
    Get-Content $out, $err | Add-Content -Path $Log
    Get-Content $out | Select-Object -Last 25 | ForEach-Object { Write-Host "   $_" }
    Get-Content $err | Select-Object -Last 15 | ForEach-Object { Write-Host "   $_" -ForegroundColor DarkYellow }
    $errLines = @(Get-Content $out, $err | Select-String -Pattern "SCRIPT ERROR|Parse Error|^ERROR:|Failed to load" ).Count
    Remove-Item $out, $err -ErrorAction SilentlyContinue
    $Steps.Add([ordered]@{ name = $Name; command = $cmdLine; exit_code = $code; error_lines_in_log_so_far = $errLines;
        log = (Split-Path -Leaf $Log); seconds = [math]::Round(((Get-Date) - $t0).TotalSeconds, 2) })
    Write-Host "   exit=$code  error-lines=$errLines"
}

$Started = Get-Date -Format o
$PyLog = Join-Path $Res "python_weights.log"
$AW = "tools\character_factory\auto_weights"
$bad = 0
foreach ($line in Get-Content (Join-Path $Base051 "SHA256SUMS")) {
    $h, $f = $line -split "\s+", 2
    if (((Get-FileHash -Algorithm SHA256 (Join-Path $Root $f.TrimStart("*"))).Hash.ToLower()) -ne $h) { $bad++ }
}
$Steps.Add([ordered]@{ name = "baseline_integrity"; command = "Get-FileHash SHA256SUMS"; exit_code = $bad; log = "" })
if ($Py) {
    Run-Step "python_weights" $Py ($PyArgs + @("$AW\main.py", "--base", "assets\characters\base")) $PyLog
    Run-Step "python_render_jobs" $Py ($PyArgs + @("$AW\render_jobs.py")) $PyLog
}
Run-Step "godot_import" $Godot @("--headless", "--audio-driver", "Dummy", "--path", $Root, "--import") $ImportLog
Run-Step "godot_weight_tests" $Godot @("--headless", "--audio-driver", "Dummy", "--path", $Root, "-s", "res://tests/auto_weights/run_weight_tests.gd") $RuntimeLog
Run-Step "godot_render" $Godot @("--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/auto_weights/weighted_render.gd") $RuntimeLog
Run-Step "godot_overlap" $Godot @("--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/character_assembly/overlap_test.gd", "--", "--mesh", "--mesh-set=v1_1_weighted") $RuntimeLog
Run-Step "godot_benchmark" $Godot @("--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/auto_weights/benchmark.gd") $RuntimeLog
if ($Py) {
    Run-Step "python_overlap" $Py ($PyArgs + @("tools\character_factory\character_assembly\validate_overlap.py", "--src", "$Res\overlap_mesh", "--out-dir", $Res)) $PyLog
    Run-Step "python_render_metrics" $Py ($PyArgs + @("$AW\analyze_weighted_renders.py")) $PyLog
    Run-Step "python_previews" $Py ($PyArgs + @("$AW\module06_previews.py")) $PyLog
}
if (-not $SkipRegression -and $Py) {
    Run-Step "regression_snapshot" $Py ($PyArgs + @("$AW\regression_check.py", "snapshot")) $RegLog
    foreach ($m in @(@("04", "run_module04_verification.ps1"), @("05", "run_module05_verification.ps1"), @("05_1", "run_module05_1_verification.ps1"))) {
        Run-Step ("regression_pin_td_" + $m[0]) $Py ($PyArgs + @("$AW\regression_check.py", "pin-td")) $RegLog
        Run-Step ("regression_module" + $m[0]) "powershell" @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $Root $m[1]), "-GodotPath", $Godot) $RegLog
    }
    Run-Step "regression_restore_td" $Py ($PyArgs + @("$AW\regression_check.py", "restore-td")) $RegLog
}
$manifest = [ordered]@{
    runner = "run_module06_verification.ps1"; started = $Started; finished = (Get-Date -Format o)
    godot_executable = $Godot; godot_version = $GodotVersion
    os = [System.Environment]::OSVersion.VersionString; machine = $env:COMPUTERNAME
    steps = $Steps
}
$manifest | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 (Join-Path $Res "run_manifest_module06.json")
if ($Py) {
    if (-not $SkipRegression) { & $Py @PyArgs "$AW\regression_check.py" verify }
    & $Py @PyArgs "$AW\build_module06_report.py"
}
Write-Host ""
Write-Host "KET QUA: $Res" -ForegroundColor Green
Write-Host "Report : $Root\assets\characters\base\metadata\module06_validation_report.json" -ForegroundColor Green
