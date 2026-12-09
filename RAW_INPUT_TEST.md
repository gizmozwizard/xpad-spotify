# Experimental XPAD multimedia mute detection

This is an **instrumentation-only** branch. It does not change the working XPAD Spotify app, system volume, firmware, startup task, or Bibimbap mapping.

Windows can report XPAD consumer-control events using the Raw Input API, even when a normal keyboard hook never sees VK_VOLUME_MUTE. The raw report layout must be identified on the real hardware before safely implementing press/release detection.

## Collect the hardware report

1. In Bibimbap, map the XPAD knob press to **Mute** and apply the settings.
2. Exit Bibimbap, leaving the XPAD Spotify app running or closed.
3. Download the experimental branch (GitHub Code → Download ZIP) into a separate folder.
4. Open PowerShell in that folder and run:
   `python raw_input_probe.py`
5. Press the XPAD knob **three separate times**, with about one second between presses.
6. Press Ctrl+C and inspect `xpad_raw_input.log`.

Look for entries starting with `XPAD RAW report=`. Include the hexadecimal report bytes in feedback. **Remove the full source device path**, as it can include a unique device identifier.

If there are no reports, the particular knob command may be delivered via another HID collection, and the capture program needs to be adjusted.

## Important limitation

Raw Input is a **monitoring** mechanism, not a device-specific suppression mechanism. Detecting Mute through Raw Input may still let Windows toggle the master audio mute. We will only route it to Spotify-only mute once the actual report and whether Windows also processes the original command have been tested. The reliable existing F12/F13 workaround remains on the main branch.
