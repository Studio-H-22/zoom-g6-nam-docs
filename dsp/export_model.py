"""Prepare a verified A2 Lite snapshot as C99 weights or a standalone SD model.

No resampling, training or device access. The adjacent shape signature pins
the supported architecture to the upstream reference used to test this kernel.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

SIGNATURE = Path(__file__).with_name('a2_lite_shape.json')

def load_weights(path):
    raw = path.read_bytes()
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError('Model exceeds the 16 MiB import limit')
    root = json.loads(raw)
    if not isinstance(root, dict):
        raise ValueError('Expected a NAM model object')
    model = root
    if root.get('architecture') == 'SlimmableContainer':
        entries = root['config']['submodels']
        if not isinstance(entries, list) or not 1 <= len(entries) <= 16:
            raise ValueError('Expected 1 to 16 submodels')
        bounds = [x['max_value'] for x in entries]
        if any(type(x) not in (int, float) or not math.isfinite(x) for x in bounds):
            raise ValueError('Invalid container bounds')
        if bounds != sorted(bounds) or len(set(bounds)) != len(bounds):
            raise ValueError('Unordered container bounds')
        model = entries[0]['model']
    if not isinstance(model, dict):
        raise ValueError('Expected a NAM submodel object')
    if model.get('version') != '0.7.0':
        raise ValueError('Only NAM model version 0.7.0 has been verified')
    if model.get('architecture') != 'WaveNet' or model.get('config') != json.loads(SIGNATURE.read_text()):
        raise ValueError('Unsupported topology: exact verified A2 Lite shape required')
    rate = model.get('sample_rate', root.get('sample_rate'))
    if model is not root and 'sample_rate' in root and rate != root['sample_rate']:
        raise ValueError('Container/submodel sample-rate mismatch')
    if type(rate) not in (int, float) or not math.isfinite(rate) or rate not in (44100, 48000):
        raise ValueError('A known 44100 or 48000 Hz model rate is required')
    values = model['weights']
    if not isinstance(values, list) or len(values) != 1871:
        raise ValueError('Expected exactly 1871 A2 Lite weights')
    packed = bytearray()
    for value in values:
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError('Weights must be finite numbers')
        try:
            packed.extend(struct.pack('<f', value))
        except (OverflowError, struct.error):
            raise ValueError('Weight cannot be represented as float32') from None
    floats = struct.unpack('<1871f', packed)
    if not all(math.isfinite(x) for x in floats):
        raise ValueError('Non-finite float32 weights')
    return floats, int(rate), hashlib.sha256(raw).hexdigest(), hashlib.sha256(packed).hexdigest()

def export(path, output, sd_model=False):
    weights, rate, source_hash, weights_hash = load_weights(path)
    if sd_model:
        if output.suffix.lower() != '.nam':
            raise ValueError('SD model output must use the .nam extension')
        model = {'version': '0.7.0', 'architecture': 'WaveNet',
                 'config': json.loads(SIGNATURE.read_text()), 'sample_rate': rate,
                 'weights': weights}
        with output.open('x', encoding='ascii') as stream:
            json.dump(model, stream, separators=(',', ':'))
            stream.write('\n')
        return {'format': 'A2 Lite standalone .nam', 'rate': rate, 'weight_count': len(weights),
                'source_sha256': source_hash, 'weights_sha256': weights_hash,
                'device_installable': False}
    rows = [', '.join(x.hex() + 'f' for x in weights[i:i+4]) for i in range(0,1871,4)]
    source = ('/* Generated A2 Lite weights. Model rate is preserved; no conversion performed. */\n'
              f'/* Input SHA-256: {source_hash}; float32 weights SHA-256: {weights_hash} */\n'
              f'const unsigned g6_a2_model_rate = {rate}u;\n'
              'const float g6_a2_model_weights[1871] = {\n    '+',\n    '.join(rows)+'\n};\n')
    # All validation is complete before the first output write.
    output.write_text(source, encoding='ascii')
    return {'rate': rate, 'weight_count': len(weights), 'float32_bytes': 7484,
            'source_sha256': source_hash, 'weights_sha256': weights_hash,
            'device_installable': False}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--sd-model', action='store_true',
                        help='write a new standalone .nam file for the prototype model reader')
    args = parser.parse_args()
    try:
        if args.model.resolve() == args.output.resolve():
            raise ValueError('Output must not overwrite the input model')
        print(json.dumps(export(args.model, args.output, args.sd_model), indent=2))
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        parser.exit(1, 'Export failed: '+str(exc)+'\n')

if __name__ == '__main__':
    main()
