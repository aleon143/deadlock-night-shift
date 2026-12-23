# Sets up the live win probability on a Windows PC. Safe to run again: it only adds what is missing.
# In PowerShell:
#   irm https://raw.githubusercontent.com/aleon143/deadlock-night-shift/research/live-intelligence/live-intelligence/windows/setup.ps1 | iex
# or, in a copy of the project: windows\setup.cmd
# Plain ASCII on purpose: Windows PowerShell 5 reads files without a mark as ANSI.
& {
    param([string]$Here)
    $ErrorActionPreference = 'Stop'

    function Say([string]$text) { Write-Host "[setup] $text" }

    function Run([string]$what, [scriptblock]$command) {
        & $command
        if ($LASTEXITCODE -ne 0) { throw "$what failed (code $LASTEXITCODE)" }
    }

    function Need([string]$program, [string]$package) {
        if (Get-Command $program -ErrorAction SilentlyContinue) { Say "$program is here"; return }
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            throw "$program is missing, and so is winget to install it. Install $program by hand, then run this again"
        }
        Say "installing $program"
        winget install --id $package -e --accept-source-agreements --accept-package-agreements | Out-Host
        # The new program is on the path of new windows only: read the path again.
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
            [Environment]::GetEnvironmentVariable('Path', 'User')
        if (-not (Get-Command $program -ErrorAction SilentlyContinue)) {
            throw "$program was installed but is not found yet. Open a new PowerShell window and run this again"
        }
    }

    Need 'git' 'Git.Git'
    Need 'uv' 'astral-sh.uv'

    $runtime = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue
    if ($runtime -and $runtime.Installed -eq 1) { Say 'the Visual C++ runtime is here' }
    elseif (Get-Command winget -ErrorAction SilentlyContinue) {
        Say 'installing the Visual C++ runtime (Windows may ask for permission)'
        winget install --id 'Microsoft.VCRedist.2015+.x64' -e --accept-source-agreements --accept-package-agreements | Out-Host
    }
    else { Say 'WARNING: install the Visual C++ runtime: https://aka.ms/vs/17/release/vc_redist.x64.exe' }

    if ($Here) { $project = Split-Path $Here -Parent }
    else {
        $clone = Join-Path $HOME 'deadlock-night-shift'
        $project = Join-Path $clone 'live-intelligence'
        if (Test-Path (Join-Path $clone '.git')) {
            Say "updating $clone"
            Run 'the update' { git -C $clone pull --ff-only }
        }
        else {
            Say "downloading to $clone"
            Run 'the download' { git clone --branch research/live-intelligence https://github.com/aleon143/deadlock-night-shift.git $clone }
        }
    }

    Say 'installing the Python packages (a few minutes the first time)'
    Run 'the installation' { uv sync --locked --project $project }

    $model = Join-Path $project 'models\v6\manifest.json'
    if (-not (Test-Path $model)) {
        foreach ($place in 'Downloads', 'Desktop') {
            $copy = Join-Path $HOME "$place\v6\manifest.json"
            if (Test-Path $copy) {
                New-Item -ItemType Directory -Force (Split-Path $model -Parent) | Out-Null
                Copy-Item $copy $model
                Say "model copied from $copy"
                break
            }
        }
    }

    & (Join-Path $project 'windows\start.ps1') -Prepare

    Write-Host ''
    if (Test-Path $model) { Say "READY. Start OBS and its virtual camera, then open $project\windows\start.cmd" }
    else {
        Say 'NOT READY: the model is missing. Copy the folder "v6" from the Mac (live-intelligence\models\v6)'
        Say "into Downloads and run this again, or put it here: $project\models\v6"
    }
} $PSScriptRoot
