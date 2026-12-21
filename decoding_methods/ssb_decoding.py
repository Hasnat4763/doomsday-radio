import numpy as np
from collections import deque

from scipy.signal import butter, lfilter, sosfilt, sosfilt_zi

from audio_config import AUDIO_SAMPLE_RATE, IQ_SAMPLE_RATE

# Decimate the pre-filtered IQ by this factor: 240000 / 5 = 48000,
# i.e. directly at the shared audio rate (no resampling needed).
decimation = IQ_SAMPLE_RATE // AUDIO_SAMPLE_RATE

# Voice bandpass limits.
_PRE_CUTOFF_HZ = 4000     # complex low-pass before decimation (+/-)

# Precomputed filters (state is carried across chunks in the generator).
_pre_sos = butter(5, _PRE_CUTOFF_HZ, btype='low', fs=IQ_SAMPLE_RATE, output='sos')
# Audio bandpass after sideband selection (300 Hz - 3.4 kHz voice).
_post_sos = butter(5, [300, 3400], btype='bandpass', fs=AUDIO_SAMPLE_RATE, output='sos')
_dc_b = np.array([1.0, -1.0])
_dc_a = np.array([1.0, -0.999])


def _hilbert_coeffs(numtaps=513):
    """Windowed ideal Hilbert-transformer FIR coefficients.

    Odd-symmetric taps, zero at the center tap; frequency response
    is -j for f > 0 and +j for f < 0 (H(cos) = sin convention).
    """
    n = np.arange(numtaps) - (numtaps - 1) // 2
    coeffs = np.zeros(numtaps)
    odd = n % 2 != 0
    coeffs[odd] = 2.0 / (np.pi * n[odd])
    return coeffs * np.hamming(numtaps)


_HILBERT = _hilbert_coeffs()
_HILBERT_DELAY = (len(_HILBERT) - 1) // 2


def audio_stream_ssb(iq_stream, upper_sideband=True, chunk_size=2048):
    """Demodulate SSB from 240 kHz IQ chunks to 48 kHz audio chunks.

    The receiver is tuned to the suppressed carrier: USB occupies
    positive baseband frequencies, LSB negative. The Hilbert FIR
    (with a matching delay on the direct path) extracts the wanted
    sideband's analytic signal; its real part is the audio.
    """
    buffer = np.array([], dtype=np.float32)

    pre_zi = sosfilt_zi(_pre_sos) * 0j
    post_zi = sosfilt_zi(_post_sos) * 0.0
    hilbert_zi = np.zeros(len(_HILBERT) - 1, dtype=np.complex128)
    dc_zi = np.zeros(1)

    # Direct-path delay matching the Hilbert FIR group delay.
    delay_line = deque([0j] * _HILBERT_DELAY)

    # Slow AGC, as in AM (slew-limited, no per-chunk peak pumping).
    agc_gain = 1.0

    sign = 1.0 if upper_sideband else -1.0

    for iq_chunk in iq_stream:
        if iq_chunk is None or len(iq_chunk) < 10:
            continue

        filtered, pre_zi = sosfilt(_pre_sos, iq_chunk, zi=pre_zi)
        decimated = filtered[::decimation]

        # Hilbert transform of the decimated complex signal.
        hilbert_out, hilbert_zi = lfilter(
            _HILBERT, [1.0], decimated, zi=hilbert_zi)

        # Delayed direct path, sample-aligned with hilbert_out.
        delay_line.extend(decimated)
        delayed = np.array(
            [delay_line.popleft() for _ in range(len(decimated))],
            dtype=np.complex128)

        # Positive-frequency (USB) or negative-frequency (LSB) part.
        selected = (delayed + sign * 1j * hilbert_out) / 2.0
        audio = 2.0 * selected.real

        audio, post_zi = sosfilt(_post_sos, audio, zi=post_zi)
        audio, dc_zi = lfilter(_dc_b, _dc_a, audio, zi=dc_zi)

        if len(audio) > 0:
            peak = np.max(np.abs(audio))
            if peak > 1e-9:
                desired_gain = 0.9 / peak
                rate = 0.3 if desired_gain < agc_gain else 0.05
                agc_gain += (desired_gain - agc_gain) * rate
                # Cap gain so near-silence (e.g. the rejected
                # sideband's residue) is not amplified without limit.
                agc_gain = min(agc_gain, 10.0)
        audio = np.clip(audio * agc_gain, -1.0, 1.0)

        buffer = np.concatenate((buffer, audio.astype(np.float32)))
        while len(buffer) >= chunk_size:
            yield buffer[:chunk_size]
            buffer = buffer[chunk_size:]
