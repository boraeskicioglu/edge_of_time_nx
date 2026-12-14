param(
    [string]$Rexglue,
    [string]$Python = "python",
    [switch]$CompileSamples,
    [string]$DevkitPro = $env:DEVKITPRO
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $Rexglue) { $Rexglue = Join-Path $root "sources/rexglue-host/win-amd64/bin/rexglue.exe" }
if (-not (Test-Path -LiteralPath $Rexglue)) { throw "Get the official ReXGlue v0.10.0 host SDK first (docs/port-analysis.md)." }
$work = Join-Path $root "out/disc-audit"
New-Item -ItemType Directory -Force -Path $work | Out-Null
Copy-Item -LiteralPath (Join-Path $root "config/disc_default_overrides.toml") -Destination (Join-Path $work "default_overrides.toml")
Copy-Item -LiteralPath (Join-Path $root "config/disc_gamelogic_boundary.toml") -Destination (Join-Path $work "gamelogic_boundary.toml")
$manifest = @'
# Diagnostic only. No upstream renderer/game hooks are applied.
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
[IO.File]::WriteAllText((Join-Path $work "disc_manifest.toml"), $manifest, [Text.UTF8Encoding]::new($false))
Push-Location $root
try {
    & $Python (Join-Path $PSScriptRoot "dump_disc_images.py")
    if ($LASTEXITCODE -ne 0) { throw "Disc image/hash validation failed." }
    & $Rexglue codegen (Join-Path $work "disc_manifest.toml")
    if ($LASTEXITCODE -ne 0) { throw "Disc codegen failed." }
    & $Python (Join-Path $PSScriptRoot "audit_game.py")
    if ($LASTEXITCODE -ne 0) { throw "Game audit failed." }
    if ($CompileSamples) {
        if (-not $DevkitPro) { throw "Set DEVKITPRO for the sample compilation." }
        $compiler = Join-Path $DevkitPro "devkitA64/bin/aarch64-none-elf-g++.exe"
        $includes = @("-I",(Join-Path $root "sources/sa2-nx/sdk/include"),
            "-I",(Join-Path $root "sources/rexglue-host/win-amd64/include"),
            "-I",(Join-Path $DevkitPro "libnx/include"))
        $flags = @("-std=c++23","-march=armv8-a+crc+crypto","-mtune=cortex-a57","-mtp=soft",
            "-ftls-model=local-exec","-D__SWITCH__","-DNX","-D_GNU_SOURCE","-DSPDLOG_NO_TZ_OFFSET",
            "-DSPDLOG_FMT_EXTERNAL=1","-DSPDLOG_COMPILED_LIB=1","-ffp-contract=off","-fno-strict-aliasing","-fPIE","-O1",
            "-include",(Join-Path $PSScriptRoot "gcc_guest_alias.h"))
        foreach ($module in @("default","gamelogic")) {
            $dir = Join-Path $work "generated/$module"
            $source = Get-ChildItem -LiteralPath $dir -Filter "*_recomp.*.cpp" | Sort-Object Length | Select-Object -First 1
            if (-not $source) { throw "No generated sources for $module." }
            & $compiler @flags @includes "-I" $dir "-c" $source.FullName "-o" (Join-Path $work "$module-sample.o")
            if ($LASTEXITCODE -ne 0) { throw "ARM64 sample compilation failed: $module" }
        }
        & $Python (Join-Path $PSScriptRoot "check_guest_samples.py") --devkitpro $DevkitPro
        if ($LASTEXITCODE -ne 0) { throw "Guest alias verification failed." }
    }
} finally { Pop-Location }
Write-Output "Diagnostic codegen complete. Game runtime/hook compatibility is still unverified."
