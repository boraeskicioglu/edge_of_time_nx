param([int]$Jobs = 4, [string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$cmake = "C:/Program Files/CMake/bin/cmake.exe"
$build = Join-Path $root "out/boot-switch"
if (-not (Test-Path -LiteralPath (Join-Path $build "CMakeCache.txt"))) { throw "Build the Switch bootstrap first." }
& $Python (Join-Path $root "tools/check_native_hooks.py") --aliases (Join-Path $build "native-switch/disc_hook_aliases.h")
if ($LASTEXITCODE -ne 0) { throw "Native disc hook audit failed." }
& $cmake -S (Join-Path $root "game") -B $build -DEOT_BUILD_NATIVE_CHECK=ON "-DEOT_NATIVE_PYTHON=$Python"
if ($LASTEXITCODE -ne 0) { throw "Native renderer check configuration failed." }
& $cmake --build $build --target eot_native_core --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "Native renderer core cross-compilation failed." }
Write-Output "PASS: native renderer core AArch64 objects compiled. Linking and rendering remain unverified."
