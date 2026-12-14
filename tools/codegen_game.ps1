param([string]$Rexglue, [string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $Rexglue) { $Rexglue = Join-Path $root "sources/rexglue-host/win-amd64/bin/rexglue.exe" }
$work = Join-Path $root "out/boot-codegen"
$destination = Join-Path $root "out/disc-audit/generated"
New-Item -ItemType Directory -Force -Path $work | Out-Null
Copy-Item -LiteralPath (Join-Path $root "config/disc_default_overrides.toml") -Destination (Join-Path $work "default_overrides.toml")
Copy-Item -LiteralPath (Join-Path $root "config/disc_gamelogic_boundary.toml") -Destination (Join-Path $work "gamelogic_boundary.toml")
$manifest = @'
[project]
name = "eot_disc_audit"
sdk_version = "0.10.0"
game_root = "../../assets/game_root"
[entrypoint]
file_path = "../../assets/game_root/Default.xex"
out_directory_path = "generated/default"
includes = ["default_overrides.toml"]
[[modules]]
guest_path = "data/gamelogic.dll"
file_path = "../../assets/game_root/Data/GameLogic.dll"
out_directory_path = "generated/gamelogic"
includes = ["gamelogic_boundary.toml"]
'@
[IO.File]::WriteAllText((Join-Path $work "disc_boot_manifest.toml"),$manifest,[Text.UTF8Encoding]::new($false))
& $Python (Join-Path $PSScriptRoot "dump_disc_images.py")
if ($LASTEXITCODE -ne 0) { throw "Disc image/hash validation failed." }
& $Rexglue codegen (Join-Path $work "disc_boot_manifest.toml")
if ($LASTEXITCODE -ne 0) { throw "Game codegen failed." }
# Compare content to avoid recompiling untouched translation units and PCHs.
$count = 0
foreach ($source in Get-ChildItem -LiteralPath (Join-Path $work "generated") -File -Recurse) {
    $relative = [IO.Path]::GetRelativePath((Join-Path $work "generated"),$source.FullName)
    $target = Join-Path $destination $relative
    if (-not (Test-Path -LiteralPath $target) -or
        (Get-FileHash -LiteralPath $source.FullName).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
        New-Item -ItemType Directory -Force -Path (Split-Path $target) | Out-Null
        Copy-Item -LiteralPath $source.FullName -Destination $target -Force
        $count++
    }
}
Write-Output "Game codegen synchronized: $count changed files. Rebuild both PC and Switch."
