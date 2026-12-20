import time

import numpy as np
import SoapySDR
from scipy.signal import butter, sosfilt, sosfilt_zi

from audio_config import IQ_DECIMATION, IQ_SAMPLE_RATE, SOURCE_SAMPLE_RATE

server_ip = "100.74.124.41"
server_port = "1234"
ip_defined = False
sdr = None
rxStream = None


sample_rate = SOURCE_SAMPLE_RATE
decimation_factor = IQ_DECIMATION
effective_rate = sample_rate // decimation_factor
assert effective_rate == IQ_SAMPLE_RATE

buffer_size = 32768
output_size = 4096

# Anti-alias low-pass applied at the device rate before decimating
# by slicing: without it, everything above the 120 kHz post-
# decimation Nyquist frequency folds back into the IQ band.
_aa_sos = butter(10, 100_000, btype='low', fs=sample_rate, output='sos')

def _close_stream():
    global sdr, rxStream
    if sdr is not None and rxStream is not None:
        try:
            sdr.deactivateStream(rxStream)
            sdr.closeStream(rxStream)
        except Exception:
            pass
    sdr = None
    rxStream = None

def set_frequency(frequency_khz):
    """Tune the receiver. Frequency is in kHz (the UI unit).

    Safe to call while streaming (live retune). No-op if not connected.
    """
    if sdr is None:
        return
    sdr.setFrequency(SoapySDR.SOAPY_SDR_RX, 0, frequency_khz * 1e3)

def set_gain(gain_db):
    """Set manual tuner gain in dB. No-op if not connected or unsupported."""
    if sdr is None:
        return
    try:
        sdr.setGainMode(SoapySDR.SOAPY_SDR_RX, 0, False)
        sdr.setGain(SoapySDR.SOAPY_SDR_RX, 0, float(gain_db))
    except Exception:
        pass

def _open_device(device_arg, frequency_khz, gain_db=None):
    """Open a SoapySDR device by its device-argument string and start streaming."""
    global ip_defined, sdr, rxStream

    # Re-connecting: release the previous stream/device first.
    _close_stream()
    ip_defined = False

    sdr = SoapySDR.Device(device_arg)
    sdr.setSampleRate(SoapySDR.SOAPY_SDR_RX, 0, sample_rate)


    try:
        sdr.writeSetting("bufflen", "32768")
    except Exception:
        pass

    set_frequency(frequency_khz)
    if gain_db is not None:
        set_gain(gain_db)
    rxStream = sdr.setupStream(SoapySDR.SOAPY_SDR_RX, SoapySDR.SOAPY_SDR_CF32)
    sdr.activateStream(rxStream)
    ip_defined = True
    # No settle sleep needed: readStream blocks until data arrives.

def ip_port(x, y, frequency_khz=100400, gain_db=None):
    """Connect to a remote RTL-SDR via a SoapyRTLTCP (rtl_tcp) server."""
    global server_ip, server_port
    server_ip = x
    server_port = y
    _open_device(f"rtltcp={server_ip}:{server_port}", frequency_khz, gain_db)

def connect_local(frequency_khz=100400, gain_db=None):
    """Connect to a locally attached RTL-SDR over USB (no TCP server)."""
    _open_device("driver=rtlsdr", frequency_khz, gain_db)

def sdriq(frequency_khz, stop_event=None):
    """Yield 4096-sample IQ blocks at effective_rate.

    Runs until stop_event is set (if given), so callers can stop
    the demodulator thread and join it instead of leaking it.
    """
    if sdr is None or rxStream is None:
        raise RuntimeError("SDR not connected; call ip_port() first")

    set_frequency(frequency_khz)
    buff = np.zeros(buffer_size, dtype=np.complex64)
    iq_buffer = np.empty(0, dtype=np.complex64)
    # Stateful anti-alias filter, carried across reads.
    aa_zi = sosfilt_zi(_aa_sos) * 0j

    while stop_event is None or not stop_event.is_set():

        # 0.5s timeout keeps shutdown responsive (was 2s).
        sr = sdr.readStream(rxStream, [buff], len(buff), timeoutUs=500000)

        if sr.ret > 0:
            filtered, aa_zi = sosfilt(_aa_sos, buff[:sr.ret], zi=aa_zi)
            iq = filtered[::decimation_factor].astype(np.complex64, copy=False)

            iq_buffer = np.concatenate((iq_buffer, iq))

            while len(iq_buffer) >= output_size:
                yield iq_buffer[:output_size].copy()
                iq_buffer = iq_buffer[output_size:]

        elif sr.ret == SoapySDR.SOAPY_SDR_TIMEOUT:
            continue
        else:
            print(f"SDR readStream error: {sr.ret}")
            time.sleep(0.1)
