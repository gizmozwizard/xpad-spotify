# XPAD Spotify
Unofficial Windows companion for the Pulsar Lab XPAD Mini (USB VID 3710, PID 2507). Displays Spotify track metadata, artwork and progress on the LCD. No Spotify API credentials required.

## Install
1. Install Python for Windows with PATH enabled (Python 3.12 recommended; the original prototype also worked on the user's Python 3.15 installation).
2. Extract this project to a permanent folder. Exit any previous XPAD Spotify instance.
3. Run `Install.bat`. It installs dependencies and registers a current-user interactive logon task without a delay. If registration is denied, run `EnableStartup.bat` as administrator using your own account. Do not move the folder afterward without re-registering startup.
4. Double-click `Launch.vbs` to start immediately.
5. In Bibimbap, assign previous, play/pause and next to the three keys. Keep the knob's existing zoom mapping.

## Operation
Close the window to hide it in the notification area. Right-click the tray icon to open, pause, resume or exit. When Spotify has a track, the companion updates the LCD and routes the three standard Windows media keys to Spotify. Otherwise it releases the LCD and restores normal media-key handling. The hook is global, not device-specific. The original GIF can resume depending on firmware behavior. Pause the companion before opening Bibimbap if USB access conflicts.

## Startup and removal
The installer uses the scheduled task `XPAD Spotify` with the current user's interactive session and limited privileges. The app's startup toggle manages the same task. If Windows denies a change, use the EnableStartup or DisableStartup batch file with administrator privileges under your own account. Exit from the tray before removing the project folder. Disable startup first. The installer removes the legacy XPAD Spotify.vbs startup file after successful registration.

## Troubleshooting
Check `xpad.log` in the project folder. If the tray icon does not appear, verify Python and dependencies, and check the task's last result in Task Scheduler. USB access may conflict with Bibimbap. This project does not modify firmware or onboard key assignments.

## Credits
LCD protocol reference: https://github.com/zime78/XPAD-mini-Led . Unofficial project; not affiliated with Pulsar or Spotify. The packaged installer and startup toggle require Windows testing; the preceding display and media-key implementation was user-tested on an XPAD Mini.