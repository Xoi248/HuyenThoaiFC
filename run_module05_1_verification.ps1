# Module 05.1 - Targeted Joint Coverage Repair (hip_near) verification (Huyen Thoai FC Character Factory)
# Usage (from the repo root):   powershell -ExecutionPolicy Bypass -File run_module05_1_verification.ps1
# Never overwrites the accepted Module 05 files (mesh_definition.json, character_definition.json, V2 textures, tests\auto_mesh\results).
# Optional:  $env:GODOT_PATH = "C:\Godot\Godot_v4.7.2-stable_win64_console.exe"
# Nothing here edits scenes, scripts or textures; it only runs Godot + Python and writes results.

param([string]$GodotPath = $env:GODOT_PATH, [switch]$AllowOtherVersion, [int]$TimeoutSec = 600)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Res = Join-Path $Root "tests\auto_mesh\results_v1_1"
$Base05 = Join-Path $Root "tests\auto_mesh\baseline_module05"
if (-not (Test-Path (Join-Path $Base05 "mesh_rest_render.png"))) { Write-Host "THIEU baseline Module 05: $Base05" -ForegroundColor Red; exit 4 }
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
    Write-Host '  powershell -ExecutionPolicy Bypass -File run_module05_1_verification.ps1'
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
$PyLog = Join-Path $Res "python_mesh.log"
$AM = "tools\character_factory\auto_mesh"
$B = "assets\characters\base"
# baseline integrity (Module 05 rest render used by C07)
$bad = 0
foreach ($line in Get-Content (Join-Path $Base05 "SHA256SUMS")) {
    $h, $f = $line -split "\s+", 2
    $f = $f.TrimStart("*")
    if (((Get-FileHash -Algorithm SHA256 (Join-Path $Root $f)).Hash.ToLower()) -ne $h) { $bad++ ; Write-Host "baseline changed: $f" -ForegroundColor Red }
}
$Steps.Add([ordered]@{ name = "baseline_integrity"; command = "Get-FileHash SHA256SUMS"; exit_code = $bad; log = "" })
Run-Step "module04_regression" "powershell" @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $Root "run_module04_verification.ps1"), "-GodotPath", $Godot) $RegLog
if ($Py) {
    Run-Step "hip_reconstruction" $Py ($PyArgs + @("$AM\hip_reconstruction.py")) $PyLog
    Run-Step "python_mesh_v1_1" $Py ($PyArgs + @("$AM\main.py", "--base", $B, "--character-definition", "character_definition_v3.json", "--only", "leg_near", "--parent-mesh", "mesh_definition.json",
        "--config-override", "$AM\mesh_config_v1_1.json", "--suffix", "_v1_1", "--mesh-set-id", "base_body_v2_hybrid_mesh_v1_1")) $PyLog
    Run-Step "hip_weights_v1_1" $Py ($PyArgs + @("$AM\hip_coordinated_weights.py", "--base", $B)) $PyLog
    Run-Step "hip_weights_v1_compare" $Py ($PyArgs + @("$AM\hip_coordinated_weights.py", "--base", $B, "--mesh", "mesh_definition.json", "--smoke-in", "mesh_smoke_test_weights.json", "--smoke-out", "mesh_smoke_test_weights_v1_hip_compare.json")) $PyLog
    Run-Step "python_coverage_indicator" $Py ($PyArgs + @("tools\character_factory\auto_skeleton\coverage_analysis.py", "--character-definition", "character_definition_v3.json", "--only", "hip_near", "--out", "debug/auto_mesh_v1_1/joint_coverage_analysis_hip_near_v3.json")) $PyLog
    Run-Step "python_texture_checks" $Py ($PyArgs + @("$AM\module05_1_texture_checks.py")) $PyLog
}
Run-Step "godot_import" $Godot @("--headless", "--audio-driver", "Dummy", "--path", $Root, "--import") $ImportLog
Run-Step "godot_mesh_tests_v1_1" $Godot @("--headless", "--audio-driver", "Dummy", "--path", $Root, "-s", "res://tests/auto_mesh/run_mesh_tests.gd", "--", "--mesh-set=v1_1") $RuntimeLog
Run-Step "godot_render_v1_1" $Godot @("--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/auto_mesh/render_validation.gd", "--", "--mesh-set=v1_1") $RuntimeLog
Run-Step "godot_deformation_v1_1" $Godot @("--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/auto_mesh/deformation_smoke_test.gd", "--", "--mesh-set=v1_1") $RuntimeLog
Run-Step "godot_overlap_v1_1" $Godot @("--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/character_assembly/overlap_test.gd", "--", "--mesh", "--mesh-set=v1_1") $RuntimeLog
Run-Step "godot_hip_probe" $Godot @("--audio-driver", "Dummy", "--path", $Root, "--rendering-driver", "opengl3", "-s", "res://tests/auto_mesh/hip_deformation_probe.gd") $RuntimeLog
if ($Py) {
    Run-Step "python_render_compare_v1_1" $Py ($PyArgs + @("$AM\validate_mesh_render.py", "--render", "$Res\render", "--baseline", "tests\auto_mesh\results\baseline_module04\skeleton_idle_render.png", "--out", $Res)) $PyLog
    Run-Step "python_pack_mesh_motion_v1_1" $Py ($PyArgs + @("$AM\pack_mesh_motion.py", "--src", "$Res\deform", "--out", $Res)) $PyLog
    Run-Step "python_overlap_compare_v1_1" $Py ($PyArgs + @("tools\character_factory\character_assembly\validate_overlap.py", "--src", "$Res\overlap_mesh", "--out-dir", $Res)) $PyLog
    Run-Step "python_hip_analysis" $Py ($PyArgs + @("$AM\analyze_hip_probes.py")) $PyLog
    Run-Step "python_previews" $Py ($PyArgs + @("$AM\module05_1_previews.py")) $PyLog
    Run-Step "python_pack_hip_motion" $Py ($PyArgs + @("$AM\pack_hip_motion.py")) $PyLog
}
$manifest = [ordered]@{
    runner = "run_module05_1_verification.ps1"; started = $Started; finished = (Get-Date -Format o)
    godot_executable = $Godot; godot_version = $GodotVersion
    os = [System.Environment]::OSVersion.VersionString; machine = $env:COMPUTERNAME
    python = $(if ($Py) { (& $Py @PyArgs --version 2>&1) -join " " } else { $null })
    steps = $Steps
}
$manifest | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 (Join-Path $Res "run_manifest_module05_1.json")
if ($Py) { & $Py @PyArgs "$AM\build_module05_1_report.py" }
Write-Host ""
Write-Host "KET QUA: $Res" -ForegroundColor Green
Write-Host "Report : $Root\assets\characters\base\metadata\module05_1_validation_report.json" -ForegroundColor Green
