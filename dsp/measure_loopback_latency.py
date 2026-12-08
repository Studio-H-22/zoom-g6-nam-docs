"""Measure relative delay in a simultaneous stereo PCM WAV loopback.

Left is dry and right is the return. In linear passthrough mode the dry
channel supplies the probe. With a rendered NAM reference, the result is
delay relative to that reference, which already includes its DSP latency.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import wave

import numpy as np


def stereo_pcm(raw, width):
    if width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).astype(np.int32).reshape(-1, 3)
        unpacked = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        samples = (unpacked ^ 0x800000) - 0x800000
    else:
        samples = np.frombuffer(raw, dtype=f"<i{width}")
    return samples.reshape(-1, 2).astype(np.float64) / (1 << (8 * width - 1))


def read_segment(path, start_ms, window_ms, max_delay_ms):
    with wave.open(str(path), "rb") as stream:
        rate = stream.getframerate()
        width = stream.getsampwidth()
        if stream.getnchannels() != 2 or width not in (2, 3, 4):
            raise ValueError("Use a stereo 16-, 24- or 32-bit integer PCM WAV")
        if not 8000 <= rate <= 384000:
            raise ValueError("Unsupported WAV sample rate")
        start = round(start_ms * rate / 1000)
        window = round(window_ms * rate / 1000)
        limit = round(max_delay_ms * rate / 1000)
        if window < 32 or limit < 1 or start + window + limit > stream.getnframes():
            raise ValueError("The recording must contain the probe window and full delay search interval")
        stream.setpos(start)
        raw = stream.readframes(window + limit)
    if len(raw) != (window + limit) * width * 2:
        raise ValueError("Truncated WAV sample data")
    return stereo_pcm(raw, width), rate, start, window, limit


def match_delay(reference, wet, rate):
    window = len(reference)
    limit = len(wet) - window
    reference = reference - reference.mean()
    reference_energy = reference @ reference
    if reference_energy < window * 1e-8:
        raise ValueError("Reference is too quiet")
    # Zero-padded convolution gives each dot product, with no cyclic wrap.
    fft_size = 1 << (len(wet) + window - 2).bit_length()
    dot = np.fft.irfft(np.fft.rfft(wet, fft_size) * np.fft.rfft(reference[::-1], fft_size), fft_size)
    sums = np.r_[0.0, np.cumsum(wet)]
    powers = np.r_[0.0, np.cumsum(wet * wet)]
    energy = powers[window:] - powers[:-window] - (sums[window:] - sums[:-window]) ** 2 / window
    correlation = dot[window - 1:window + limit] / np.sqrt(reference_energy * np.maximum(energy, 1e-30))
    correlation[energy < window * 1e-8] = 0
    peaks = np.abs(correlation)
    delay = int(np.argmax(peaks))
    peak = float(peaks[delay])
    if peak < 0.65:
        raise ValueError("No reliable return match. Check routing, signal level and selection")
    if delay == limit:
        raise ValueError("Best match is at the search limit. Increase the delay limit")
    exclusion = max(1, round(rate * 0.00025))
    outside = np.r_[peaks[:max(0, delay - exclusion)], peaks[delay + exclusion + 1:]]
    if outside.size and outside.max() >= peak * 0.95:
        raise ValueError("Competing correlation peaks. Select one non-repeating broadband probe")
    return delay, float(correlation[delay])


def measure(path, start_ms, window_ms, max_delay_ms, reference_path=None, reference_start=None):
    if (not all(math.isfinite(v) for v in (start_ms, window_ms, max_delay_ms))
            or start_ms < 0 or not 0 < window_ms <= 2000 or not 0 < max_delay_ms <= 1000):
        raise ValueError("Provide a nonnegative start, a window up to 2000 ms and a delay limit up to 1000 ms")
    if (reference_path is None) != (reference_start is None) or (reference_start is not None and reference_start < 0):
        raise ValueError("Use a rendered reference together with its nonnegative start frame")
    samples, rate, start, window, limit = read_segment(path, start_ms, window_ms, max_delay_ms)
    if (np.max(np.abs(samples[:window, 0])) >= 1 - 1 / 32768
            or np.max(np.abs(samples[:, 1])) >= 1 - 1 / 32768):
        raise ValueError("The selected probe or return is at full scale")

    probe = samples[:window, 0]
    reference_fields = {}
    measurement = "relative stereo loopback, dry left and return right"
    if reference_path is not None:
        from compare_reference_capture import read_reference
        if rate != 44100:
            raise ValueError("Rendered reference and stereo recording must both be 44.1 kHz")
        reference, reference_hash = read_reference(reference_path)
        probe = reference[reference_start:reference_start + window].astype(np.float64)
        if len(probe) != window or not np.isfinite(probe).all():
            raise ValueError("Rendered reference window is out of range or non-finite")
        measurement = "return relative to rendered NAM output, which already contains its DSP latency"
        reference_fields = dict(reference_sha256=reference_hash, reference_start_frame=reference_start,
                                total_latency_verified=False)
    delay, score = match_delay(probe, samples[:, 1], rate)

    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(
        recording_sha256=digest, sample_rate_hz=rate, start_frame=start,
        window_frames=window, search_limit_frames=limit, delay_frames=delay,
        delay_ms=delay * 1000 / rate, signed_correlation=score, measurement=measurement,
        physical_device_identity_verified=False,
        **reference_fields,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path)
    parser.add_argument("--start-ms", type=float, default=0)
    parser.add_argument("--window-ms", type=float, default=20)
    parser.add_argument("--max-delay-ms", type=float, default=50)
    parser.add_argument("--reference-wav", type=Path, help="Output of render_reference.py for the same DI and model")
    parser.add_argument("--reference-start", type=int, help="Frame aligned to --start-ms in the dry recording")
    args = parser.parse_args()
    try:
        print(json.dumps(measure(args.wav, args.start_ms, args.window_ms, args.max_delay_ms,
                                 args.reference_wav, args.reference_start), indent=2))
    except (OSError, ValueError, wave.Error, EOFError) as exc:
        parser.error(str(exc))
