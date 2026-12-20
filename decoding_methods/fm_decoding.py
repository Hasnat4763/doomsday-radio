import numpy as np
from scipy.signal import butter, lfilter, sosfilt, sosfilt_zi

from audio_config import AUDIO_SAMPLE_RATE, IQ_SAMPLE_RATE

# Decimating the discriminator output (at IQ_SAMPLE_RATE) by this
# factor yields the shared audio rate: 240000 / 5 = 48000.
decimation = IQ_SAMPLE_RATE // AUDIO_SAMPLE_RATE
audio_rate = AUDIO_SAMPLE_RATE

# Low-pass the discriminator output before decimating (was bare
# [::decimation] slicing, which aliases wideband discriminator
# noise into the audio band). 15 kHz keeps broadcast FM audio.
_lp_sos = butter(5, 15000, btype='low', fs=IQ_SAMPLE_RATE, output='sos')

# Broadcast FM de-emphasis (75 us single-pole, applied at audio rate).
_tau = 75e-6
_dt = 1.0 / AUDIO_SAMPLE_RATE
_deemph_alpha = _dt / (_tau + _dt)
_deemph_b = np.array([_deemph_alpha])
_deemph_a = np.array([1.0, -(1.0 - _deemph_alpha)])


def audio_stream_fm(iq_stream, chunk_size=2048, target_buffer_size=8192):

    prev_sample = 1 + 0j
    buffer = np.array([], dtype=np.float32)
    dc_state = np.zeros(1, dtype=np.float32)
    lp_zi = sosfilt_zi(_lp_sos) * 0.0
    deemph_zi = np.zeros(1, dtype=np.float64)

    dc_b = np.array([1, -1], dtype=np.float32)
    dc_a = np.array([1, -0.999], dtype=np.float32)


    startup_buffer_size = target_buffer_size * 2
    startup_complete = False

    for iq_chunk in iq_stream:
        if iq_chunk is None or len(iq_chunk) < 5:
            continue


        iq_chunk = iq_chunk / (np.abs(iq_chunk) + 1e-9)

        iq_extended = np.concatenate([[prev_sample], iq_chunk])
        phase_diff = np.angle(iq_extended[1:] * np.conj(iq_extended[:-1]))
        prev_sample = iq_chunk[-1]

        # Stateful low-pass, then decimate.
        phase_diff, lp_zi = sosfilt(_lp_sos, phase_diff, zi=lp_zi)
        audio = phase_diff[::decimation]

        if len(audio) > 0:
            audio, deemph_zi = lfilter(_deemph_b, _deemph_a, audio, zi=deemph_zi)
            audio, dc_state = lfilter(dc_b, dc_a, audio, zi=dc_state)

            audio = np.clip(audio * 0.3, -1.0, 1.0).astype(np.float32)

            buffer = np.concatenate([buffer, audio])


        if not startup_complete:
            if len(buffer) >= startup_buffer_size:

                startup_complete = True
            else:
                continue

        while len(buffer) >= target_buffer_size + chunk_size:
            yield buffer[:chunk_size]
            buffer = buffer[chunk_size:]


        if len(buffer) > target_buffer_size * 4:

            while len(buffer) >= chunk_size:
                yield buffer[:chunk_size]
                buffer = buffer[chunk_size:]

