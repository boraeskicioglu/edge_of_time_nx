param(
    [int]$Jobs=4,
    [switch]$RebuildTools,
    [string]$Python="C:/Users/bora-/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe",
    [string]$DevkitPro="F:/msys2/opt/devkitpro"
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$cmake='C:/Program Files/CMake/bin/cmake.exe'
$lock=Get-Content -Raw -Encoding utf8 (Join-Path $root 'config/deko3d-sources.json') | ConvertFrom-Json
foreach($part in @($lock.sa2,$lock.nfsmw,$lock.spirv_cross,$lock.renut)) {
    $checkout=Join-Path $root $part.path
    $actual=& git -C $checkout rev-parse HEAD
    if($LASTEXITCODE -ne 0 -or $actual.Trim() -ne $part.commit) { throw "Missing or changed locked source: $checkout" }
    & git -C $checkout diff --quiet HEAD
    if($LASTEXITCODE -ne 0) { throw "Modified reference checkout: $checkout" }
}
$env:PATH='F:/msys2/mingw64/bin;'+$env:PATH
$env:UAM_BANJO_FLAGS=[string]$lock.uam_banjo_flags
Push-Location $root
try {
    $toolReceipt=Join-Path $root 'out/deko-tools/tools-receipt.json'
    $reuseTools=$false
    if(!$RebuildTools -and (Test-Path -LiteralPath $toolReceipt)) {
        $receipt=Get-Content -Raw -Encoding utf8 $toolReceipt | ConvertFrom-Json
        $reuseTools=$receipt.sa2 -eq $lock.sa2.commit -and $receipt.spirv_cross -eq $lock.spirv_cross.commit
        foreach($tool in @($receipt.uam,$receipt.cross)) {
            if(!(Test-Path -LiteralPath $tool.path) -or (Get-FileHash -LiteralPath $tool.path).Hash.ToLowerInvariant() -ne $tool.sha256) {$reuseTools=$false}
        }
    }
    if(!$reuseTools) {
    & $cmake -S sources/research/sa2-deko/app/thirdparty/uam -B out/deko-tools/uam -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=F:/msys2/mingw64/bin/gcc.exe -DCMAKE_CXX_COMPILER=F:/msys2/mingw64/bin/g++.exe
    if($LASTEXITCODE -ne 0) {throw 'Host UAM configure failed'}
    & $cmake --build out/deko-tools/uam --target uam_tool -j $Jobs
    if($LASTEXITCODE -ne 0) {throw 'Host UAM build failed'}
    & $cmake -S sources/research/spirv-cross-deko -B out/deko-tools/spirv-cross -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=F:/msys2/mingw64/bin/gcc.exe -DCMAKE_CXX_COMPILER=F:/msys2/mingw64/bin/g++.exe -DSPIRV_CROSS_ENABLE_TESTS=OFF -DSPIRV_CROSS_ENABLE_C_API=OFF
    if($LASTEXITCODE -ne 0) {throw 'SPIRV-Cross configure failed'}
    & $cmake --build out/deko-tools/spirv-cross --target spirv-cross -j $Jobs
    if($LASTEXITCODE -ne 0) {throw 'SPIRV-Cross build failed'}
    $toolData=@{sa2=$lock.sa2.commit;spirv_cross=$lock.spirv_cross.commit}
    foreach($entry in @(@('uam','out/deko-tools/uam/uam.exe'),@('cross','out/deko-tools/spirv-cross/spirv-cross.exe'))) {
        $toolData[$entry[0]]=@{path=$entry[1];sha256=(Get-FileHash -LiteralPath $entry[1]).Hash.ToLowerInvariant()}
    }
    $toolData | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 $toolReceipt
    } else { Write-Output 'Using fingerprint-verified host tools; no relink while the corpus checker is running.' }
    & $Python tools/check_deko_shader_library.py --input out/reports/native-uniforms-0.4.15 out/reports/native-gpu-research-037/hlsl --output out/deko-smoke --jobs $Jobs
    if($LASTEXITCODE -ne 0) {throw 'Real shader smoke check failed'}
    & $Python tools/prepare_deko_validation.py
    if($LASTEXITCODE -ne 0) {throw 'Private validation shader preparation failed'}
    & $Python tools/prepare_deko_host_shaders.py
    if($LASTEXITCODE -ne 0) {throw 'Host helper shader conversion failed'}
    & F:/msys2/mingw64/bin/g++.exe -std=c++17 -O2 -Isources/research/sa2-deko/app/thirdparty/uam -Iout/deko-validation-input tools/deko_validation_host_test.cpp out/deko-tools/uam/libuamlib.a -lpthread -o out/deko-tools/deko_validation_host_test.exe
    if($LASTEXITCODE -ne 0) {throw 'Resident UAM comparison build failed'}
    & out/deko-tools/deko_validation_host_test.exe
    if($LASTEXITCODE -ne 0) {throw 'Resident UAM comparison failed'}
    & F:/msys2/mingw64/bin/g++.exe -std=c++17 -O2 -Inative/deko3d tools/deko_shared_abi_test.cpp -o out/deko-tools/deko_shared_abi_test.exe
    if($LASTEXITCODE -ne 0) {throw 'Shared ABI test build failed'}
    & out/deko-tools/deko_shared_abi_test.exe
    if($LASTEXITCODE -ne 0) {throw 'Shared ABI validation failed'}
    & $cmake -S native/deko3d -B out/deko-switch -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$root/cmake/switch.cmake" "-DDEVKITPRO=$DevkitPro" -DCMAKE_BUILD_TYPE=Release "-DPython3_EXECUTABLE=$Python"
    if($LASTEXITCODE -ne 0) {throw 'Switch deko3d configure failed'}
    & $cmake --build out/deko-switch --target eot_deko_validation_nro -j $Jobs
    if($LASTEXITCODE -ne 0) {throw 'Switch deko3d build failed'}
    & $cmake -S native/deko3d/vulkan -B out/deko-nvk -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$root/cmake/switch.cmake" "-DDEVKITPRO=$DevkitPro" -DCMAKE_BUILD_TYPE=Release
    if($LASTEXITCODE -ne 0) {throw 'Matched NVK configure failed'}
    & $cmake --build out/deko-nvk --target eot_nvk_validation_nro -j $Jobs
    if($LASTEXITCODE -ne 0) {throw 'Matched NVK build failed'}
} finally {Pop-Location}
