"""Spectrum-computation tests for the waterfall (no display needed).

Run from the repo root:  python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from audio_config import IQ_SAMPLE_RATE
from waterfall import COLORMAP, FFT_SIZE, compute_spectrum


class TestComputeSpectrum(unittest.TestCase):
    def test_zero_signal_is_dark(self):
        row = compute_spectrum(np.zeros(4096, dtype=np.complex64))
        self.assertEqual(len(row), FFT_SIZE)
        self.assertTrue(np.all(row < 0.1))

    def test_tone_peak_location(self):
        # A tone at +50 kHz within the 240 kHz IQ span lands in the
        # upper half of the fftshifted spectrum.
        t = np.arange(4096) / IQ_SAMPLE_RATE
        iq = (0.5 * np.exp(2j * np.pi * 50_000 * t)).astype(np.complex64)
        row = compute_spectrum(iq)
        peak_bin = int(np.argmax(row))
        expected = round((50_000 / IQ_SAMPLE_RATE + 0.5) * FFT_SIZE)
        self.assertAlmostEqual(peak_bin, expected, delta=2)
        self.assertGreater(row[peak_bin], 0.9)

    def test_center_tone_is_middle_bin(self):
        row = compute_spectrum(np.full(4096, 0.5, dtype=np.complex64))
        self.assertAlmostEqual(int(np.argmax(row)), FFT_SIZE // 2, delta=1)

    def test_colormap_endpoints(self):
        self.assertEqual(COLORMAP.shape, (256, 3))
        self.assertEqual(tuple(COLORMAP[0]), (0, 0, 0))
        self.assertEqual(tuple(COLORMAP[255]), (255, 255, 255))


if __name__ == "__main__":
    unittest.main()
