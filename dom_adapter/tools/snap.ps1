# Snapshot the current state of a game folder into corpus/snaps/<game>/<label>/
# Usage (from repo root):  .\tools\snap.ps1 <label> [-Game van3] [-SaveRoot <dir>]
# Example:                 .\tools\snap.ps1 t08_00_base
# For the GUI diff game:   .\tools\snap.ps1 t23_01_storm -Game ea_diff_game -SaveRoot "$env:APPDATA\Dominions6\savedgames"
param(
    [Parameter(Mandatory = $true)][string]$Label,
    [string]$Game = "van3",
    [string]$SaveRoot = "$PSScriptRoot\..\corpus\vanilla_save"
)
$src = Join-Path $SaveRoot $Game
if (-not (Test-Path $src)) { Write-Error "no game folder $src (check -Game and -SaveRoot)"; exit 1 }
$root = Join-Path "$PSScriptRoot\..\corpus\snaps" $Game
$dst = Join-Path $root $Label
if (Test-Path $dst) { Write-Error "snapshot $dst already exists"; exit 1 }
# the newest earlier snapshot, to notice a snapshot that changed nothing (ea_diff_game t23: eight identical folders
# were taken from a stale folder because -SaveRoot pointed at the wrong place)
$prev = if (Test-Path $root) { Get-ChildItem $root -Directory | Sort-Object CreationTime | Select-Object -Last 1 } else { $null }
New-Item -ItemType Directory -Force -Path $dst | Out-Null
# copy everything except the large .d6m map images (the .map text files are kept)
Get-ChildItem $src -File | Where-Object { $_.Extension -ne ".d6m" } | Copy-Item -Destination $dst
$n = (Get-ChildItem $dst -File).Count
# the turn number is the i32 at offset 14 of a .trn / .2h header
$turns = Get-ChildItem $dst -Filter *.trn | ForEach-Object {
    $b = [System.IO.File]::ReadAllBytes($_.FullName); "{0} t{1}" -f $_.BaseName, [BitConverter]::ToInt32($b, 14) }
Write-Host "snapshot $Label : $n files <- $((Resolve-Path $src).Path)"
Write-Host "  turn files: $($turns -join ', ')"
$orders = Get-ChildItem $dst -Filter *.2h
foreach ($f in $orders) {
    $b = [System.IO.File]::ReadAllBytes($f.FullName)
    Write-Host ("  {0}: turn {1}, saved {2}" -f $f.Name, [BitConverter]::ToInt32($b, 14), $f.LastWriteTime.ToString("HH:mm:ss"))
}
if ($prev -and $orders) {
    $same = $true
    foreach ($f in $orders) {
        $p = Join-Path $prev.FullName $f.Name
        if (-not (Test-Path $p) -or (Get-FileHash $p).Hash -ne (Get-FileHash $f.FullName).Hash) { $same = $false }
    }
    if ($same) { Write-Warning "every .2h equals the previous snapshot's ($($prev.Name)): nothing changed, or this is the wrong folder" }
}
