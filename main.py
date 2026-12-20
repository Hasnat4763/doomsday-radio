from PySide6.QtWidgets import QMainWindow, QApplication
from appui import Ui_Dialog as Ui_MainWindow
import sys
import sounddevice as sd
import threading
import numpy as np
import queue
from collections import deque


from decoding_methods.am_decoding import audio_stream_am
from decoding_methods.fm_decoding import audio_stream_fm


from sdr import sdriq, ip_port, set_frequency
from audio_config import AUDIO_SAMPLE_RATE

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

        # Pipeline threads. buffer/playback threads are persistent
        # (started once); only the demodulator (iq_consumer) thread
        # is restarted, on mode or connection change.
        self.iq_consumer_thread = None
        self.buffer_thread = None
        self.audio_thread = None

        # Set to shut the whole pipeline down (window close).
        self.stop_event = threading.Event()
        # Set to stop only the current demodulator session.
        self.demod_stop_event = threading.Event()

        self.volume = 1
        self.audio_buffer = deque()
        self.buffered_samples = 0
        self._audio_lock = threading.Lock()
        self.ip_defined = False

        self.setWindowTitle("Doomsday Radio")
        self.radio_mode = "AM"
        self.current_value = 100400

        self.audio_queue = queue.Queue(maxsize=100)
        # Digit count must be set before display(), otherwise the
        # LCD can come up blank.
        self.ui.freq_display.setDigitCount(8)
        self.ui.freq_display.display(self.current_value)
        self.ui.freq_increase.clicked.connect(self.increase_value)
        self.ui.freq_reduce.clicked.connect(self.decrease_value)
        self.ui.inputfreq.returnPressed.connect(self.input_freq)
        self.ui.ip.returnPressed.connect(self.change_ip_port)
        self.ui.port.returnPressed.connect(self.change_ip_port)

        self.ui.AM.clicked.connect(self.radiodecodemode)
        self.ui.FM.clicked.connect(self.radiodecodemode)
        self.ui.decodemode.setText(self.radio_mode)
        self.ui.volumebar.setMinimum(0)
        self.ui.volumebar.setMaximum(100)
        self.ui.volumebar.setValue(100)
        self.ui.volumebar.valueChanged.connect(self.change_volume)


    def change_ip_port(self):
        ip = self.ui.ip.text()
        port = self.ui.port.text()
        # Stop the demodulator before ip_port() replaces the device
        # it is reading from.
        self._stop_demod()
        ip_port(ip, port, self.current_value)
        self.ip_defined = True
        self.start_audio_stream()
    def change_volume(self, value):
        self.volume = value / 100.0

    # ---- pipeline lifecycle -------------------------------------------------
    # buffer_manager and the playback thread run for the lifetime of
    # the connection. Mode changes and reconnects only restart the
    # iq_consumer (demodulator) thread; frequency changes retune the
    # hardware directly and restart nothing.

    def start_audio_stream(self):
        """Start the persistent threads once and the demodulator if needed."""
        if not self.ip_defined:
            return

        if self.audio_thread is None or not self.audio_thread.is_alive():
            self.stop_event.clear()
            self.buffer_thread = threading.Thread(
                target=self.buffer_manager, name="buffer-manager", daemon=True)
            self.buffer_thread.start()
            self.audio_thread = threading.Thread(
                target=self.sounddevice_stream_af, name="audio-playback", daemon=True)
            self.audio_thread.start()

        if self.iq_consumer_thread is None or not self.iq_consumer_thread.is_alive():
            self._start_demod()

    def _start_demod(self):
        if self.iq_consumer_thread is not None and self.iq_consumer_thread.is_alive():
            print("Previous demodulator thread is still stopping; "
                  "not starting a new one", file=sys.stderr)
            return
        # Drop audio decoded under the old mode/connection.
        self._drain_audio()
        self.demod_stop_event.clear()
        self.iq_consumer_thread = threading.Thread(
            target=self.iq_consumer, args=(self.demod_stop_event,),
            name="iq-consumer", daemon=True)
        self.iq_consumer_thread.start()

    def _stop_demod(self):
        self.demod_stop_event.set()
        thread = self.iq_consumer_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=5)

    def _drain_audio(self):
        with self._audio_lock:
            self.audio_buffer.clear()
            self.buffered_samples = 0
        while True:
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                break

    def closeEvent(self, event):
        self.stop_event.set()
        self.demod_stop_event.set()
        for thread in (self.iq_consumer_thread, self.buffer_thread, self.audio_thread):
            if thread is not None and thread.is_alive():
                thread.join(timeout=5)
        super().closeEvent(event)

    # ---- frequency ----------------------------------------------------------

    def _retune(self):
        """Apply current_value to the display and the hardware immediately."""
        self.ui.freq_display.display(self.current_value)
        if self.ip_defined:
            set_frequency(self.current_value)

    def increase_value(self):
        self.current_value += 1
        self._retune()

    def decrease_value(self):
        self.current_value -= 1
        self._retune()

    def input_freq(self):
        text = self.ui.inputfreq.text()
        try:
            freq = float(text)
            if freq < 0:
                raise ValueError("Frequency must be non-negative")
        except ValueError:
            # Show the frequency the radio is actually tuned to.
            self.ui.freq_display.display(self.current_value)
            return
        self.current_value = freq
        self._retune()

    def radiodecodemode(self):
        button = self.sender()
        if not button:
            return
        mode = button.text()
        self.ui.decodemode.setText(mode)
        if mode == self.radio_mode:
            return
        self.radio_mode = mode
        print(f"Radio mode set to: {self.radio_mode}")
        if not self.ip_defined:
            return
        # Only the demodulator restarts; playback keeps running.
        self._stop_demod()
        self._start_demod()

    def iq_consumer(self, stop_event):
        iq = sdriq(self.current_value, stop_event)
        if self.radio_mode == "AM":
            audio_data = audio_stream_am(iq)
        else:
            audio_data = audio_stream_fm(iq)
        try:
            for audio_chunk in audio_data:
                if stop_event.is_set():
                    break
                while not stop_event.is_set():
                    try:
                        self.audio_queue.put(audio_chunk, timeout=0.1)
                        break
                    except queue.Full:
                        continue
        finally:
            for generator in (audio_data, iq):
                close = getattr(generator, "close", None)
                if close is not None:
                    close()


    def sounddevice_stream_af(self):
        with sd.OutputStream(
            samplerate=AUDIO_SAMPLE_RATE,
            channels=1,
            dtype='float32',
            blocksize=2048,
            callback = self.audio_stream
        ):
            # Stay open until shutdown; the callback does the work.
            self.stop_event.wait()


    def audio_stream(self, outdata, frames, time_info, status):
        if status:
            print(status, file=sys.stderr)

        output = np.zeros(frames, dtype=np.float32)

        # Sole consumer of audio_buffer is this callback (the queue is
        # drained only by buffer_manager). Never block or sleep here:
        # if the buffer is empty, output silence for this block.
        with self._audio_lock:
            samples_needed = frames
            while samples_needed > 0 and self.audio_buffer:
                chunk = self.audio_buffer[0]

                start_idx = frames - samples_needed
                take = min(len(chunk), samples_needed)
                output[start_idx: start_idx + take] = chunk[:take]

                samples_needed -= take
                if take == len(chunk):
                    self.audio_buffer.popleft()
                else:
                    self.audio_buffer[0] = chunk[take:]
                self.buffered_samples -= take

        outdata[: , 0] = output * self.volume
    def buffer_manager(self):
        while not self.stop_event.is_set():
            try:
                chunk = self.audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            with self._audio_lock:
                self.audio_buffer.append(chunk)
                self.buffered_samples += len(chunk)


app = QApplication(sys.argv)
window = MainWindow()
window.show()
sys.exit(app.exec())
