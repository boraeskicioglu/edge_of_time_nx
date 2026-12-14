param([int]$Jobs = 4, [string]$Python = "python", [string]$DevkitPro = $env:DEVKITPRO)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $DevkitPro) { throw "Set DEVKITPRO or pass -DevkitPro." }
$devkit = (Resolve-Path -LiteralPath $DevkitPro).Path.Replace("\","/")
$pythonExe = (Get-Command $Python -ErrorAction Stop).Source.Replace("\","/")
$cmake = "C:/Program Files/CMake/bin/cmake.exe"
if (-not (Test-Path -LiteralPath $cmake)) { $cmake = "cmake" }
$build = Join-Path $root "out/boot-switch"
$toolchain = (Join-Path $root "sources/sa2-nx/tools/switch/cmake/switch-devkitA64.cmake").Replace("\","/")
& $pythonExe (Join-Path $root "tools/check_native_hooks.py") --headless --aliases (Join-Path $build "native-switch/headless_ring_aliases.h")
if ($LASTEXITCODE -ne 0) { throw "Native disc hook audit failed." }
& $cmake -S (Join-Path $root "game") -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release `
    "-DCMAKE_TOOLCHAIN_FILE=$toolchain" "-DDEVKITPRO=$devkit" `
    -DEOT_BUILD_NATIVE_CHECK=ON -DEOT_BUILD_NATIVE_BOOT=ON "-DEOT_NATIVE_PYTHON=$pythonExe"
if ($LASTEXITCODE -ne 0) { throw "Native boot configure failed." }
& $cmake --build $build --target eot_native_boot --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "Native boot build failed." }
& $pythonExe (Join-Path $root "tools/check_native_boot.py") --build $build --devkitpro $devkit
if ($LASTEXITCODE -ne 0) { throw "Native boot artifact verification failed." }
& $pythonExe (Join-Path $root "tools/check_native_counter.py") --build $build --devkitpro $devkit
if ($LASTEXITCODE -ne 0) { throw "Native CPU counter regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_vma.py") --build $build --devkitpro $devkit
if ($LASTEXITCODE -ne 0) { throw "Native shared VMA regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_interface.py") --build $build --devkitpro $devkit
if ($LASTEXITCODE -ne 0) { throw "Native guest-interface regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_web_objects.py") --build $build --devkitpro $devkit
if ($LASTEXITCODE -ne 0) { throw "Original web-object callback regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_zcull.py") --build $build --devkitpro $devkit
if ($LASTEXITCODE -ne 0) { throw "Native scene ZCULL regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_callbacks.py") --build $build --devkitpro $devkit
if ($LASTEXITCODE -ne 0) { throw "Native GameLogic callback regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_memory.py") --build $build --devkitpro $devkit
if ($LASTEXITCODE -ne 0) { throw "Native cache retirement regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_performance.py")
if ($LASTEXITCODE -ne 0) { throw "Native capture/timing regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_uniforms.py")
if ($LASTEXITCODE -ne 0) { throw "Native vertex/pixel UBO regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_renderer_optimization.py")
if ($LASTEXITCODE -ne 0) { throw "Native renderer/FPS regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_stutter.py")
if ($LASTEXITCODE -ne 0) { throw "Native pipeline cache/present recovery regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_swap.py")
if ($LASTEXITCODE -ne 0) { throw "Native disc Swap/sampler regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_gpu_budget.py")
if ($LASTEXITCODE -ne 0) { throw "Native GPU budget regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_cpu_profile.py")
if ($LASTEXITCODE -ne 0) { throw "Native CPU profile regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_libraries.py")
if ($LASTEXITCODE -ne 0) { throw "Native graphics pipeline libraries regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_camera.py")
if ($LASTEXITCODE -ne 0) { throw "Native secondary-camera regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_pixel.py")
if ($LASTEXITCODE -ne 0) { throw "Native pixel specialization regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_boot_progress.py")
if ($LASTEXITCODE -ne 0) { throw "Native startup progress regression failed." }
& $pythonExe (Join-Path $root "tools/check_native_postprocess.py")
if ($LASTEXITCODE -ne 0) { throw "Native postprocess specialization regression failed." }
Write-Output "Built experimental native boot. Device/menu/image correctness/30 FPS require Switch Lite verification."
