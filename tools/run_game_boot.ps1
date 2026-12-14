param([int]$Seconds = 30, [switch]$UseShaderCache)
$ErrorActionPreference = "Stop"
if ($Seconds -lt 1 -or $Seconds -gt 60) { throw "Use a bounded 1-60 second test." }
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$folder = Join-Path $root "out/boot-pc"
$exe = Join-Path $folder "eot_boot.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "Build the PC bootstrap first." }
$begin = Get-Date
# Keep each run separate: a failed prelaunch must not leave old captures as evidence.
$run = Join-Path $root ("out/reports/pc-test-runs/" + $begin.ToString("yyyyMMdd-HHmmss-fff"))
New-Item -ItemType Directory -Force -Path $run | Out-Null
$environment = @{
    REX_AUDIO_MUTE = "true"
    REX_STORE_SHADERS = $UseShaderCache.IsPresent.ToString().ToLowerInvariant()
    REX_D3D12_PIPELINE_CREATION_THREADS = "2"
    EOT_BOOT_MINIMIZED = "1"
    EOT_CAPTURE_DIR = Join-Path $run "captures"
    EOT_DUMP_IMAGE = Join-Path $root "out/disc-audit/default_image.bin"
}
$previous = @{}
$process = $null
$endedByRunner = $false
$measuredCpuSeconds = $null
$measuredWorkingSetBytes = $null
try {
    foreach ($name in $environment.Keys) {
        $previous[$name] = [Environment]::GetEnvironmentVariable($name,"Process")
        [Environment]::SetEnvironmentVariable($name,$environment[$name],"Process")
    }
    $process = Start-Process -FilePath $exe -WorkingDirectory $folder -PassThru -WindowStyle Hidden
    if ($process.WaitForExit($Seconds * 1000)) {
        Write-Output ("PC boot exited: code 0x{0:X8}" -f $process.ExitCode)
    } else {
        $endedByRunner = $true
        $process.Refresh()
        $measuredCpuSeconds = $process.TotalProcessorTime.TotalSeconds
        $measuredWorkingSetBytes = $process.WorkingSet64
        Write-Output ("PC boot still running: {0} s, CPU {1:N1} s, {2:N0} MiB" -f $Seconds,
            $measuredCpuSeconds,($measuredWorkingSetBytes / 1MB))
    }
} finally {
    if ($process -and -not $process.HasExited) {
        Stop-Process -Id $process.Id -Force
        if (-not $process.WaitForExit(10000)) { throw "Test process did not terminate." }
    }
    foreach ($name in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($name,$previous[$name],"Process")
    }
}
$logs = Get-ChildItem -LiteralPath (Join-Path $folder "logs") -Filter "*.log" -Recurse -ErrorAction SilentlyContinue |
    Where-Object LastWriteTime -ge $begin.AddSeconds(-2) | Sort-Object LastWriteTime
foreach ($log in $logs) {
    Copy-Item -LiteralPath $log.FullName -Destination $run
    Write-Output $log.FullName
    Get-Content -LiteralPath $log.FullName -Tail 24
}
$receipt = [ordered]@{
    requested_seconds = $Seconds
    process_cpu_seconds = $measuredCpuSeconds
    working_set_bytes = $measuredWorkingSetBytes
    gpu_poll_yield_environment = [Environment]::GetEnvironmentVariable('REX_EOT_GPU_POLL_YIELD','Process')
    ended_by_test_runner = $endedByRunner
    clean_game_shutdown_verified = $false
    use_shader_cache = $UseShaderCache.IsPresent
    pipeline_workers = 2
    executable_sha256 = (Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant()
    captures = Join-Path $run "captures"
    run_directory = $run
}
[IO.File]::WriteAllText((Join-Path $run "run.json"),($receipt | ConvertTo-Json),[Text.UTF8Encoding]::new($false))
Write-Output "Evidence: $run"
