param([switch]$IncludeExecutables)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$packageBase = if ($IncludeExecutables) { "out/probe-private-sdcard" } else { "out/probe-sdcard" }
$package = Join-Path $root "$packageBase/switch/edge-of-time-nx"
New-Item -ItemType Directory -Force -Path $package | Out-Null
Copy-Item -LiteralPath (Join-Path $root "out/nx/eot-nx-probe.nro") -Destination $package
Copy-Item -LiteralPath (Join-Path $root "LICENSE") -Destination $package
Copy-Item -LiteralPath (Join-Path $root "THIRD_PARTY_NOTICES.md") -Destination $package
New-Item -ItemType Directory -Force -Path (Join-Path $package "licenses") | Out-Null
Copy-Item -LiteralPath (Join-Path $root "licenses/libnx.txt") -Destination (Join-Path $package "licenses")
Copy-Item -LiteralPath (Join-Path $root "docs/device-test.md") -Destination (Join-Path $package "DEVICE-TEST.md")
if ($IncludeExecutables) {
    $data = Join-Path $package "game_root/Data"
    New-Item -ItemType Directory -Force -Path $data | Out-Null
    Copy-Item -LiteralPath (Join-Path $root "assets/game_root/Default.xex") -Destination (Join-Path $package "game_root/default.xex")
    Copy-Item -LiteralPath (Join-Path $root "assets/game_root/Data/GameLogic.dll") -Destination $data
    Write-Output "Local-only package includes your two executables; do not redistribute."
} elseif (Test-Path -LiteralPath (Join-Path $package "game_root")) {
    throw "Unexpected local assets in public probe folder. Use a fresh output folder."
}
Compress-Archive -LiteralPath (Join-Path $root "$packageBase/switch") -DestinationPath (Join-Path $root "$packageBase.zip") -Force
Write-Output "Ready: $packageBase.zip (copy its switch folder to SD)"
