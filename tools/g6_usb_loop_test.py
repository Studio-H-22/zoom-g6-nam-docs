"""Prepare a G6 PRE-looper stimulus and compare USB recordings to a reference."""

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import wave

import numpy as np

from capture_g6_usb_audio import capture


RATE = 44100
DURATION = 6
ERROR_WINDOW_FRAMES = RATE // 100


def write_wav(path, samples):
    stereo = np.repeat(samples[:, None], 2, axis=1)
    pcm = (np.clip(stereo, -1, 32767 / 32768) * 32768).astype('<i2')
    with path.open('xb') as handle, wave.open(handle, 'wb') as output:
        output.setparams((2, 2, RATE, 0, 'NONE', 'not compressed'))
        output.writeframes(pcm.tobytes())


def read_wav(path):
    try:
        with wave.open(str(path), 'rb') as handle:
            if (handle.getframerate(), handle.getnchannels(), handle.getsampwidth()) != (RATE, 2, 2):
                raise ValueError(f'{path.name}: expected 44.1 kHz stereo PCM16')
            frames = handle.getnframes()
            pcm = handle.readframes(frames)
            if not frames or len(pcm) != frames * 4 or handle.readframes(1):
                raise ValueError(f'{path.name}: empty, truncated or misaligned PCM data')
    except (wave.Error, EOFError) as exc:
        raise ValueError(f'{path.name}: invalid WAV header') from exc
    return np.frombuffer(pcm, '<i2').reshape(-1, 2) / 32768


def stimulus():
    signal = np.zeros(RATE * DURATION, dtype=np.float64)
    count = RATE * 3 // 4
    time = np.arange(count) / RATE
    for start, pitch, level in ((0.25, 110, .045), (1.15, 147, .090), (2.05, 196, .18),
                                (2.95, 131, .32), (3.85, 247, .12), (4.75, 165, .24)):
        envelope = np.minimum(time * 120, 1) * np.minimum((time[-1] - time) * 50, 1)
        envelope *= np.exp(-3.0 * time)
        phase = 2 * np.pi * pitch * time
        tone = (np.sin(phase) + 0.42 * np.sin(2 * phase) + 0.20 * np.sin(3 * phase)
                + 0.12 * np.sin(5 * phase)) / 1.74
        offset = round(start * RATE)
        signal[offset:offset + count] = level * envelope * tone
    return signal


def host_reference(source, library_path):
    library = ctypes.CDLL(str(library_path.resolve()))
    array = np.ctypeslib.ndpointer(dtype=np.float32, flags=('C_CONTIGUOUS', 'ALIGNED'))
    library.replay_blocks.argtypes = (array, array, ctypes.c_size_t)
    library.replay_blocks.restype = ctypes.c_int
    # Four repeats align this loop to the 16-frame processing granularity.
    input_signal = np.tile(source.astype(np.float32), 4)
    output = np.empty_like(input_signal)
    if library.replay_blocks(input_signal, output, len(input_signal)):
        raise ValueError('Host NAM reference processing failed')
    return output[-len(source):]


def stage_stimulus(source, card):
    if source.name.upper() != 'G6AB6701.WAV' or len(read_wav(source)) != RATE * DURATION:
        raise ValueError('Expected the six-second G6AB6701.WAV stimulus')
    folder = card / 'G6_Looper'
    if not folder.is_dir():
        raise ValueError(f'Missing G6 looper folder: {folder}')
    destination = folder / 'G6AB6701.WAV'
    payload = source.read_bytes()
    with destination.open('xb') as handle:
        handle.write(payload)
    if destination.read_bytes() != payload:
        raise OSError(f'SD readback differs: {destination}')
    return dict(path=str(destination), bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest())


