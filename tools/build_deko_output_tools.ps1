param([int]$Jobs=4)
$ErrorActionPreference='Stop'
$vcvars='C:/Program Files/Microsoft Visual Studio/2022/Community/VC/Auxiliary/Build/vcvars64.bat'
& $env:ComSpec /c "`"$vcvars`" >nul && set" | ForEach-Object {
    if($_ -match '^([^=]+)=(.*)$'){Set-Item -Path "env:$($Matches[1])" -Value $Matches[2]}
}
$cmake='C:/Program Files/CMake/bin/cmake.exe'
& $cmake -S native-tools -B out/deko-output-tools -G Ninja -DCMAKE_BUILD_TYPE=Release '-DCMAKE_C_COMPILER=C:/Program Files/LLVM/bin/clang.exe' '-DCMAKE_CXX_COMPILER=C:/Program Files/LLVM/bin/clang++.exe' -DEOT_DEKO_OUTPUT_DUMP=ON
if($LASTEXITCODE -ne 0){throw 'deko output dump configure failed'}
& $cmake --build out/deko-output-tools --target XenosRecomp --parallel $Jobs
if($LASTEXITCODE -ne 0){throw 'deko output dump build failed'}
