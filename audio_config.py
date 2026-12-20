# Single source of truth for sample rates.
#
# SOURCE_SAMPLE_RATE: rate requested from the RTL-SDR device.
# IQ_SAMPLE_RATE:     rate of IQ blocks produced by sdr.py
#                     (source decimated by IQ_DECIMATION); the
#                     decoders work at this rate.
# AUDIO_SAMPLE_RATE:  rate produced by both decoders and consumed
#                     by the sounddevice playback stream. Previously
#                     AM produced 44100 Hz, FM 48000 Hz and playback
#                     was declared at 20000 Hz, causing pitch shift
#                     and buffer drops. 48000 Hz divides the 240 kHz
#                     intermediate IQ rate exactly by 5.
SOURCE_SAMPLE_RATE = 2_400_000
IQ_DECIMATION = 10
IQ_SAMPLE_RATE = SOURCE_SAMPLE_RATE // IQ_DECIMATION
AUDIO_SAMPLE_RATE = 48000
