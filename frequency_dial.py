"""Endless tuning dial widget.

Drag the knob in a circle (one revolution = 10 kHz, Shift = x10,
Ctrl = x0.1), scroll the wheel over it (0.1 kHz per notch), or use
arrow keys when focused. Emits frequency_changed(new_khz) with the
absolute tuned frequency; set_frequency() syncs it programmatically
(e.g. from the Freq+/- buttons) without emitting.
"""

import math

from PySide6.QtCore import QPointF, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

FREQ_PER_REVOLUTION_KHZ = 10.0
WHEEL_STEP_KHZ = 0.1
KEY_STEP_KHZ = 0.1
MIN_EMIT_KHZ = 0.05           # drag emit threshold (50 Hz)
MIN_FREQ_KHZ = 0.0
MAX_FREQ_KHZ = 2_000_000.0    # 2 GHz


class FrequencyDial(QWidget):
    frequency_changed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(130, 110)
        self.setToolTip(
            "Tuning dial: drag to rotate, mouse wheel for fine tune "
            "(0.1 kHz/notch, Shift = coarse, Ctrl = extra fine)")
        self._frequency_khz = 100400.0
        self._angle_deg = -90.0  # pointer up; atan2 convention
        self._dragging = False
        self._last_angle = 0.0
        self._pending_khz = 0.0

    @property
    def frequency(self):
        return self._frequency_khz

    def sizeHint(self):
        return QSize(130, 110)

    def set_frequency(self, frequency_khz):
        """Sync from other controls; rotates the pointer, never emits."""
        new_value = min(max(float(frequency_khz), MIN_FREQ_KHZ), MAX_FREQ_KHZ)
        delta = new_value - self._frequency_khz
        if delta:
            self._angle_deg = (
                self._angle_deg + delta / FREQ_PER_REVOLUTION_KHZ * 360.0) % 360.0
        self._frequency_khz = new_value
        self._pending_khz = 0.0
        self.update()

    def _change_by(self, delta_khz):
        new_value = min(max(self._frequency_khz + delta_khz, MIN_FREQ_KHZ),
                        MAX_FREQ_KHZ)
        if new_value == self._frequency_khz:
            return
        self._frequency_khz = new_value
        self.frequency_changed.emit(new_value)
        self.update()

    # -- interaction ------------------------------------------------------

    def _event_xy(self, event):
        pos = event.position() if hasattr(event, "position") else event.pos()
        return float(pos.x()), float(pos.y())

    @staticmethod
    def _modifier_factor(event):
        modifiers = event.modifiers()
        if modifiers & Qt.ShiftModifier:
            return 10.0
        if modifiers & Qt.ControlModifier:
            return 0.1
        return 1.0

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setFocus()
            self._dragging = True
            self._pending_khz = 0.0
            x, y = self._event_xy(event)
            cx, cy = self._center()
            self._last_angle = math.degrees(math.atan2(y - cy, x - cx))

    def mouseMoveEvent(self, event):
        if not self._dragging:
            return
        x, y = self._event_xy(event)
        cx, cy = self._center()
        if math.hypot(x - cx, y - cy) < 8:
            return
        angle = math.degrees(math.atan2(y - cy, x - cx))
        delta_deg = (angle - self._last_angle + 180.0) % 360.0 - 180.0
        self._last_angle = angle
        self._angle_deg = (self._angle_deg + delta_deg) % 360.0
        self._pending_khz += (
            delta_deg / 360.0 * FREQ_PER_REVOLUTION_KHZ
            * self._modifier_factor(event))
        if abs(self._pending_khz) >= MIN_EMIT_KHZ:
            pending, self._pending_khz = self._pending_khz, 0.0
            self._change_by(pending)
        else:
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = False
            if self._pending_khz:
                pending, self._pending_khz = self._pending_khz, 0.0
                self._change_by(pending)

    def wheelEvent(self, event):
        notches = event.angleDelta().y() / 120.0
        if notches:
            self._change_by(notches * WHEEL_STEP_KHZ * self._modifier_factor(event))
        event.accept()

    def keyPressEvent(self, event):
        key = event.key()
        factor = self._modifier_factor(event)
        if key in (Qt.Key.Key_Right, Qt.Key.Key_Up):
            self._change_by(KEY_STEP_KHZ * factor)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Down):
            self._change_by(-KEY_STEP_KHZ * factor)
        elif key == Qt.Key.Key_PageUp:
            self._change_by(10.0)
        elif key == Qt.Key.Key_PageDown:
            self._change_by(-10.0)
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    # -- painting ----------------------------------------------------------

    def _center(self):
        return self.width() / 2.0, self.height() / 2.0 - 6

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        cx, cy = self._center()
        radius = min(self.width(), self.height()) / 2.0 - 14

        # Tick ring.
        painter.setPen(QPen(QColor(120, 120, 120), 1))
        for i in range(24):
            a = math.radians(i * 15.0)
            inner = radius + 2
            outer = radius + (8 if i % 6 == 0 else 5)
            painter.drawLine(
                QPointF(cx + inner * math.cos(a), cy + inner * math.sin(a)),
                QPointF(cx + outer * math.cos(a), cy + outer * math.sin(a)))

        # Focus ring.
        if self.hasFocus():
            painter.setPen(QPen(QColor(0, 120, 215), 2))
            painter.drawEllipse(QPointF(cx, cy), radius + 10, radius + 10)

        # Knob body.
        painter.setBrush(QColor(48, 48, 52))
        painter.setPen(QPen(QColor(140, 140, 140), 1))
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
        painter.setBrush(QColor(64, 64, 68))
        painter.drawEllipse(QPointF(cx, cy), radius * 0.72, radius * 0.72)

        # Pointer.
        a = math.radians(self._angle_deg)
        painter.setPen(QPen(QColor(255, 170, 0), 3))
        painter.drawLine(
            QPointF(cx, cy),
            QPointF(cx + radius * 0.85 * math.cos(a),
                    cy + radius * 0.85 * math.sin(a)))

        painter.setPen(QColor(90, 90, 90))
        painter.setFont(QFont("Sans", 8))
        painter.drawText(
            QRect(0, self.height() - 14, self.width(), 14),
            Qt.AlignHCenter | Qt.AlignVCenter, "TUNE")
        painter.end()
