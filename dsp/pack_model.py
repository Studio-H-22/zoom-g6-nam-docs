"""Validate a supported A2 Lite NAM and prepare a lossless data packet locally.

Does not change sample rate, retrain a capture, send USB or install firmware.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import zlib
from export_model import load_weights

HEADER = struct.Struct('<8sHH5I')
MAGIC = b'G6A2LIT\0'
TOTAL = 7516


def pack(model):
    weights, rate, source_hash, weights_hash = load_weights(model)
    payload = struct.pack('<1871f', *weights)
    prefix = struct.pack('<8sHH4I', MAGIC, 1, 32, rate, 1871, 7484, zlib.crc32(payload))
    packet = prefix + struct.pack('<I', zlib.crc32(prefix)) + payload
    report = inspect(packet)
    if report['weights_sha256'] != weights_hash:
        raise AssertionError('Packet changed the source float32 weights')
    return packet, dict(**report, model_source_sha256=source_hash)


def inspect(packet):
    if len(packet) != TOTAL:
        raise ValueError('Expected exactly 7516 packed model bytes')
    magic, version, size, rate, count, length, payload_crc, header_crc = HEADER.unpack_from(packet)
    if (magic != MAGIC or version != 1 or size != 32 or rate not in (44100, 48000)
            or count != 1871 or length != 7484):
        raise ValueError('Unsupported model packet header')
    if zlib.crc32(packet[:28]) != header_crc or zlib.crc32(packet[32:]) != payload_crc:
        raise ValueError('Model packet CRC mismatch')
    if not all(math.isfinite(x) for x in struct.unpack('<1871f', packet[32:])):
        raise ValueError('Non-finite model weight')
    return dict(format='G6 A2 Lite lossless model data v1', bytes=len(packet),
                model_rate=rate, weight_count=count, sha256=hashlib.sha256(packet).hexdigest(),
                weights_crc32=payload_crc,
                weights_sha256=hashlib.sha256(packet[32:]).hexdigest(),
                device_transfer_implemented=False, physical_loading_verified=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('model', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    try:
        packet, result = pack(args.model)
        if args.output.suffix.lower() != '.g6nam' or args.model.resolve() == args.output.resolve():
            raise ValueError('Output must be a new .g6nam file, separate from the original NAM')
        with args.output.open('xb') as stream:
            stream.write(packet)
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        p.exit(1, 'Model preparation failed: ' + str(exc) + '\n')
    print(json.dumps(result, indent=2))
