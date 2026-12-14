param()
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$packageBase = "out/gpu-probe-sdcard"
$package = Join-Path $root "$packageBase/switch/edge-of-time-nx"
if (Test-Path -LiteralPath (Join-Path $package "game_root")) { throw "Unexpected game files in GPU probe output." }
New-Item -ItemType Directory -Force -Path $package | Out-Null
foreach ($name in @("eot-nx-probe.nro","eot-nx-gpu-probe.nro")) {
    $source = Join-Path $root "out/nx/$name"
    if (-not (Test-Path -LiteralPath $source)) { throw "Build the diagnostic NRO first: $name" }
    Copy-Item -LiteralPath $source -Destination $package
}
foreach ($name in @("LICENSE","THIRD_PARTY_NOTICES.md","source-lock.json")) {
    Copy-Item -LiteralPath (Join-Path $root $name) -Destination $package
}
Copy-Item -LiteralPath (Join-Path $root "licenses") -Destination $package -Recurse -Force
Copy-Item -LiteralPath (Join-Path $root "docs/gpu-test.md") -Destination (Join-Path $package "GPU-TEST.md")
Copy-Item -LiteralPath (Join-Path $root "docs/gpu-result.md") -Destination (Join-Path $package "gpu-result.md")
$patches = Join-Path $package "patches"
New-Item -ItemType Directory -Force -Path $patches | Out-Null
foreach ($patch in @("patches/plume-horizon.patch","patches/volk-horizon.patch",
                    "sources/nfsmw-nx/mesa/mesa-switch-nfsmw.patch")) {
    Copy-Item -LiteralPath (Join-Path $root $patch) -Destination $patches
}
$forbidden = Get-ChildItem -LiteralPath $package -File -Recurse | Where-Object {
    $_.Extension -in @(".iso",".xex",".dll",".pkz",".pak",".nxpack",".nxidx")
}
if ($forbidden) { throw "Unexpected game-derived file in GPU diagnostic package." }
Compress-Archive -LiteralPath (Join-Path $root "$packageBase/switch") -DestinationPath (Join-Path $root "$packageBase.zip") -Force
Write-Output "Ready: $packageBase.zip (no game files; copy switch folder to SD)"
