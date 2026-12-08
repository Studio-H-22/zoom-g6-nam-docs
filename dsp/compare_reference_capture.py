"""Compare an aligned 44.1 kHz capture with a G6 NAM host reference.

Offsets describe the same event in both files. Provide alignment and gain
from a separate calibration. This tool does not fit either to the capture.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import wave

import numpy as np

from render_reference import read_di


# The layout emitted by write_float_wav, with fmt and fact preceding data.
REFERENCE_HEADER = struct.Struct("<4sI4s4sIHHIIHHH4sII4sI")


def read_reference(path):
    with path.open("rb") as stream:
        raw = stream.read(REFERENCE_HEADER.size)
        if len(raw) != REFERENCE_HEADER.size:
            raise ValueError("Truncated reference WAV header")
        (riff, riff_bytes, wave_tag, fmt, fmt_bytes, code, channels, rate,
         byte_rate, alignment, bits, extension, fact, fact_bytes, frames,
         data_tag, data_bytes) = REFERENCE_HEADER.unpack(raw)
        if ((riff, wave_tag, fmt, fmt_bytes, code, channels, rate, byte_rate,
             alignment, bits, extension, fact, fact_bytes, data_tag) !=
            (b"RIFF", b"WAVE", b"fmt ", 18, 3, 1, 44100, 176400, 4, 32, 0, b"fact", 4, b"data")
                or not 0 < frames <= 44100 * 600 or data_bytes != frames * 4
                or riff_bytes != len(raw) + data_bytes - 8):
            raise ValueError("Expected the mono float WAV from render_reference.py")
        data = stream.read(data_bytes)
        if len(data) != data_bytes or stream.read(1):
            raise ValueError("Unexpected reference WAV data size")
    return np.frombuffer(data, dtype="<f4"), hashlib.sha256(raw + data).hexdigest()


def compare(reference_path, capture_path, reference_start, capture_start, frames, gain_db):
    if min(reference_start, capture_start) < 0 or not 1 <= frames <= 44100 * 600:
        raise ValueError("Pass nonnegative offsets and a positive frame count of at most ten minutes")
    if not math.isfinite(gain_db) or abs(gain_db) > 60:
        raise ValueError("Capture gain must be within ±60 dB")
    reference, reference_hash = read_reference(reference_path)
    capture, capture_hash = read_di(capture_path)
    if reference_start + frames > len(reference) or capture_start + frames > len(capture):
        raise ValueError("Both recordings must contain the entire comparison interval")
    expected = reference[reference_start:reference_start + frames].astype(np.float64)
    actual_raw = capture[capture_start:capture_start + frames].astype(np.float64)
    if not np.isfinite(expected).all():
        raise ValueError("Non-finite samples in reference interval")
    energy = np.mean(expected * expected)
    if energy < 1e-12:
        raise ValueError("Reference interval has insufficient signal for a relative comparison")
    actual = actual_raw * 10 ** (gain_db / 20)
    error = actual - expected
    error_rms = float(np.sqrt(np.mean(error * error)))
    return {
        "reference_sha256": reference_hash,
        "capture_sha256": capture_hash,
        "sample_rate_hz": 44100,
        "frames": frames,
        "reference_start_frame": reference_start,
        "capture_start_frame": capture_start,
        "capture_calibration_gain_db": gain_db,
        "reference_rms": float(np.sqrt(energy)),
        "capture_rms_after_calibration": float(np.sqrt(np.mean(actual * actual))),
        "error_rms": error_rms,
        "peak_absolute_error": float(np.max(np.abs(error))),
        "relative_error_db": 20 * math.log10(error_rms / math.sqrt(energy)) if error_rms else None,
        "exact_match": error_rms == 0,
        "capture_near_full_scale_frames": int(np.count_nonzero(np.abs(actual_raw) >= 1 - 1 / 32768)),
        "capture_identity_verified": False,
        "comparison_scope": "Declared frames, integer alignment and calibrated gain only",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_wav", type=Path)
    parser.add_argument("capture_wav", type=Path)
    parser.add_argument("--reference-start", required=True, type=int)
    parser.add_argument("--capture-start", required=True, type=int)
    parser.add_argument("--frames", required=True, type=int)
    parser.add_argument("--capture-gain-db", required=True, type=float)
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.reference_wav, args.capture_wav, args.reference_start,
                                 args.capture_start, args.frames, args.capture_gain_db), indent=2))
    except (OSError, ValueError, wave.Error, EOFError) as exc:
        parser.error(str(exc))
