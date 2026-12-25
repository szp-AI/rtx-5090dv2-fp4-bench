# Optional one-use fixed-frequency companion. No power or memory commands.
param([switch]$CheckOnly)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$nv=[IO.Path]::Combine([Environment]::SystemDirectory,'nvidia-smi.exe')
if ((Get-FileHash -LiteralPath $nv -Algorithm SHA256).Hash -ne 'BBF15D44BBEE88340D91159A5D8FFB71E49EACC858A77B214C789AD7ACE30BFC') { throw 'NVIDIA tool changed' }
if ((Get-AuthenticodeSignature -LiteralPath $nv).Status -ne 'Valid') {throw 'NVIDIA signature failure'}
$root=[IO.Path]::Combine($PSScriptRoot,'..','r34-signal')
function Assert-ClockWorkspace {
    if (-not [IO.Directory]::Exists($root) -or ((Get-Item -LiteralPath $root).Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw 'Signal path'}
}
function Set-R34Marker([string]$Name) {
    Assert-ClockWorkspace
    ([IO.File]::Open([IO.Path]::Combine($root,$Name),[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)).Dispose()
}
function Test-R34Marker([string]$Name) {return [IO.File]::Exists([IO.Path]::Combine($root,$Name))}
function Assert-R34Board {
    $line=@(& $nv --query-gpu=name,power.limit,temperature.gpu --format=csv,noheader,nounits)
    if ($LASTEXITCODE -ne 0 -or $line.Count -ne 1 -or $line[0] -notmatch '^NVIDIA GeForce RTX 5090 D v2, 400(\.0+)?, ([0-9]+)$') {throw 'Board or 400 W setting changed'}
    if ([int]$Matches[2] -ge 70) {throw 'Thermal stop'}
}
Assert-ClockWorkspace
Assert-R34Board
if ($CheckOnly) {Write-Host 'Check only OK';return}
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {throw 'Elevated PowerShell required'}
if ([IO.Directory]::GetFileSystemEntries($root).Length -gt 0) {throw 'Use an empty signal folder'}
$timer=[Diagnostics.Stopwatch]::StartNew()
$locked=$false
try {
    Set-R34Marker 'ready'
    Write-Host 'READY. Waiting up to 30 minutes. No change until go.'
    while (-not (Test-R34Marker 'go')) {
        if ((Test-R34Marker 'stop') -or $timer.Elapsed.TotalSeconds -gt 1800) {return}
        Start-Sleep -Milliseconds 100
    }
    if (Test-R34Marker 'stop') {return}
    if (Get-Process -Name kryptex_peakminer,peakminer,krig-miner -ErrorAction SilentlyContinue) {throw 'Miner running'}
    Assert-R34Board
    & $nv -i 0 -lgc '2700,2700'
    if ($LASTEXITCODE -ne 0) {throw 'Clock request failed'}
    $locked=$true
    $timer.Restart()
    Set-R34Marker 'active'
    while (-not (Test-R34Marker 'stop') -and $timer.Elapsed.TotalSeconds -lt 150) {
        Start-Sleep -Milliseconds 80
    }
} finally {
    if ($locked) {
        & $nv -i 0 -rgc
        if ($LASTEXITCODE -ne 0) {Set-R34Marker 'error';throw 'RESET FAILED. Run nvidia-smi -i 0 -rgc'}
        Write-Host 'Clock reset OK'
    }
    Set-R34Marker 'done'
}
