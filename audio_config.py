# Single source of truth for the decoded-audio sample rate.
#
# Both decoders (AM/FM) must produce audio at this rate and the
# sounddevice playback stream must consume it at this rate.
# Previously AM produced 44100 Hz, FM produced 48000 Hz, and
# playback was declared at 20000 Hz, causing pitch shift and
# buffer drops. 48000 Hz divides the 240 kHz intermediate IQ
# rate (2.4 MHz / 10 in sdr.py) exactly by 5.
AUDIO_SAMPLE_RATE = 48000
