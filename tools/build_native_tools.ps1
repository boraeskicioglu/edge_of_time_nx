param([int]$Jobs = 4, [switch]$ValidationOnly, [switch]$ShaderUniforms,
    [string]$Python = "C:/Users/bora-/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$lock = Get-Content -LiteralPath (Join-Path $root "source-lock.json") -Raw | ConvertFrom-Json
$dependencies = @(
    @{path="sources/EdgeOfTimeRecomp"; commit=$lock.repositories[0].commit},
    @{path="sources/EdgeOfTimeRecomp/thirdparty/PKZLib"; commit=$lock.submodules.pkzlib},
    @{path="sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp"; commit=$lock.submodules.xenos_recomp}
) + @($lock.native_tool_dependencies)
foreach ($item in $dependencies) {
    $head = & git -C (Join-Path $root $item.path) rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $head.Trim() -ne $item.commit) { throw "Unreviewed native tool source: $($item.path)" }
}
$vcvars = "C:/Program Files/Microsoft Visual Studio/2022/Community/VC/Auxiliary/Build/vcvars64.bat"
if (-not (Test-Path -LiteralPath $vcvars)) { throw "VS 2022 x64 libraries are required." }
$env:PATH = (($env:PATH -split ";") | Where-Object { $_ -and $_ -notmatch 'msys2[\\/]usr[\\/]bin' }) -join ";"
& $env:ComSpec /c "`"$vcvars`" >nul && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { Set-Item -Path "env:$($Matches[1])" -Value $Matches[2] }
}
$cmake = "C:/Program Files/CMake/bin/cmake.exe"
$build = Join-Path $root "out/native-tools"
$uboOptions = @()
if ($ShaderUniforms) { $build = Join-Path $root "out/ubo-tools"; $uboOptions = @("-DEOT_SHADER_UBO_ADAPTER=ON", "-DEOT_SHADER_PYTHON=$Python") }
& $cmake -S (Join-Path $root "native-tools") -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER="C:/Program Files/LLVM/bin/clang.exe" -DCMAKE_CXX_COMPILER="C:/Program Files/LLVM/bin/clang++.exe" @uboOptions
if ($LASTEXITCODE -ne 0) { throw "Native host tools configuration failed." }
$targets = @("eot_shader_blob_check")
if (-not $ValidationOnly) { $targets += @("pkztool","XenosRecomp") }
& $cmake --build $build --target @targets --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "Native host tools build failed." }
Write-Output "Native host tools ready: $($targets -join ", ") in $build."
