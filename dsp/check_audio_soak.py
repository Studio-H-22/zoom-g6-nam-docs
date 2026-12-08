"""Find return-silence candidates in a simultaneous dry/return PCM WAV.

Use continuous, representative input and RMS thresholds determined in a
separate calibration. A clean scan alone cannot establish absence of resets,
glitches, dry-path failures or physical G6 execution.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import wave

import numpy as np

from measure_loopback_latency import stereo_pcm


def window_power(channel, frames):
    sums = np.empty(len(channel) + 1)
    sums[0] = 0
    np.cumsum(channel * channel, out=sums[1:])
    return (sums[frames:] - sums[:-frames]) / frames


def scan(path, delay, start, frames, dry_dbfs, return_dbfs, window=16):
    if delay < 0 or start < 0 or frames < window or not 1 <= window <= 4096:
        raise ValueError('Expected nonnegative delay/start and at least one full window')
    if not all(math.isfinite(db) and -100 <= db < 0 for db in (dry_dbfs, return_dbfs)):
        raise ValueError('Use independently calibrated RMS thresholds between -100 and 0 dBFS')
    dry_threshold = 10 ** (dry_dbfs / 10)
    return_threshold = 10 ** (return_dbfs / 10)
    active_windows = events = longest = 0
    spans = []
    pending = None
    windows = frames - window + 1

    def finish(left, right):
        nonlocal events, longest
        events += 1
        longest = max(longest, right - left)
        if len(spans) < 50:
            spans.append(dict(first_window_frame=start + left, window_count=right - left))

    with wave.open(str(path), 'rb') as recording:
        rate, width = recording.getframerate(), recording.getsampwidth()
        if recording.getnchannels() != 2 or width not in (2, 3, 4) or not 8000 <= rate <= 384000:
            raise ValueError('Expected stereo 16-, 24- or 32-bit integer PCM WAV')
        if delay > rate or start + delay + frames > recording.getnframes():
            raise ValueError('The complete interval and return delay (up to 1 s) must be recorded')

        for offset in range(0, windows, 65536):
            count = min(65536, windows - offset)
            read_frames = count + window - 1 + delay
            recording.setpos(start + offset)
            raw = recording.readframes(read_frames)
            if len(raw) != read_frames * width * 2:
                raise ValueError('Truncated WAV sample data')
            samples = stereo_pcm(raw, width)
            active = window_power(samples[:count + window - 1, 0], window) >= dry_threshold
            quiet = window_power(samples[delay:, 1], window) <= return_threshold
            active_windows += int(np.count_nonzero(active))
            # Keep an open run across reads. The trailing False gives each
            # chunk a provisional end, including a run ending at its boundary.
            changes = np.flatnonzero(np.diff(np.r_[pending is not None, active & quiet, False]))
            if pending is not None:
                changes = np.r_[pending - offset, changes]
            pending = None
            for left, right in changes.reshape(-1, 2):
                if right == count:
                    pending = offset + int(left)
                else:
                    finish(offset + int(left), offset + int(right))
        if pending is not None:
            finish(pending, windows)

    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(recording_sha256=digest, sample_rate_hz=rate, start_frame=start,
                delay_frames=delay, duration_seconds=frames / rate, covers_30_minutes=frames >= rate * 1800,
                window_frames=window, dry_threshold_dbfs=dry_dbfs, return_threshold_dbfs=return_dbfs,
                windows=windows, active_dry_windows=active_windows,
                dry_active_fraction=active_windows / windows, candidate_events=events,
                longest_consecutive_candidate_windows=longest, first_candidate_spans=spans,
                physical_device_identity_verified=False, reset_status_verified=False,
                scope='Low return RMS while aligned dry is active; all offsets are dry-window starts')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav', type=Path)
    parser.add_argument('--delay', type=int, required=True, help='Calibrated return delay in frames')
    parser.add_argument('--start', type=int, required=True, help='Dry start frame after warm-up')
    parser.add_argument('--frames', type=int, required=True)
    parser.add_argument('--dry-dbfs', type=float, required=True)
    parser.add_argument('--return-dbfs', type=float, required=True)
    parser.add_argument('--window', type=int, default=16)
    args = parser.parse_args()
    try:
        print(json.dumps(scan(args.wav, args.delay, args.start, args.frames,
                              args.dry_dbfs, args.return_dbfs, args.window), indent=2))
    except (OSError, ValueError, wave.Error, EOFError) as exc:
        parser.error(str(exc))
