param([switch]$IncludeGame, [string]$Python = "python", [string]$DevkitPro = $env:DEVKITPRO)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $DevkitPro) { throw "Set DEVKITPRO or pass -DevkitPro." }
$build = Join-Path $root "out/boot-switch"
$nro = Join-Path $build "eot_boot.nro"
if (-not (Test-Path -LiteralPath $nro)) { throw "Build the Switch game bootstrap first." }
Push-Location $root
try {
    & $Python (Join-Path $root "tools/check_game_build.py") --build $build --devkitpro $DevkitPro
    if ($LASTEXITCODE -ne 0) { throw "Game artifact validation failed." }
} finally { Pop-Location }
$name = if ($IncludeGame) { "boot-private-sdcard" } else { "boot-sdcard" }
$package = Join-Path $root "out/$name"
$folder = Join-Path $package "switch/edge-of-time-nx"
New-Item -ItemType Directory -Force -Path $folder | Out-Null
Copy-Item -LiteralPath $nro -Destination (Join-Path $folder "eot_boot.nro")
Copy-Item -LiteralPath (Join-Path $root "game/eot_boot.toml") -Destination $folder
Copy-Item -LiteralPath (Join-Path $root "docs/game-boot-test.md"),(Join-Path $root "docs/game-boot-result.md"), (Join-Path $root "docs/gpu-wait-fix.md") -Destination $package
Copy-Item -LiteralPath (Join-Path $root "LICENSE"),(Join-Path $root "THIRD_PARTY_NOTICES.md"),(Join-Path $root "source-lock.json") -Destination $package
Copy-Item -LiteralPath (Join-Path $root "out/reports/game-boot-build.json") -Destination $package
Copy-Item -LiteralPath (Join-Path $root "licenses") -Destination $package -Recurse -Force
$depLicenses = @{
    "rexglue.txt" = "sources/rexglue-sdk/LICENSE"
    "sa2-nx.txt" = "sources/sa2-nx/LICENSE"
    "ffmpeg-LGPLv2.1.txt" = "sources/rexglue-sdk/thirdparty/FFmpeg/COPYING.LGPLv2.1"
    "ffmpeg-license.md" = "sources/rexglue-sdk/thirdparty/FFmpeg/LICENSE.md"
    "libmspack.txt" = "sources/rexglue-sdk/thirdparty/libmspack/libmspack/COPYING.LIB"
    "glslang.txt" = "sources/rexglue-sdk/thirdparty/glslang/LICENSE.txt"
    "spirv-tools.txt" = "sources/rexglue-sdk/thirdparty/spirv-tools/LICENSE"
    "spirv-headers.txt" = "sources/rexglue-sdk/thirdparty/spirv-headers/LICENSE"
    "o1heap.txt" = "sources/rexglue-sdk/thirdparty/o1heap/LICENSE"
    "fmt.txt" = "sources/rexglue-sdk/thirdparty/fmt/LICENSE"
    "spdlog.txt" = "sources/rexglue-sdk/thirdparty/spdlog/LICENSE"
    "xxhash.txt" = "sources/rexglue-sdk/thirdparty/xxHash/LICENSE"
    "simde.txt" = "sources/rexglue-sdk/thirdparty/simde/COPYING"
    "tomlplusplus.txt" = "sources/rexglue-sdk/thirdparty/tomlplusplus/LICENSE"
    "aes.txt" = "sources/rexglue-sdk/thirdparty/aes_128/LICENSE"
    "des.txt" = "sources/rexglue-sdk/thirdparty/crypto/des/LICENSE"
    "utfcpp.txt" = "sources/rexglue-sdk/thirdparty/utfcpp/LICENSE"
}
foreach ($entry in $depLicenses.GetEnumerator()) {
    Copy-Item -LiteralPath (Join-Path $root $entry.Value) -Destination (Join-Path $package "licenses/$($entry.Key)")
}
if ($IncludeGame) {
    $gameRoot = Join-Path $root "assets/game_root"
    $targetRoot = Join-Path $folder "game_root"
    # Loose files work on FAT32: the full 5.2 GiB does not fit in one nxpack.
    # Only replace missing or changed local copies; avoid repeating a full SD staging copy.
    foreach ($source in Get-ChildItem -LiteralPath $gameRoot -File -Recurse) {
        $relative = [IO.Path]::GetRelativePath($gameRoot,$source.FullName)
        $target = Join-Path $targetRoot $relative
        $copy = -not (Test-Path -LiteralPath $target)
        if (-not $copy) {
            $existing = Get-Item -LiteralPath $target
            $copy = $existing.Length -ne $source.Length -or $existing.LastWriteTimeUtc -ne $source.LastWriteTimeUtc
        }
        if ($copy) {
            New-Item -ItemType Directory -Force -Path (Split-Path $target) | Out-Null
            Copy-Item -LiteralPath $source.FullName -Destination $target -Force
        }
    }
    foreach ($relative in @("Default.xex","Data/GameLogic.dll")) {
        if ((Get-FileHash -LiteralPath (Join-Path $gameRoot $relative)).Hash -ne
            (Get-FileHash -LiteralPath (Join-Path $targetRoot $relative)).Hash) { throw "Staged game hash mismatch: $relative" }
    }
    Write-Output "Private local package: $package (your game files and translated code; do not redistribute)."
} else {
    $version = (Get-Content -LiteralPath (Join-Path $root "out/reports/game-boot-build.json") -Raw | ConvertFrom-Json).version
    if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "Invalid package version." }
    $archive = Join-Path $root "out/game-boot-$version-sdcard.zip"
    Compress-Archive -Path (Join-Path $package "*") -DestinationPath $archive -Force
    Write-Output "Local bootstrap ZIP (game files separate): $archive"
}
