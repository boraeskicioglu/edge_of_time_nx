param([string]$Image, [string]$Distro = "Ubuntu-24.04")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$lock = Get-Content -LiteralPath (Join-Path $root "source-lock.json") -Raw | ConvertFrom-Json
if (-not $Image) { $Image = $lock.mesa.docker_image }
& wsl -d $Distro -- docker image inspect $Image --format "{{.Id}}"
if ($LASTEXITCODE -ne 0) { throw "Mesa toolchain image missing. See docs/gpu-test.md for the recorded build environment." }
$normalizedRoot = $root.Replace("\","/")
$linuxPaths = & wsl -d $Distro -- wslpath -u $normalizedRoot
if ($LASTEXITCODE -ne 0 -or -not $linuxPaths) { throw "Cannot resolve workspace mount." }
$linuxRoot = ($linuxPaths | Select-Object -Last 1).Trim()
if (-not $linuxRoot.StartsWith("/mnt/")) { throw "Unexpected WSL workspace mount: $linuxRoot" }
& wsl -d $Distro -- test -f "$linuxRoot/CMakeLists.txt"
if ($LASTEXITCODE -ne 0) { throw "WSL mount does not contain this workspace." }
New-Item -ItemType Directory -Force -Path (Join-Path $root "out/logs") | Out-Null
& wsl -d $Distro -- docker run --rm --name eot-nx-mesa-build --mount "type=bind,source=$linuxRoot,target=/workspace" --workdir /workspace $Image bash tools/build_mesa_container.sh *> (Join-Path $root "out/logs/mesa-build.log")
if ($LASTEXITCODE -ne 0) {
    Get-Content -LiteralPath (Join-Path $root "out/logs/mesa-build.log") -Tail 35
    throw "Mesa build failed; complete log is in out/logs/mesa-build.log."
}
Write-Output "Ready: out/mesa/sdk/lib/libvulkan.a"
