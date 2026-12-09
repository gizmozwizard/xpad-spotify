param(
    [Parameter(Mandatory=$true)][string]$InstallDir,
    [int]$ParentPID = 0
)
$ErrorActionPreference='Stop'
$log=Join-Path $InstallDir 'update.log'
function Log([string]$message) {
    Add-Content -LiteralPath $log -Value ("$(Get-Date -Format s) $message")
}
$temp=Join-Path $env:TEMP ("xpad-update-"+[guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Path $temp -Force | Out-Null
    Log 'Downloading main branch from GitHub'
    $zip=Join-Path $temp 'source.zip'
    Invoke-WebRequest -Uri 'https://github.com/gizmozwizard/xpad-spotify/archive/refs/heads/main.zip' -OutFile $zip -UseBasicParsing
    Expand-Archive -LiteralPath $zip -DestinationPath $temp -Force
    $src=Join-Path $temp 'xpad-spotify-main'
    if (!(Test-Path (Join-Path $src 'app.pyw'))) { throw 'Downloaded project is incomplete.' }

    # Install new dependencies before replacing a working installation.
    $pythonw=(Get-CimInstance Win32_Process -Filter "ProcessId=$ParentPID" -ErrorAction SilentlyContinue).ExecutablePath
    $python=$null
    if ($pythonw -and (Test-Path $pythonw)) {
        $python=Join-Path (Split-Path $pythonw) 'python.exe'
    }
    if (!$python -or !(Test-Path $python)) {
        $cmd=Get-Command python.exe -ErrorAction SilentlyContinue
        if ($cmd) { $python=$cmd.Source }
    }
    if (!$python) { throw 'Python not found. Install Python and run Install.bat.' }
    Log "Installing dependencies using $python"
    & $python -m pip install -r (Join-Path $src 'requirements.txt') *>> $log
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed with exit code $LASTEXITCODE. No project files changed." }

    if ($ParentPID -gt 0) {
        Log "Waiting for XPAD Spotify process $ParentPID"
        try { Wait-Process -Id $ParentPID -Timeout 20 -ErrorAction Stop }
        catch {
            if (Get-Process -Id $ParentPID -ErrorAction SilentlyContinue) {
                throw 'XPAD Spotify did not exit. Use Exit from the tray and retry.'
            }
        }
    }
    Start-Sleep -Milliseconds 600
    Log 'Copying updated files'
    Get-ChildItem -LiteralPath $src -File | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $InstallDir $_.Name) -Force
    }
    Log 'Update complete; restarting'
    $exe=Join-Path (Split-Path $python) 'pythonw.exe'
    if (!(Test-Path $exe)) { throw 'pythonw.exe missing' }
    Start-Process -FilePath $exe -ArgumentList ('"'+(Join-Path $InstallDir 'app.pyw')+'" --hidden') -WorkingDirectory $InstallDir
} catch {
    Log ("UPDATE ERROR: "+$_.Exception.Message)
    # Inform the user even though XPAD Spotify originally launched silently.
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show(
        "XPAD Spotify update failed. See update.log in $InstallDir for details.",
        'XPAD Spotify Update') | Out-Null
} finally {
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}
