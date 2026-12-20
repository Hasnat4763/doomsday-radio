"""Synthetic-signal tests for the AM/FM decoders.

No SDR hardware required: feed known IQ signals at the 240 kHz
intermediate rate and check the recovered audio tone at 48 kHz.
Run from the repo root:  python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from audio_config import AUDIO_SAMPLE_RATE, IQ_SAMPLE_RATE
from decoding_methods.am_decoding import audio_stream_am, target_rate
from decoding_methods.fm_decoding import audio_rate, decimation, audio_stream_fm

FS_IQ = IQ_SAMPLE_RATE


def iq_chunks(signal, n=4096):
    for i in range(0, len(signal), n):
        chunk = signal[i:i + n]
        if len(chunk) == n:
            yield chunk


def peak_frequency(audio, sample_rate):
    spectrum = np.abs(np.fft.rfft(audio * np.hanning(len(audio))))
    freqs = np.fft.rfftfreq(len(audio), 1 / sample_rate)
    return freqs[np.argmax(spectrum)]


class TestSampleRatesAgree(unittest.TestCase):
    def test_rates(self):
        self.assertEqual(AUDIO_SAMPLE_RATE, 48000)
        self.assertEqual(target_rate, AUDIO_SAMPLE_RATE)
        self.assertEqual(audio_rate, AUDIO_SAMPLE_RATE)
        self.assertEqual(IQ_SAMPLE_RATE // decimation, AUDIO_SAMPLE_RATE)


class TestAMDecoding(unittest.TestCase):
    def test_1khz_tone(self):
        t = np.arange(FS_IQ // 2) / FS_IQ
        iq = (1 + 0.5 * np.sin(2 * np.pi * 1000 * t)).astype(np.complex64)
        chunks = list(audio_stream_am(iq_chunks(iq)))
        self.assertTrue(chunks)
        self.assertTrue(all(len(c) == 2048 for c in chunks))
        audio = np.concatenate(chunks)
        self.assertLessEqual(np.max(np.abs(audio)), 1.0)
        self.assertAlmostEqual(peak_frequency(audio, AUDIO_SAMPLE_RATE), 1000, delta=20)


class TestFMDecoding(unittest.TestCase):
    def test_440hz_tone(self):
        t = np.arange(FS_IQ // 2) / FS_IQ
        phase = np.cumsum(2 * np.pi * 5000 * np.sin(2 * np.pi * 440 * t) / FS_IQ)
        iq = np.exp(1j * phase).astype(np.complex64)
        chunks = list(audio_stream_fm(iq_chunks(iq)))
        self.assertTrue(chunks)
        self.assertTrue(all(len(c) == 2048 for c in chunks))
        audio = np.concatenate(chunks)
        self.assertAlmostEqual(peak_frequency(audio, AUDIO_SAMPLE_RATE), 440, delta=5)


if __name__ == "__main__":
    unittest.main()
