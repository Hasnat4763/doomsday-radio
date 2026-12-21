"""Spectrum waterfall display.

compute_spectrum() is pure DSP (numpy only): one FFT of the most
recent IQ samples, magnitude in dBFS, normalized to [0, 1] for the
colormap. WaterfallWidget keeps a rolling history of rows (newest
at the top) and paints them through a fixed SDR-style colormap.
"""

from collections import deque

import numpy as np
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QWidget

from audio_config import IQ_SAMPLE_RATE

FFT_SIZE = 1024
DB_FLOOR = -110.0
DB_CEIL = -10.0
HISTORY_ROWS = 270

_WINDOW = np.hanning(FFT_SIZE)
_WINDOW_SUM = np.sum(_WINDOW)


def _make_colormap():
    """Black -> blue -> cyan -> green -> yellow -> white, 256 entries."""
    stops = [
        (0.0, (0, 0, 0)),
        (0.25, (0, 0, 180)),
        (0.5, (0, 180, 180)),
        (0.7, (0, 200, 0)),
        (0.85, (255, 220, 0)),
        (1.0, (255, 255, 255)),
    ]
    lut = np.zeros((256, 3), dtype=np.uint8)
    positions = np.array([p for p, _ in stops])
    for channel in range(3):
        values = np.array([c[channel] for _, c in stops], dtype=float)
        lut[:, channel] = np.interp(
            np.linspace(0, 1, 256), positions, values).round()
    return lut


COLORMAP = _make_colormap()


def compute_spectrum(iq_chunk):
    """Return one normalized power-spectrum row (FFT_SIZE bins, 0..1).

    Bin 0 is the low-frequency edge (-IQ_SAMPLE_RATE/2) after the
    fftshift, so the tuned center frequency is the middle bin.
    """
    samples = np.asarray(iq_chunk, dtype=np.complex128).ravel()
    if len(samples) > FFT_SIZE:
        samples = samples[-FFT_SIZE:]
    elif len(samples) < FFT_SIZE:
        samples = np.pad(samples, (FFT_SIZE - len(samples), 0))
    spectrum = np.fft.fftshift(np.fft.fft(samples * _WINDOW))
    magnitude = np.abs(spectrum) / _WINDOW_SUM
    db = 20.0 * np.log10(magnitude + 1e-12)
    return np.clip((db - DB_FLOOR) / (DB_CEIL - DB_FLOOR), 0.0, 1.0)


class WaterfallWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._history = deque(maxlen=HISTORY_ROWS)
        self._center_khz = 100400.0
        self.setMinimumSize(320, 160)
        self.setAutoFillBackground(True)

    def set_center_frequency(self, frequency_khz):
        self._center_khz = float(frequency_khz)
        self.update()

    def push_spectrum(self, row):
        """Append one spectrum row (GUI thread only, via Qt signal)."""
        row = np.asarray(row, dtype=float).ravel()
        if len(row) != FFT_SIZE:
            row = np.interp(
                np.linspace(0, len(row) - 1, FFT_SIZE),
                np.arange(len(row)), row)
        self._history.append(
            (np.clip(row, 0.0, 1.0) * 255).astype(np.uint8))
        self.update()

    def clear(self):
        self._history.clear()
        self.update()

    @property
    def history_length(self):
        return len(self._history)

    def paintEvent(self, event):
        painter = QPainter(self)
        width, height = self.width(), self.height()
        painter.fillRect(self.rect(), QColor(0, 0, 0))

        if self._history:
            # Newest row at the top, older rows scroll down.
            rows = np.array(list(reversed(self._history)))
            image_data = COLORMAP[rows]
            image = QImage(
                image_data.tobytes(), image_data.shape[1],
                image_data.shape[0], image_data.shape[1] * 3,
                QImage.Format_RGB888).copy()
            # Stretch horizontally to the widget width, but draw rows
            # 1:1 from the top (no vertical stretching of early rows).
            dest_rows = min(height, image.height())
            painter.drawImage(
                QRect(0, 0, width, dest_rows), image,
                QRect(image.rect()))

        # Center-frequency marker and labels.
        painter.setPen(QColor(255, 255, 255, 160))
        center_x = width // 2
        painter.drawLine(center_x, 0, center_x, height)

        half_span_khz = IQ_SAMPLE_RATE / 2 / 1000.0
        center_mhz = self._center_khz / 1000.0
        painter.setFont(QFont("Sans", 9))
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(6, 16, f"{center_mhz:.4f} MHz")
        painter.drawText(6, height - 6,
                         f"{center_mhz - half_span_khz / 1000:.4f}")
        right = f"{center_mhz + half_span_khz / 1000:.4f} MHz"
        painter.drawText(width - painter.fontMetrics().horizontalAdvance(right) - 6,
                         height - 6, right)
        painter.end()
