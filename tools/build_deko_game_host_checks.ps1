$ErrorActionPreference='Stop'
$env:PATH='F:/msys2/mingw64/bin;'+$env:PATH
$compiler='F:/msys2/mingw64/bin/g++.exe'
$pairs=@(
 @('deko_lazy_glsl_test.cpp','lazy_test.exe'),
 @('deko_record_writer_test.cpp','record_writer_test.exe'),
 @('deko_constant_file_test.cpp','constant_file_test.exe'),
 @('deko_shared_abi_test.cpp','shared_abi_test.exe'),
 @('deko_gpu_policy_test.cpp','gpu_policy_test.exe')
)
$receipt=@{sources=@{};artifacts=@{};compiler=(Get-FileHash -LiteralPath $compiler).Hash.ToLowerInvariant()}
foreach($pair in $pairs){
 & $compiler -std=c++20 -O2 -Wall -Wextra -Werror -Inative/deko3d "tools/$($pair[0])" -o "out/deko-archive-tools/$($pair[1])"
 if($LASTEXITCODE -ne 0){throw "Host check build failed: $($pair[0])"}
 $path="out/deko-archive-tools/$($pair[1])"
 & $path
 if($LASTEXITCODE -ne 0){throw "Host check failed: $path"}
 $receipt.artifacts[$path]=(Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()
 $receipt.sources["tools/$($pair[0])"]=(Get-FileHash -LiteralPath "tools/$($pair[0])").Hash.ToLowerInvariant()
}
& $compiler -std=c++20 -O2 -Wall -Wextra -Werror -Inative/deko3d native/deko3d/shader_archive.cpp tools/deko_shader_archive_check.cpp -lz -o out/deko-archive-tools/check.exe
if($LASTEXITCODE -ne 0){throw 'C++ archive checker build failed'}
$receipt.artifacts['out/deko-archive-tools/check.exe']=(Get-FileHash -LiteralPath out/deko-archive-tools/check.exe).Hash.ToLowerInvariant()
& $compiler -std=c++20 -O2 -Wall -Wextra -Werror -Inative/deko3d native/deko3d/shader_archive.cpp tools/deko_specialization_archive_test.cpp -lz -o out/deko-archive-tools/specialization_test.exe
if($LASTEXITCODE -ne 0){throw 'C++ specialization checker build failed'}
$receipt.artifacts['out/deko-archive-tools/specialization_test.exe']=(Get-FileHash -LiteralPath out/deko-archive-tools/specialization_test.exe).Hash.ToLowerInvariant()
& $compiler -std=c++20 -O2 -Wall -Wextra -Werror -Inative/deko3d native/deko3d/shader_archive.cpp tools/deko_overlay_test.cpp -lz -o out/deko-archive-tools/overlay_test.exe
if($LASTEXITCODE -ne 0){throw 'C++ overlay checker build failed'}
$receipt.artifacts['out/deko-archive-tools/overlay_test.exe']=(Get-FileHash -LiteralPath out/deko-archive-tools/overlay_test.exe).Hash.ToLowerInvariant()
& 'C:/Program Files/LLVM/bin/clang++.exe' -std=c++23 -O2 -DNOMINMAX -Inative -Isources/research/sa2-deko/app/thirdparty/plume tools/native_pixel_test.cpp native/pixel_specialization.cpp -o out/deko-archive-tools/pixel_format_test.exe
if($LASTEXITCODE -ne 0){throw 'Pixel format checker build failed'}
& out/deko-archive-tools/pixel_format_test.exe out/reports/native-uniforms-0.4.15/bdf5858ac248e242-3.spv
if($LASTEXITCODE -ne 0){throw 'Pixel format checker failed'}
$receipt.artifacts['out/deko-archive-tools/pixel_format_test.exe']=(Get-FileHash -LiteralPath out/deko-archive-tools/pixel_format_test.exe).Hash.ToLowerInvariant()
foreach($path in @('tools/deko_overlay_test.cpp','native/deko3d/early_depth.h','native/deko3d/stage_binding.h','tools/native_pixel_test.cpp','native/pixel_specialization.cpp','native/pixel_specialization.h')){
 $receipt.sources[$path]=(Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()
}
foreach($path in @('native/deko3d/lazy_glsl.h','native/deko3d/pso_record_writer.h','native/deko3d/constant_file.h','native/deko3d/shared_abi.h','native/deko3d/shader_archive.h','native/deko3d/shader_archive.cpp','tools/deko_shader_archive_check.cpp','tools/deko_specialization_archive_test.cpp','native/deko3d/shader_specialization.h')){
 $receipt.sources[$path]=(Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()
}
$receipt | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath out/deko-archive-tools/game-host-checks.json -Encoding utf8
