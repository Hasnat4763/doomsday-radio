"""FrequencyDial interaction tests (offscreen Qt, no display needed).

Run from the repo root:  python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QApplication

from frequency_dial import FrequencyDial


class _FakeMouseEvent:
    def __init__(self, x, y, button=Qt.LeftButton, modifiers=Qt.NoModifier):
        self._pos = QPointF(x, y)
        self._button = button
        self._modifiers = modifiers

    def position(self):
        return self._pos

    def button(self):
        return self._button

    def modifiers(self):
        return self._modifiers


class _FakeKeyEvent:
    def __init__(self, key, modifiers=Qt.NoModifier):
        self._key = key
        self._modifiers = modifiers
        self.accepted = False

    def key(self):
        return self._key

    def modifiers(self):
        return self._modifiers

    def accept(self):
        self.accepted = True


class TestFrequencyDial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.dial = FrequencyDial()
        self.dial.resize(110, 90)
        self.emitted = []
        self.dial.frequency_changed.connect(self.emitted.append)

    def test_set_frequency_syncs_without_emitting(self):
        self.dial.set_frequency(100401.0)
        self.assertEqual(self.emitted, [])
        self.assertEqual(self.dial.frequency, 100401.0)
        # +1 kHz at 10 kHz/revolution rotates the pointer 36 degrees
        # (angles are normalized to [0, 360)).
        self.assertAlmostEqual((self.dial._angle_deg + 90.0) % 360.0, 36.0)

    def test_drag_quarter_turn_tunes_up(self):
        cx, cy = self.dial._center()
        # Press at the top, drag clockwise to the right: +90 degrees.
        self.dial.mousePressEvent(_FakeMouseEvent(cx, cy - 30))
        self.dial.mouseMoveEvent(_FakeMouseEvent(cx + 30, cy))
        self.dial.mouseReleaseEvent(_FakeMouseEvent(cx + 30, cy))
        self.assertEqual(len(self.emitted), 1)
        self.assertAlmostEqual(self.emitted[0], 100400.0 + 2.5)

    def test_arrow_keys_tune_fine(self):
        event = _FakeKeyEvent(Qt.Key.Key_Right)
        self.dial.keyPressEvent(event)
        self.assertTrue(event.accepted)
        self.assertAlmostEqual(self.emitted[-1], 100400.1)

        event = _FakeKeyEvent(Qt.Key.Key_Left, modifiers=Qt.ShiftModifier)
        self.dial.keyPressEvent(event)
        self.assertAlmostEqual(self.emitted[-1], 100400.1 - 1.0)

    def test_frequency_clamped_at_zero(self):
        self.dial.set_frequency(0.05)
        self.dial.keyPressEvent(_FakeKeyEvent(Qt.Key.Key_Left))
        self.assertAlmostEqual(self.dial.frequency, 0.0)


if __name__ == "__main__":
    unittest.main()
