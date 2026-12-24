# doomsday-radio
Radio APP

A desktop SDR receiver: it streams IQ from a remote RTL-SDR dongle
over the network (SoapyRTLTCP server), demodulates AM or FM, and
plays the audio locally.

# Requirements

- Python 3
- An RTL-SDR dongle, either plugged directly into this machine
  (USB, tick "Local SDR (USB)" in the app) or running a
  SoapyRTLTCP server on any device reachable over your local
  network (best performance when nearby):

  https://github.com/pothosware/SoapySDR
  ("This has all the thing you need todo for SoapySDR")

  https://github.com/pothosware/SoapyRTLTCP
  (Build the RTLTCP from source)

- SoapySDR's Python bindings must be importable by your Python
  (system package; not pip-installable — see your distro /
  Pothosware instructions), plus a PortAudio library for playback.
- Python packages: `pip install -r requirements.txt`
  (or e.g. `pip install PySide6 --break-system-packages` and
  `sudo apt install python3-scipy python3-numpy` on Debian/Ubuntu)

# Run

1. For remote use, start the SDR TCP server (default port 1234).
2. Clone/download this repo into one folder (KEEP THE STRUCTURE
   SAME AS REPO) and launch `main.py`.
3. Either tick "Local SDR (USB)" to use a directly attached
   dongle, or enter the server IP and port and press Enter in
   either field. The app connects in the background and shows a
   dialog if it cannot reach the device.
4. Audio starts at 100400 kHz. Click AM/FM/USB/LSB any time to
   switch demodulation mode, drag the tuning dial (or scroll
   over it for 0.1 kHz steps), use Freq+/Freq-, or type a
   frequency in kHz and press Enter to retune live, and use the Gain slider
   if the tuned station is too weak or overloaded and Volume for
   loudness. For SSB (USB/LSB), tune the displayed frequency to
   the station's suppressed carrier; use the waterfall to spot
   the signal just above (USB) or below (LSB) the center line.

# Tests

`python3 -m unittest discover -s tests -v` — synthetic-signal
decoder tests, no SDR hardware required.
