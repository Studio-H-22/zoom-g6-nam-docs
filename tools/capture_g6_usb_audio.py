"""Capture a short WAV from the Zoom G6 USB recording endpoint on Windows."""

import argparse
import ctypes as c
import math
import struct
import time
import wave
from pathlib import Path


class WaveInCaps(c.Structure):
    _fields_ = [('manufacturer', c.c_uint16), ('product', c.c_uint16),
                ('driver_version', c.c_uint32), ('name', c.c_wchar * 32),
                ('formats', c.c_uint32), ('channels', c.c_uint16), ('reserved', c.c_uint16)]


class WaveFormat(c.Structure):
    _fields_ = [('tag', c.c_uint16), ('channels', c.c_uint16),
                ('sample_rate', c.c_uint32), ('bytes_per_second', c.c_uint32),
                ('frame_bytes', c.c_uint16), ('bits', c.c_uint16), ('extra', c.c_uint16)]


class WaveHeader(c.Structure):
    _fields_ = [('data', c.c_void_p), ('capacity', c.c_uint32), ('recorded', c.c_uint32),
                ('user', c.c_size_t), ('flags', c.c_uint32), ('loops', c.c_uint32),
                ('next', c.c_void_p), ('reserved', c.c_size_t)]


def check(status, operation):
    if status:
        raise OSError(f'{operation} failed (WinMM code {status})')


def capture(seconds):
    api = c.WinDLL('winmm')
    api.waveInGetDevCapsW.argtypes = (c.c_size_t, c.POINTER(WaveInCaps), c.c_uint)
    api.waveInOpen.argtypes = (c.POINTER(c.c_void_p), c.c_uint, c.POINTER(WaveFormat),
                              c.c_size_t, c.c_size_t, c.c_uint32)
    for name in ('waveInPrepareHeader', 'waveInAddBuffer', 'waveInUnprepareHeader'):
        getattr(api, name).argtypes = (c.c_void_p, c.POINTER(WaveHeader), c.c_uint)
    for name in ('waveInStart', 'waveInReset', 'waveInClose'):
        getattr(api, name).argtypes = (c.c_void_p,)
    choices = []
    for index in range(api.waveInGetNumDevs()):
        info = WaveInCaps()
        check(api.waveInGetDevCapsW(index, c.byref(info), c.sizeof(info)), 'Read input details')
        if 'zoom g6' in info.name.casefold():
            choices.append((index, info.name))
    if not choices:
        raise OSError('No Zoom G6 USB recording input found')
    if len(choices) > 1:
        raise OSError(f'Found {len(choices)} Zoom G6 USB recording inputs; selection is ambiguous')
    index, name = choices[0]
    rate, channels, width = 44100, 2, 2
    frame_bytes = channels * width
    fmt = WaveFormat(1, channels, rate, rate * frame_bytes, frame_bytes, width * 8, 0)
    buffer = c.create_string_buffer(round(rate * seconds) * frame_bytes)
    header = WaveHeader(data=c.addressof(buffer), capacity=len(buffer))
    handle = c.c_void_p()
    check(api.waveInOpen(c.byref(handle), index, c.byref(fmt), 0, 0, 0), f'Open {name}')
    prepared = False
    try:
        check(api.waveInPrepareHeader(handle, c.byref(header), c.sizeof(header)), 'Prepare audio buffer')
        prepared = True
        check(api.waveInAddBuffer(handle, c.byref(header), c.sizeof(header)), 'Queue audio buffer')
        check(api.waveInStart(handle), 'Start audio capture')
        print(f'RECORDING {name} for {seconds:g} seconds', flush=True)
        deadline = time.monotonic() + seconds + 4
        while not header.flags & 1 and time.monotonic() < deadline:
            time.sleep(0.05)
        if not header.flags & 1 or header.recorded != header.capacity:
            raise OSError('The G6 did not return a full recording')
        return bytes(buffer), (channels, width, rate)
    finally:
        api.waveInReset(handle)
        if prepared:
            api.waveInUnprepareHeader(handle, c.byref(header), c.sizeof(header))
        api.waveInClose(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--seconds', type=float, default=10)
    args = parser.parse_args()
    if not 0.25 <= args.seconds <= 60:
        parser.error('Duration must be 0.25 to 60 seconds')
    try:
        if args.destination.exists():
            raise OSError('Choose a new recording filename')
        pcm, (channels, width, rate) = capture(args.seconds)
        with args.destination.open('xb') as handle, wave.open(handle, 'wb') as output:
            output.setparams((channels, width, rate, 0, 'NONE', 'not compressed'))
            output.writeframes(pcm)
    except OSError as exc:
        parser.error(str(exc))
    values = [sample for sample, in struct.iter_unpack('<h', pcm)]
    peak = max(map(abs, values)) / 32768
    rms = math.sqrt(sum(sample * sample for sample in values) / len(values)) / 32768
    print(f'{len(values) // channels} stereo frames, peak={peak:.5f}, RMS={rms:.5f}')


if __name__ == '__main__':
    main()
