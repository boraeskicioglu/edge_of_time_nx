param([int]$Jobs=4,[string]$Python='C:/Users/bora-/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe',[string]$DevkitPro='F:/msys2/opt/devkitpro',[switch]$Ultimate)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path.Replace('\','/')
$cmake='C:/Program Files/CMake/bin/cmake.exe'
$env:PATH='F:/msys2/mingw64/bin;'+$env:PATH
if (!(Test-Path -LiteralPath "$root/out/deko-texture-overlay-v3/report.json")) {
    & $Python "$root/tools/build_deko_texture_overlay.py"
    if ($LASTEXITCODE -ne 0) {throw 'deko scene texture shader build failed'}
}
if (!(Test-Path -LiteralPath "$root/out/deko-query-overlay-v3/report.json")) {
    & $Python "$root/tools/build_deko_query_overlay.py"
    if ($LASTEXITCODE -ne 0) {throw 'deko view-size shader build failed'}
}
if ($Ultimate -and !(Test-Path -LiteralPath "$root/out/deko-spec-v4/report.json")) {
    & $Python "$root/tools/build_deko_spec_v4.py"
    if ($LASTEXITCODE -ne 0) {throw 'deko v4 specialization build failed'}
}
$build="$root/out/boot-switch"
$platform="$root/sources/sa2-nx"
$ultimateBase=""
$guest="$root/out/disc-audit/generated"
if ($Ultimate) {
    $ultimateBase="$root/sources/research/renut-nx-ultimate-base"
    $platform=$ultimateBase
    $build="$root/out/boot-switch-ultimate"
    if (!(Test-Path -LiteralPath "$platform/tools/switch/cmake/switch-devkitA64.cmake")) {
        throw "Ultimate Base checkout is incomplete: $platform"
    }
    $ultimateGuest="$build/ultimate-codegen"
    & $Python "$root/tools/prepare_ultimate_codegen.py" $ultimateBase $guest $ultimateGuest
    if ($LASTEXITCODE -ne 0) {throw 'Ultimate guest codegen adaptation failed'}
    $guest=$ultimateGuest
}
& $cmake -S "$root/game" -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release `
    "-DCMAKE_TOOLCHAIN_FILE=$platform/tools/switch/cmake/switch-devkitA64.cmake" "-DDEVKITPRO=$DevkitPro" `
    "-DEOT_ULTIMATE_BASE=$ultimateBase" `
    "-DEOT_GENERATED=$guest" `
    -DEOT_BUILD_NATIVE_CHECK=ON -DEOT_BUILD_NATIVE_BOOT=ON -DEOT_BUILD_NATIVE_DEKO=ON `
    "-DPYTHON_EXECUTABLE=$Python" "-DPython3_EXECUTABLE=$Python" "-DEOT_NATIVE_PYTHON=$Python"
if($LASTEXITCODE -ne 0){throw 'deko game configure failed'}
& $cmake --build $build --target eot_native_deko -j $Jobs
if($LASTEXITCODE -ne 0){throw 'deko game build failed'}
# No eot_native_boot or eot_boot build command: delivered Vulkan NROs remain references.
Write-Output 'Built deko game bring-up NRO. Run check_deko_game.py before packaging; Switch gameplay remains unverified.'
