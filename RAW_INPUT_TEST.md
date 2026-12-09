# Experimental: XPAD Mini knob mute via Raw Input

The XPAD hardware capture confirmed:

- Consumer-control interface: `VID_3710&PID_2507&MI_01&COL05`
- Press: `04 e2 00` (HID report ID 04; Consumer Mute usage 0x00E2)
- Release: `04 00 00`

This branch integrates a **device-specific Raw Input detector** with the existing Spotify mixer mute toggle. It also keeps F12/F13 and standard keyboard interception.

**Limitation:** Raw Input detects events but does not suppress Windows' normal system mute response. Pressing the knob could therefore mute both Spotify and Windows. The purpose of this test is to confirm press detection, not yet prove Spotify-only muting.

## How to test without touching the working installation

1. Keep knob press mapped to **Mute** in Bibimbap.
2. Right-click the currently running XPAD Spotify tray icon and select **Exit**.
3. Download this **experimental branch** using Code → Download ZIP, then extract it into a separate folder.
4. In PowerShell inside that experimental folder run `python -m pip install -r requirements.txt` (if dependencies are missing) followed by `python app.pyw`.
5. Play Spotify and press the XPAD knob **once**.
6. Check both Spotify and Windows system mute states. Also inspect `xpad.log` for `XPAD_RAW_MUTE_PRESS` and `Spotify muted`.
7. Exit the experimental tray app, then start your original installation with its normal launcher.

**Do not select Update from GitHub while testing this branch**: that downloads the default `main` branch. Do not run `Install.bat` or toggle startup in the experimental copy.

The experiment has not yet been hardware-tested. It does not flash firmware or overwrite onboard mappings.
