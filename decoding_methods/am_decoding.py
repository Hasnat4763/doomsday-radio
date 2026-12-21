import numpy as np


from scipy.signal import butter, lfilter, resample_poly, sosfilt, sosfilt_zi

from audio_config import AUDIO_SAMPLE_RATE, IQ_SAMPLE_RATE


intermediate_rate = IQ_SAMPLE_RATE


target_rate = AUDIO_SAMPLE_RATE

# Precomputed once (was rebuilt for every chunk), 5 kHz audio low-pass.
_lp_sos = butter(5, 5000, btype='low', fs=intermediate_rate, output='sos')

# DC blocker as a stateful lfilter (was a Python loop over every sample).
_dc_b = np.array([1.0, -1.0])
_dc_a = np.array([1.0, -0.95])


def audio_stream_am(iq):
    buffer = np.array([], dtype=np.float32)
    chunk_size = 2048

    # Filter state carried across chunks so there are no per-chunk
    # transients/clicks (sosfilt/lfilter were stateless before).
    lp_zi = sosfilt_zi(_lp_sos) * 0.0
    dc_zi = np.zeros(1)

    # Slow AGC: gain slews toward the level-normalizing value instead
    # of normalizing every chunk's peak to full scale, which pumped
    # the volume and boosted silence/noise to full volume.
    agc_gain = 1.0

    for iq_chunk in iq:
            if len(iq_chunk) < 10:
                continue

            envelope = np.abs(iq_chunk)
            audio = envelope - np.mean(envelope)

            audio, lp_zi = sosfilt(_lp_sos, audio, zi=lp_zi)
            audio, dc_zi = lfilter(_dc_b, _dc_a, audio, zi=dc_zi)

            resampled = resample_poly(audio, target_rate, intermediate_rate)

            if len(resampled) > 0:
                peak = np.max(np.abs(resampled))
                if peak > 1e-9:
                    desired_gain = 0.9 / peak
                    # Reduce gain fast when too loud, recover slowly.
                    rate = 0.3 if desired_gain < agc_gain else 0.05
                    agc_gain += (desired_gain - agc_gain) * rate
                    # Cap gain so silence/noise is not boosted to full scale.
                    agc_gain = min(agc_gain, 20.0)
            resampled = np.clip(resampled * agc_gain, -1.0, 1.0)

            buffer = np.concatenate((buffer, resampled.astype(np.float32)))

            while len(buffer) >= chunk_size:
                 yield buffer[:chunk_size]
                 buffer = buffer[chunk_size:]
