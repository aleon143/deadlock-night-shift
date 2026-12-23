# Starts the live win probability for a show and keeps it running. Ctrl-C stops it.
#   windows\start.cmd            a show
#   windows\start.cmd -Practice  a recording: kept apart from real evenings
#   windows\start.cmd -Resume    go on with the last session after everything was closed
#   windows\start.cmd -Check     only check the set-up
param(
    [switch]$Practice,
    [switch]$Resume,
    [switch]$Check,
    [switch]$Prepare,            # used by setup: only fetch the current teams and matches
    [string]$Source = 'obs'      # or device:<n>, from: uv run python -m dlns_live.live --cameras
)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$repo = Split-Path $project -Parent
Set-Location $project
# A program that setup has just installed is on the path of later sign-ins only.
$env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
    [Environment]::GetEnvironmentVariable('Path', 'User')

# The current teams and matches, from the dashboard's branch; this one's own copy is old.
$folder = Join-Path $project 'data\registry'
$registry = Join-Path $folder 'data\nightshift'
$archive = Join-Path $project 'data\registry.tar'
New-Item -ItemType Directory -Force $folder | Out-Null
git -C $repo fetch --quiet origin main
if ($LASTEXITCODE -eq 0) { git -C $repo archive -o $archive FETCH_HEAD data/nightshift }
if ($LASTEXITCODE -eq 0) { & "$env:SystemRoot\System32\tar.exe" -xf $archive -C $folder }
if ($LASTEXITCODE -eq 0) { Write-Host '[start] teams and matches are up to date' }
elseif (Test-Path (Join-Path $registry 'games.csv')) {
    Write-Host '[start] WARNING: teams and matches could not be updated; using the last ones'
}
else { throw 'teams and matches could not be downloaded: check the internet connection' }
if ($Prepare) { return }

$env:DLNS_REGISTRY_DIR = $registry
$options = @('--source', $Source)
if ($Practice) { $options += @('--db', (Join-Path $project 'data\practice.sqlite')) }
if ($Resume) { $options += '--resume' }
if ($Check) { $options += '--check' }
uv run --locked python -m dlns_live.live @options
exit $LASTEXITCODE
