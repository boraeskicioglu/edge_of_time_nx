param(
    [ValidateSet("pc","switch")][string]$Platform = "pc",
    [string]$DevkitPro = $env:DEVKITPRO,
    [int]$Jobs = 4,
    [string]$Python = "python"
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$build = Join-Path $root "out/boot-$Platform"
$cmake = "C:/Program Files/CMake/bin/cmake.exe"
if (-not (Test-Path -LiteralPath $cmake)) { $cmake = "cmake" }
$config = @("-S",(Join-Path $root "game"),"-B",$build,"-G","Ninja","-DCMAKE_BUILD_TYPE=Release")
if ($Platform -eq "pc") {
    $vcvars = "C:/Program Files/Microsoft Visual Studio/2022/Community/VC/Auxiliary/Build/vcvars64.bat"
    if (-not (Test-Path -LiteralPath $vcvars)) { throw "VS 2022 x64 libraries are required." }
    $env:PATH = (($env:PATH -split ";") | Where-Object { $_ -and $_ -notmatch 'msys2[\\/]usr[\\/]bin' }) -join ";"
    & $env:ComSpec /c "`"$vcvars`" >nul && set" | ForEach-Object {
        if ($_ -match '^([^=]+)=(.*)$') { Set-Item -Path "env:$($Matches[1])" -Value $Matches[2] }
    }
    $config += @("-DCMAKE_C_COMPILER=C:/Program Files/LLVM/bin/clang.exe",
        "-DCMAKE_CXX_COMPILER=C:/Program Files/LLVM/bin/clang++.exe")
} else {
    if (-not $DevkitPro) { throw "Set DEVKITPRO or pass -DevkitPro." }
    $devkit = (Resolve-Path -LiteralPath $DevkitPro).Path.Replace("\","/")
    $toolchain = (Join-Path $root "sources/sa2-nx/tools/switch/cmake/switch-devkitA64.cmake").Replace("\","/")
    $config += @("-DCMAKE_TOOLCHAIN_FILE=$toolchain","-DDEVKITPRO=$devkit")
}
& $Python (Join-Path $root "tools/check_gpu_wait_hook.py")
if ($LASTEXITCODE -ne 0) { throw "Disc GPU poll hook audit failed." }
& $cmake @config
if ($LASTEXITCODE -ne 0) { throw "Game bootstrap configure failed." }
& $cmake --build $build --target eot_boot --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "Game bootstrap build failed." }
if ($Platform -eq "switch") {
    & $Python (Join-Path $root "tools/check_game_build.py") --build $build --devkitpro $devkit
    if ($LASTEXITCODE -ne 0) { throw "Game bootstrap artifact checks failed." }
}
Write-Output "Built $Platform game bootstrap in $build. Menu/gameplay is unverified until a run."
