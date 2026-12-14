param(
    [string]$DevkitPro = $env:DEVKITPRO,
    [string]$Python = "python",
    [switch]$CheckPlume,
    [switch]$GpuProbe,
    [string]$MesaSdk
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $DevkitPro) { throw "Set DEVKITPRO or pass -DevkitPro." }
$DevkitPro = (Resolve-Path -LiteralPath $DevkitPro).Path.Replace("\","/")
$build = Join-Path $root "out/nx"
$config = @("-S",$root,"-B",$build,"-G","Ninja",
    "-DCMAKE_TOOLCHAIN_FILE=$($root.Replace('\','/'))/cmake/switch.cmake",
    "-DCMAKE_BUILD_TYPE=Release","-DDEVKITPRO=$DevkitPro")
$config += "-DEOT_BUILD_PLUME_CHECK=$(if($CheckPlume){'ON'}else{'OFF'})"
$config += "-DEOT_BUILD_GPU_PROBE=$(if($GpuProbe){'ON'}else{'OFF'})"
if ($MesaSdk) { $config += "-DEOT_NVK_SDK=$((Resolve-Path -LiteralPath $MesaSdk).Path.Replace('\','/'))" }
& cmake @config
if ($LASTEXITCODE -ne 0) { throw "CMake configure failed." }
& cmake --build $build --parallel 4
if ($LASTEXITCODE -ne 0) { throw "Switch build failed." }
& $Python (Join-Path $PSScriptRoot "check_switch_build.py") --build $build --devkitpro $DevkitPro
if ($LASTEXITCODE -ne 0) { throw "Switch artifact verification failed." }
Write-Output "Built platform probe: $build/eot-nx-probe.nro"
if ($GpuProbe) { Write-Output "Built Plume/NVK GPU probe: $build/eot-nx-gpu-probe.nro" }
Write-Output "Diagnostic NROs only; no game execution."
