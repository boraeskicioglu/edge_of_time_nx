param([int]$Jobs = 4)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path.Replace([char]92, [char]47)
$vcvars = "C:/Program Files/Microsoft Visual Studio/2022/Community/VC/Auxiliary/Build/vcvars64.bat"
$env:PATH = (($env:PATH -split ";") | Where-Object { $_ -and $_ -notmatch 'msys2[\/]usr[\/]bin' }) -join ";"
& $env:ComSpec /c "`"$vcvars`" >nul && set" | ForEach-Object {
 if ($_ -match '^([^=]+)=(.*)$') { Set-Item -Path "env:$($Matches[1])" -Value $Matches[2] }
}
$cmake = "C:/Program Files/CMake/bin/cmake.exe"
$build = Join-Path $root "out/spirv-tools-host"
& $cmake -S (Join-Path $root "sources/sa2-nx/sdk/thirdparty/spirv-tools") -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER="C:/Program Files/LLVM/bin/clang.exe" -DCMAKE_CXX_COMPILER="C:/Program Files/LLVM/bin/clang++.exe" -DSPIRV_SKIP_TESTS=ON -DSPIRV_SKIP_EXECUTABLES=OFF "-DSPIRV-Headers_SOURCE_DIR=$root/sources/sa2-nx/sdk/thirdparty/spirv-headers" "-DPython3_EXECUTABLE=C:/Users/bora-/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe"
if ($LASTEXITCODE -ne 0) { throw "SPIR-V validation configuration failed" }
& $cmake --build $build --target spirv-val spirv-opt --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "SPIR-V validation tools build failed" }
