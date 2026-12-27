# Installs the app, installs it again over the running app, and quits it.
# This replaces the installed app, so it is meant for the build machine.
param([string]$Setup)
$ErrorActionPreference = 'Stop'
$exe = "$env:LOCALAPPDATA\Programs\LaunchpadMacro\LaunchpadMacro.exe"
$layout = "$env:APPDATA\LaunchpadMacro\layout.json"
$Setup = (Resolve-Path $Setup).Path

function Running { @(Get-Process LaunchpadMacro -ErrorAction SilentlyContinue) }

function WaitFor([string]$What, [scriptblock]$Check) {
    foreach ($i in 1..120) {
        if (& $Check) { Write-Host "OK: $What"; return }
        Start-Sleep -Milliseconds 500
    }
    throw "Timed out: $What"
}

function Install {
    # -Wait would also wait for the app that the installer starts.
    $process = Start-Process $Setup '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -PassThru
    $null = $process.Handle
    if (-not $process.WaitForExit(180000)) { throw 'The installer did not finish' }
    if ($process.ExitCode) { throw "The installer failed: $($process.ExitCode)" }
}

Install
WaitFor 'the app started after installing' { (Running).Count -gt 0 }
Start-Sleep 5
$old = (Running).Id
New-Item -ItemType Directory -Force (Split-Path $layout) | Out-Null
'{"pages": [{"name": "Kept", "pads": {}}]}' | Set-Content $layout
$before = Get-FileHash $layout

Install
WaitFor 'the old app closed and the new one started' {
    $now = (Running).Id
    $now -and -not ($now | Where-Object { $_ -in $old })
}
Start-Sleep 5
if ((Get-FileHash $layout).Hash -ne $before.Hash) { throw 'The update changed the layout' }
Write-Host 'OK: the layout was kept'
& $exe --quit | Out-Null
WaitFor 'the app quit' { (Running).Count -eq 0 }
