# Starts the live win probability for a show and keeps it running. Ctrl-C stops it.
#   start.cmd            a show
#   start.cmd -Practice  a recording: kept apart from real evenings
#   start.cmd -Resume    go on with the last session after everything was closed
#   start.cmd -Check     only check the set-up
param(
    [switch]$Practice,
    [switch]$Resume,
    [switch]$Check,
    [switch]$Prepare,            # used by setup: only fetch the current teams and matches
    [string]$Source = 'obs'      # or device:<n>, from: uv run python -m dlns_live.live --cameras
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$project = Split-Path $PSScriptRoot -Parent
Set-Location $project
# A program that setup has just installed is on the path of later sign-ins only.
$env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
    [Environment]::GetEnvironmentVariable('Path', 'User')

# The current teams and matches, from the dashboard's public registry. All files or none.
$registry = Join-Path $project 'data\registry'
$new = Join-Path $project 'data\registry-new'
New-Item -ItemType Directory -Force $registry, $new | Out-Null
try {
    foreach ($name in 'games', 'series', 'teams', 'team_aliases', 'patches') {
        Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 -OutFile "$new\$name.csv" "https://raw.githubusercontent.com/aleon143/deadlock-night-shift/main/data/nightshift/$name.csv"
    }
    if (-not ((Get-Content "$new\games.csv" -TotalCount 1) -match 'match_id')) { throw 'not a list of matches' }
    Copy-Item "$new\*.csv" $registry -Force
    Write-Host '[start] teams and matches are up to date'
}
catch {
    if (-not (Test-Path "$registry\games.csv")) { throw "teams and matches could not be downloaded: $_" }
    Write-Host "[start] WARNING: teams and matches could not be updated, using the last ones ($_)"
}
if ($Prepare) { return }

$env:DLNS_REGISTRY_DIR = $registry
$options = @('--source', $Source)
if ($Practice) { $options += @('--db', (Join-Path $project 'data\practice.sqlite')) }
if ($Resume) { $options += '--resume' }
if ($Check) { $options += '--check' }
uv run --locked --no-dev python -m dlns_live.live @options
exit $LASTEXITCODE
