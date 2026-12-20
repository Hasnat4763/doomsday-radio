import numpy as np
import SoapySDR
from SoapySDR import *
import time
from collections import deque

server_ip = "100.74.124.41"
server_port = "1234"
ip_defined = False
sdr = None
rxStream = None





sample_rate = 2.4e6
decimation_factor = 10
effective_rate = sample_rate // decimation_factor

buffer_size = 32768
output_size = 4096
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
    sdr.setFrequency(SOAPY_SDR_RX, 0, frequency_khz * 1e3)

def ip_port(x, y, frequency_khz=100400):
    global server_ip, server_port, ip_defined, sdr, rxStream
    server_ip = x
    server_port = y

    # Re-connecting: release the previous stream/device first.
    _close_stream()

    sdr = SoapySDR.Device(f"rtltcp={server_ip}:{server_port}")
    sdr.setSampleRate(SOAPY_SDR_RX, 0, sample_rate)


    try:
        sdr.writeSetting("bufflen", "32768")
    except Exception:
        pass

    set_frequency(frequency_khz)
    rxStream = sdr.setupStream(SOAPY_SDR_RX, SOAPY_SDR_CF32)
    sdr.activateStream(rxStream)
    ip_defined = True
    time.sleep(1.0)

def sdriq(frequency_khz, stop_event=None):
    """Yield 4096-sample IQ blocks at effective_rate.

    Runs until stop_event is set (if given), so callers can stop
    the demodulator thread and join it instead of leaking it.
    """
    if sdr is None or rxStream is None:
        raise RuntimeError("SDR not connected; call ip_port() first")

    set_frequency(frequency_khz)
    buff = np.zeros(buffer_size, dtype=np.complex64)
    iq_buffer = deque()
    buffer_samples = 0
    

    sample_count = 0
    
    while stop_event is None or not stop_event.is_set():

        # 0.5s timeout keeps shutdown responsive (was 2s).
        sr = sdr.readStream(rxStream, [buff], len(buff), timeoutUs=500000)

        if sr.ret > 0:

            iq = buff[:sr.ret:decimation_factor]
            

            iq_buffer.extend(iq)
            buffer_samples += len(iq)
            sample_count += len(iq)
            

            while buffer_samples >= output_size:

                output_samples = np.array([iq_buffer.popleft() for _ in range(output_size)])
                buffer_samples -= output_size
                yield output_samples
                
        elif sr.ret == SOAPY_SDR_TIMEOUT:
            continue
        else:
            print(f"SDR readStream error: {sr.ret}")
            time.sleep(0.01)