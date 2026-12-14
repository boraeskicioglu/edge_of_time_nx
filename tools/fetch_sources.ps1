param([switch]$HostSdk, [switch]$RuntimeSdk, [switch]$NativeTools, [string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$lock = Get-Content -LiteralPath (Join-Path $root "source-lock.json") -Raw | ConvertFrom-Json
New-Item -ItemType Directory -Force -Path (Join-Path $root "sources") | Out-Null
function InvokeGitChecked([string[]]$Arguments) {
    & git @Arguments
    if ($LASTEXITCODE -ne 0) { throw "git failed: $Arguments" }
}
foreach ($repo in $lock.repositories) {
    $path = Join-Path $root $repo.path
    if (-not (Test-Path -LiteralPath $path)) {
        InvokeGitChecked -Arguments @("clone","--filter=blob:none","--no-checkout",$repo.url,$path)
        InvokeGitChecked -Arguments @("-C",$path,"fetch","--depth","1","origin",$repo.commit)
        InvokeGitChecked -Arguments @("-C",$path,"checkout","--detach",$repo.commit)
    } else {
        $head = & git -C $path rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $head.Trim() -ne $repo.commit) {
            throw "Existing checkout is not the locked revision: $path. No files were reset."
        }
    }
}
$upstream = Join-Path $root "sources/EdgeOfTimeRecomp"
InvokeGitChecked -Arguments @("-C",$upstream,"submodule","update","--init","thirdparty/plume","thirdparty/XenosRecomp")
$plume = Join-Path $upstream "thirdparty/plume"
InvokeGitChecked -Arguments @("-C",$plume,"submodule","update","--init","contrib/volk","contrib/Vulkan-Headers","contrib/VulkanMemoryAllocator")
foreach ($item in @(
    @{repo=$plume; file="patches/plume-horizon.patch"},
    @{repo=(Join-Path $root "sources/volk-switch"); file="patches/volk-horizon.patch"},
    @{repo=(Join-Path $root "sources/mesa-switch"); file="sources/nfsmw-nx/mesa/mesa-switch-nfsmw.patch"}
)) {
    $patch = Join-Path $root $item.file
    & git -C $item.repo apply --reverse --check $patch 2>$null
    if ($LASTEXITCODE -ne 0) {
        InvokeGitChecked -Arguments @("-C",$item.repo,"apply","--check",$patch)
        InvokeGitChecked -Arguments @("-C",$item.repo,"apply",$patch)
    }
}
if ($HostSdk) {
    $sdk = Join-Path $root "sources/rexglue-host"
    if (-not (Test-Path -LiteralPath (Join-Path $sdk "win-amd64/bin/rexglue.exe"))) {
        $archive = Join-Path $root "out/rexglue-sdk-0.10.0-win-amd64.zip"
        New-Item -ItemType Directory -Force -Path (Join-Path $root "out") | Out-Null
        Invoke-WebRequest -Uri $lock.host_sdk.url -OutFile $archive
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $lock.host_sdk.sha256) {
            throw "Official host SDK checksum mismatch."
        }
        Expand-Archive -LiteralPath $archive -DestinationPath $sdk
    }
}
Write-Output "Locked source checkouts and Horizon patches are ready."

if ($RuntimeSdk) {
    $sdkSource = Join-Path $root "sources/rexglue-sdk"
    InvokeGitChecked -Arguments @("-C",$sdkSource,"submodule","update","--init","--recursive","--depth","1")
    & $Python (Join-Path $root "sources/sa2-nx/tools/fetch_thirdparty.py") --source $sdkSource
    if ($LASTEXITCODE -ne 0) { throw "Runtime dependency preparation failed." }
}

if ($NativeTools) {
    InvokeGitChecked -Arguments @("-C",$upstream,"submodule","update","--init","--recursive","thirdparty/PKZLib","thirdparty/XenosRecomp")
    foreach ($item in $lock.native_tool_dependencies) {
        $dependency = Join-Path $root $item.path
        $head = & git -C $dependency rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $head.Trim() -ne $item.commit) { throw "Native dependency revision differs: $dependency" }
    }
}
