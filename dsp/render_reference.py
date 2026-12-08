"""Render mono 44.1 kHz PCM WAV through the 48 kHz G6 A2 Lite prototype."""

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import struct
import wave

import numpy as np

from pack_model import pack


def read_di(path):
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        source.seek(0)
        with wave.open(source, "rb") as recording:
            width = recording.getsampwidth()
            frames = recording.getnframes()
            if recording.getnchannels() != 1 or recording.getframerate() != 44100 or width not in (2, 3):
                raise ValueError("Input must be mono 44.1 kHz 16- or 24-bit integer PCM WAV")
            if not 0 < frames <= 44100 * 600:
                raise ValueError("Provide a nonempty comparison clip of at most ten minutes")
            data = recording.readframes(frames)
    if len(data) != frames * width:
        raise ValueError("Input WAV data is truncated")
    if width == 2:
        samples = np.frombuffer(data, dtype="<i2")
    else:
        b = np.frombuffer(data, dtype=np.uint8).astype(np.int32).reshape(-1, 3)
        unsigned = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        samples = (unsigned ^ 0x800000) - 0x800000
    return samples.astype(np.float32) / np.float32(1 << (width * 8 - 1)), digest


def render(dll, packet, samples):
    library = ctypes.CDLL(str(dll.resolve()))
    run = library.g6_render_reference
    floats = np.ctypeslib.ndpointer(dtype=np.float32, ndim=1, flags="C_CONTIGUOUS")
    run.argtypes = [ctypes.c_char_p, ctypes.c_size_t, floats, floats, ctypes.c_size_t]
    run.restype = ctypes.c_int
    output = np.empty_like(samples)
    status = run(packet, len(packet), samples, output, len(samples))
    if status:
        raise ValueError(f"Host chain failed ({status}). No reference audio was generated")
    return output


def write_float_wav(path, samples):
    data = samples.astype("<f4", copy=False).tobytes()
    fmt = struct.pack("<HHIIHHH", 3, 1, 44100, 176400, 4, 32, 0)
    header = (b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt +
              b"fact" + struct.pack("<II", 4, len(samples)) +
              b"data" + struct.pack("<I", len(data)))
    with path.open("xb") as stream:
        stream.write(b"RIFF" + struct.pack("<I", len(header) + len(data)) + header)
        stream.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dll", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("di", type=Path)
    parser.add_argument("output", type=Path, help="New IEEE float WAV file")
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".wav":
            raise ValueError("Choose a new .wav output")
        packet, model = pack(args.model)
        samples, digest = read_di(args.di)
        with args.dll.open("rb") as stream:
            engine_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        output = render(args.dll, packet, samples)
        write_float_wav(args.output, output)
        with args.output.open("rb") as stream:
            output_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        print(json.dumps({
            "frames": len(output), "sample_rate_hz": 44100,
            "model_sha256": model["model_source_sha256"],
            "weights_sha256": model["weights_sha256"],
            "host_engine_sha256": engine_hash,
            "input_sha256": digest, "output_sha256": output_hash,
            "repeatable_host_reference": True, "physical_g6_measurement": False,
            "initial_state": "zero state; encode identical pre-roll in the DI clip",
            "postprocessing": "no normalization or alignment",
            "output_peak": float(np.max(np.abs(output))),
        }, indent=2))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, wave.Error, EOFError) as exc:
        parser.error(str(exc))
