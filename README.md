# XPAD Spotify

Unofficial Windows companion for the Pulsar Lab XPAD Mini (VID 3710 / PID 2507). Displays Spotify track metadata, album art and playback progress on the built-in LCD without Spotify API credentials.

## Features

- **LCD**: Now Playing; returns control to the device when Spotify isn't active.
- **Three keys**: Previous, play/pause, next, routed to Spotify while it has an active Windows media session.
- **Rotary knob**: Assign rotation to Volume Up/Down and press to **Mute** in Pulsar Bibimbap. While Spotify has an active Windows audio session, XPAD Spotify routes knob rotation to Spotify's Windows Volume Mixer in 2% steps. The knob press is **not intercepted by XPAD Spotify**; Windows handles it as a system-wide mute when Bibimbap delivers the event. XPAD Spotify's LCD USB connection may prevent Bibimbap from delivering knob presses while the display is active; this is a known hardware/software coexistence limitation. The **Test mute** GUI button separately toggles the actual Spotify audio-session mute state without changing volume.
- **On-screen volume overlay**: Briefly displays the Spotify mixer volume percentage.
- **Idle screen timeout**: Configure 0–120 minutes in the XPAD Spotify window (default: 5 minutes; 0 disables). When Spotify is paused or there is no active track for the selected duration, the app sends a black LCD frame. Playback restores the album art automatically. This blanks the image; it does not electrically power down the LCD backlight. The setting is stored in `settings.json` and survives updates. When Spotify closes entirely, the app continues to release USB as before.
- **System tray**: Closing the window keeps the application active. Right-click the tray icon to open, pause/release USB, resume, check for updates or exit.
- **Startup**: Uses the Windows Task Scheduler task `XPAD Spotify` to launch silently at logon.

The media-key hook is system-wide and does **not** distinguish the XPAD from other keyboards. Audio volume is local to Spotify's Windows audio session and does not control Spotify Connect speakers.

## Requirements

Windows 10/11, Pulsar XPAD Mini, Spotify desktop application, Python and the dependencies in `requirements.txt`. Python 3.12–3.14 is preferred for compatibility; Python 3.15 has not been verified with pycaw.

## First installation

1. Download the project ZIP using GitHub **Code → Download ZIP**, then extract into a **permanent folder**.
2. Exit any old XPAD Spotify instance from its tray icon.
3. Double-click `Install.bat`. If Windows denies Task Scheduler registration, run `EnableStartup.bat` as administrator **using your normal Windows account**.
4. Double-click `Launch.vbs`.
5. Configure the keys in Bibimbap as Previous, Play/Pause and Next. Assign knob rotation to Volume Up/Down and **knob press to Mute**.

## Updates from GitHub

Once you are running this version, **right-click the XPAD Spotify icon in the Windows hidden-icons area → Update from GitHub**. The application exits, the updater downloads the latest `main` branch, installs dependencies, copies updated project files in place and relaunches in the tray.

The updater uses `Update.ps1`, requires an internet connection, and writes `update.log` to the install folder. It does **not** alter your scheduled task or Bibimbap settings. It installs the current `main` branch, not a versioned release; don't use the update option while experimenting with custom local code edits.

### Updating an installation that predates the update menu

Exit the old XPAD Spotify application from its tray icon, open PowerShell, and run:

```powershell
$dir = "$HOME\Downloads\XPAD_Spotify_Auto_Switch"
Invoke-WebRequest "https://raw.githubusercontent.com/gizmozwizard/xpad-spotify/main/Update.ps1" -OutFile "$dir\Update.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "$dir\Update.ps1" -InstallDir $dir
```

Change `$dir` if you installed it elsewhere. This is a **one-time bootstrap**; subsequent updates can be initiated from the tray.

## Troubleshooting

- **Volume still changes Windows master volume:** Check that Bibimbap assigns the knob standard media Volume Up/Down events, that Spotify is producing audio on your PC, and that pycaw installed correctly. The hook passes volume and mute through if it cannot find Spotify's audio session. For system-wide mute, select **Mute** as the knob press in Bibimbap. The application leaves this key to Windows; if the knob press stops working while the LCD is active, this is the known USB/Bibimbap interaction and is not fixed by keyboard remapping.
- **No tray icon:** Check `xpad.log` and Task Scheduler's last result.
- **Bibimbap can't connect:** Use **Pause display / release USB** from the tray, then open Bibimbap.
- **Update fails:** Read `update.log`. Existing project files are left untouched when dependency installation fails.

## Credits

LCD protocol based on https://github.com/zime78/XPAD-mini-Led . Unofficial project, not affiliated with Pulsar or Spotify.

The earlier display and media control functions were tested by an XPAD owner; the volume mixer integration and automatic updater still require validation on a Windows computer.
