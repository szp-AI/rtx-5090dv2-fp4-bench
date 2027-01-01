[CmdletBinding()]
param([Parameter(Mandatory=$true)][long]$FirstSecond,
      [Parameter(Mandatory=$true)][long]$FinalSecond,
      [Parameter(Mandatory=$true)][string]$OutputPath)
$ErrorActionPreference='Stop'
# Only OldTime and NewTime on clock-change events within the PRL transcript.
if($FirstSecond -le 0 -or $FinalSecond -le $FirstSecond -or ($FinalSecond-$FirstSecond) -ge 14*86400){throw 'numeric study interval'}
$startTime=[DateTimeOffset]::FromUnixTimeSeconds($FirstSecond).UtcDateTime
$stopTime=[DateTimeOffset]::FromUnixTimeSeconds($FinalSecond).UtcDateTime
# Preserve UTC explicitly. The hashtable path can round-trip DateTime through an unzoned string.
$culture=[Globalization.CultureInfo]::InvariantCulture
$from=$startTime.ToString("yyyy-MM-dd'T'HH:mm:ss.000'Z'",$culture)
$to=$stopTime.ToString("yyyy-MM-dd'T'HH:mm:ss.000'Z'",$culture)
$xpath="*[System[Provider[@Name='Microsoft-Windows-Kernel-General'] and EventID=1 and TimeCreated[@SystemTime>='$from' and @SystemTime<='$to']]]"
$times=[System.Diagnostics.Eventing.Reader.EventLogPropertySelector]::new([string[]]@('Event/EventData/Data[@Name="OldTime"]','Event/EventData/Data[@Name="NewTime"]'))
try {
 $jumps=@(Get-WinEvent -LogName 'System' -FilterXPath $xpath -Oldest -ErrorAction Stop | ForEach-Object {
   try{
    $tp=$_.GetPropertyValues($times)
    if($tp.Count -ne 2 -or $tp[0] -isnot [DateTime] -or $tp[1] -isnot [DateTime]){throw 'clock types'}
    $before=$tp[0].ToUniversalTime().Ticks-[DateTime]::UnixEpoch.Ticks
    $after=$tp[1].ToUniversalTime().Ticks-[DateTime]::UnixEpoch.Ticks
    $base=$FirstSecond*10000000L
    [pscustomobject]@{old=($before-$base);new=($after-$base)}
   } finally {$_.Dispose()}
 })
} catch {
 if($_.FullyQualifiedErrorId -ne 'NoMatchingEventsFound,Microsoft.PowerShell.Commands.GetWinEventCommand'){throw}
 $jumps=@()
} finally {$times.Dispose()}

$data=[ordered]@{unit=10000000;duration=($FinalSecond-$FirstSecond);events=$jumps}
if([long](($stopTime-$startTime).TotalSeconds) -ne $data.duration){throw 'window size'}
$text=($data | ConvertTo-Json -Depth 5 -Compress)
$bytes=[Text.Encoding]::ASCII.GetBytes($text)
$fd=[IO.File]::Open($OutputPath,[IO.FileMode]::CreateNew)
try { $fd.Write($bytes,0,$bytes.Length) } finally {$fd.Dispose()}
Write-Output ('Wall time event pairs only '+$jumps.Count)
