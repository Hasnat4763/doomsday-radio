"""Synthetic-signal tests for SSB (USB/LSB) demodulation.

Run from the repo root:  python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from audio_config import AUDIO_SAMPLE_RATE, IQ_SAMPLE_RATE
from decoding_methods.ssb_decoding import audio_stream_ssb


def _chunks(signal, n=4096):
    for i in range(0, len(signal), n):
        chunk = signal[i:i + n]
        if len(chunk) == n:
            yield chunk


def _demod(iq, upper):
    return np.concatenate(list(audio_stream_ssb(_chunks(iq), upper_sideband=upper)))


def _rms(audio):
    # Skip the startup transient (filter/DC-blocker settling).
    return float(np.sqrt(np.mean(audio[len(audio) // 4:] ** 2)))


def _peak_freqs(audio, count=2):
    audio = audio[len(audio) // 4:]
    spectrum = np.abs(np.fft.rfft(audio * np.hanning(len(audio))))
    freqs = np.fft.rfftfreq(len(audio), 1 / AUDIO_SAMPLE_RATE)
    peaks = []
    for idx in np.argsort(spectrum)[::-1]:
        if all(abs(freqs[idx] - f) > 60 for f in peaks):
            peaks.append(freqs[idx])
        if len(peaks) >= count:
            break
    return peaks


class TestSSB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = np.arange(IQ_SAMPLE_RATE) / IQ_SAMPLE_RATE  # 1 second
        cls.usb_tone = (0.5 * np.exp(2j * np.pi * 1000 * t)).astype(np.complex64)
        cls.lsb_tone = (0.5 * np.exp(-2j * np.pi * 1000 * t)).astype(np.complex64)
        cls.usb_two = (0.4 * np.exp(2j * np.pi * 700 * t)
                       + 0.3 * np.exp(2j * np.pi * 1800 * t)).astype(np.complex64)
        cls.lsb_two = (0.4 * np.exp(-2j * np.pi * 700 * t)
                       + 0.3 * np.exp(-2j * np.pi * 1800 * t)).astype(np.complex64)

    def test_usb_tone_in_usb_mode(self):
        audio = _demod(self.usb_tone, True)
        self.assertAlmostEqual(_peak_freqs(audio, 1)[0], 1000, delta=20)
        self.assertGreater(_rms(audio), 0.3)

    def test_lsb_tone_in_lsb_mode(self):
        audio = _demod(self.lsb_tone, False)
        self.assertAlmostEqual(_peak_freqs(audio, 1)[0], 1000, delta=20)
        self.assertGreater(_rms(audio), 0.3)

    def test_opposite_sideband_rejected(self):
        usb_in_lsb = _rms(_demod(self.usb_tone, False))
        lsb_in_usb = _rms(_demod(self.lsb_tone, True))
        self.assertLess(usb_in_lsb, 0.25 * _rms(_demod(self.usb_tone, True)))
        self.assertLess(lsb_in_usb, 0.25 * _rms(_demod(self.lsb_tone, False)))

    def test_two_tone_both_modes(self):
        for iq, upper in [(self.usb_two, True), (self.lsb_two, False)]:
            peaks = sorted(_peak_freqs(_demod(iq, upper), 2))
            self.assertAlmostEqual(peaks[0], 700, delta=20)
            self.assertAlmostEqual(peaks[1], 1800, delta=20)


if __name__ == "__main__":
    unittest.main()
