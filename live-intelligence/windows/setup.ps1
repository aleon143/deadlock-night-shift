# Sets up the live win probability on a Windows PC. Safe to run again: it only adds what is missing.
#   In the unpacked ZIP: 1-setup.cmd
#   Without it, in PowerShell:
#   irm https://raw.githubusercontent.com/aleon143/deadlock-night-shift/research/live-intelligence/live-intelligence/windows/setup.ps1 | iex
# The same by hand: docs/use/windows-manual-setup.md
# Plain ASCII on purpose: Windows PowerShell 5 reads files without a mark as ANSI.
& {
    param([string]$Here)
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'   # the progress bar makes downloads many times slower
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

    function Say([string]$text) { Write-Host "[setup] $text" }

    # uv installs Python and the packages, for this project only.
    if (Get-Command uv -ErrorAction SilentlyContinue) { Say 'uv is here' }
    elseif (Get-Command winget -ErrorAction SilentlyContinue) {
        Say 'installing uv'
        winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements | Out-Host
        # A new program is on the path of new windows only: read the path again.
        $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
            [Environment]::GetEnvironmentVariable('Path', 'User')
    }
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw 'uv is missing: install it from https://docs.astral.sh/uv/, open a new window and run this again'
    }

    $runtime = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue
    if ($runtime -and $runtime.Installed -eq 1 -and $runtime.Minor -ge 40) { Say 'a current Visual C++ runtime is here' }
    elseif (Get-Command winget -ErrorAction SilentlyContinue) {
        Say 'installing the Visual C++ runtime (Windows may ask for permission)'
        winget install --id 'Microsoft.VCRedist.2015+.x64' -e --accept-source-agreements --accept-package-agreements | Out-Host
    }
    else { Say 'WARNING: install the Visual C++ runtime: https://aka.ms/vs/17/release/vc_redist.x64.exe' }

    if ($Here) { $project = Split-Path $Here -Parent }
    else {
        # Run from the web: the newest code goes to the user folder. Models and data there stay.
        $project = Join-Path $HOME 'night-shift-live'
        $temp = Join-Path $env:TEMP "night-shift-live-$PID"
        Say "downloading to $project"
        New-Item -ItemType Directory -Force $temp, $project | Out-Null
        Invoke-WebRequest -UseBasicParsing -OutFile "$temp\code.zip" 'https://github.com/aleon143/deadlock-night-shift/archive/refs/heads/research/live-intelligence.zip'
        Expand-Archive "$temp\code.zip" $temp
        Copy-Item "$temp\deadlock-night-shift-*\live-intelligence\*" $project -Recurse -Force
        Remove-Item $temp -Recurse -Force
    }

    Say 'installing Python and its packages (a few minutes the first time)'
    uv sync --locked --no-dev --project $project
    if ($LASTEXITCODE -ne 0) { throw "the installation failed (code $LASTEXITCODE)" }

    $model = Join-Path $project 'models\v6\manifest.json'
    foreach ($place in 'Downloads', 'Desktop') {
        $copy = Join-Path $HOME "$place\v6\manifest.json"
        if (-not (Test-Path $model) -and (Test-Path $copy)) {
            New-Item -ItemType Directory -Force (Split-Path $model -Parent) | Out-Null
            Copy-Item $copy $model
            Say "model copied from $copy"
        }
    }

    # In its own process: Windows does not let a command from the web run a script file directly.
    powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $project 'windows\start.ps1') -Prepare
    if ($LASTEXITCODE -ne 0) { throw 'the current teams and matches could not be fetched' }

    # READY means that the program really loads here: packages, model and every reader.
    uv run --locked --no-dev --project $project python -m dlns_live.live --self-test
    $works = $LASTEXITCODE -eq 0

    Write-Host ''
    if ($works) { Say "READY. Start OBS and its virtual camera, then open $project\windows\start.cmd" }
    elseif (Test-Path $model) {
        Say 'NOT READY: see the line with FAIL, or the last error above. "FAIL text": install'
        Say 'https://aka.ms/vs/17/release/vc_redist.x64.exe and run this again'
    }
    else {
        Say 'NOT READY: the model is missing. Put the folder "v6" that you were given into Downloads and'
        Say "run this again, or put it here: $project\models\v6"
    }
} $PSScriptRoot