def compare(actual, reference):
    actual = np.asarray(actual, dtype=float)
    reference = np.asarray(reference, dtype=float)
    length = len(reference)
    if len(actual) < length or length < 16:
        raise ValueError('Recording must contain a complete reference loop')
    ref = reference - np.mean(reference)
    observed = actual - np.mean(actual)
    energy = np.dot(ref, ref)
    if energy <= 0:
        raise ValueError('Reference loop must contain a signal')
    fft_size = 1 << (len(actual) + length - 1).bit_length()
    correlation = np.fft.irfft(np.fft.rfft(observed, fft_size)
                               * np.conj(np.fft.rfft(ref, fft_size)), fft_size)[:len(actual) - length + 1]
    squared = np.concatenate(([0.0], np.cumsum(observed * observed)))
    total = np.concatenate(([0.0], np.cumsum(observed)))
    window_energy = squared[length:] - squared[:-length] - (total[length:] - total[:-length])**2 / length
    normalized = np.divide(correlation, np.sqrt(energy * np.maximum(window_energy, 0)),
                           out=np.zeros_like(correlation), where=window_energy > 1e-12)
    normalized = np.clip(normalized, -1, 1)
    alignment_score = np.abs(normalized)
    offset = int(np.argmax(alignment_score))
    loops = []
    for start in range(offset % length, len(normalized), length):
        # Report every complete repeat, including a repeat with no signal.
        # A small search accommodates a few frames of capture clock drift.
        lower = max(0, start - 16)
        upper = min(len(normalized), start + 17)
        aligned = lower + int(np.argmax(alignment_score[lower:upper]))
        segment = actual[aligned:aligned + length]
        gain = float(correlation[aligned] / energy)
        residual = segment - (gain * ref + np.mean(segment))
        squared_error = residual ** 2
        window_starts = np.arange(0, length, ERROR_WINDOW_FRAMES)
        window_lengths = np.minimum(ERROR_WINDOW_FRAMES, length - window_starts)
        window_rms = np.sqrt(np.add.reduceat(squared_error, window_starts) / window_lengths)
        worst_window = int(np.argmax(window_rms))
        loops.append(dict(sample_offset=aligned, correlation=float(normalized[aligned]), gain=gain,
                          observed_peak=float(np.max(np.abs(segment))),
                          residual_rms=float(np.sqrt(np.mean(squared_error))),
                          worst_window_rms=float(window_rms[worst_window]),
                          worst_window_loop_seconds=float(window_starts[worst_window] / RATE),
                          max_sample_step=float(np.max(np.abs(np.diff(segment)))),
                          pcm_rail_frames=int(np.count_nonzero((segment >= 32767 / 32768)
                                                               | (segment <= -1)))))
    return dict(reference_alignment_sample=offset, complete_loops=len(loops),
                weakest_absolute_correlation=min(abs(loop['correlation']) for loop in loops),
                worst_residual_rms=max(loop['residual_rms'] for loop in loops), loops=loops)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('generate')
    create.add_argument('wav', type=Path)
    create.add_argument('--reference', type=Path)
    create.add_argument('--model-replay-dll', type=Path)
    record = commands.add_parser('record')
    record.add_argument('wav', type=Path)
    record.add_argument('--seconds', type=int, default=20, choices=range(13, 31), metavar='13–30')
    commands.add_parser('preflight', help='check the G6 USB recording input without writing a file')
    stage = commands.add_parser('stage', help='copy the stimulus to a mounted G6 SD card without overwriting')
    stage.add_argument('wav', type=Path)
    stage.add_argument('card', type=Path)
    analysis = commands.add_parser('compare')
    for key in ('stimulus', 'host_nam', 'bypass', 'enabled'):
        analysis.add_argument(key, type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'generate':
            if bool(args.reference) != bool(args.model_replay_dll):
                raise ValueError('Supply both the host reference path and its model replay DLL')
            write_wav(args.wav, stimulus())
            if args.reference:
                write_wav(args.reference, host_reference(read_wav(args.wav)[:, 0], args.model_replay_dll))
        elif args.command == 'stage':
            print(json.dumps(stage_stimulus(args.wav, args.card)))
        elif args.command == 'preflight':
            pcm, (channels, width, rate) = capture(.25)
            print(json.dumps(dict(channels=channels, bytes_per_sample=width, rate=rate,
                                  frames=len(pcm) // (channels * width))))
        elif args.command == 'record':
            if args.wav.exists():
                raise ValueError('Choose a new recording file')
            pcm, (channels, width, rate) = capture(args.seconds)
            with args.wav.open('xb') as handle, wave.open(handle, 'wb') as output:
                output.setparams((channels, width, rate, 0, 'NONE', 'not compressed'))
                output.writeframes(pcm)
        else:
            dry, wet, off, on = (read_wav(getattr(args, key))
                                 for key in ('stimulus', 'host_nam', 'bypass', 'enabled'))
            report = {}
            for channel, name in enumerate(('left', 'right')):
                report[name] = dict(bypass_vs_stimulus=compare(off[:, channel], dry[:, channel]),
                                    enabled_vs_host_nam=compare(on[:, channel], wet[:, channel]),
                                    enabled_vs_stimulus=compare(on[:, channel], dry[:, channel]))
            print(json.dumps(report, indent=2))
    except (OSError, ValueError, wave.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
