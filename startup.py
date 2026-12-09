import subprocess, sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent
TASK = 'XPAD Spotify'
OLD = Path(os.environ['APPDATA']) / 'Microsoft/Windows/Start Menu/Programs/Startup/XPAD Spotify.vbs'
def run(script):
    return subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],capture_output=True,text=True,creationflags=0x08000000)
def quote(s): return "'" + str(s).replace("'", "''") + "'"
def exists():
    return run("if (Get-ScheduledTask -TaskName 'XPAD Spotify' -ErrorAction SilentlyContinue) { exit 0 }; exit 1").returncode == 0
def set_enabled(on):
    if on:
        exe=Path(sys.executable).with_name('pythonw.exe')
        args='"'+str(ROOT/'app.pyw')+'" --hidden'
        script=f"$ErrorActionPreference='Stop'; $u=[System.Security.Principal.WindowsIdentity]::GetCurrent().Name; $a=New-ScheduledTaskAction -Execute {quote(exe)} -Argument {quote(args)} -WorkingDirectory {quote(ROOT)}; $t=New-ScheduledTaskTrigger -AtLogOn -User $u; $p=New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive -RunLevel Limited; $s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable; Register-ScheduledTask -TaskName 'XPAD Spotify' -Action $a -Trigger $t -Principal $p -Settings $s -Force | Out-Null"
    else:
        script="$ErrorActionPreference='Stop'; if (Get-ScheduledTask -TaskName 'XPAD Spotify' -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName 'XPAD Spotify' -Confirm:$false }"
    r=run(script)
    if r.returncode: raise RuntimeError(r.stderr.strip() or 'Task Scheduler access denied')
    OLD.unlink(missing_ok=True)
if __name__=='__main__':
    try: set_enabled('--disable' not in sys.argv); print('Startup configuration updated.')
    except Exception as e: print(e); sys.exit(1)
