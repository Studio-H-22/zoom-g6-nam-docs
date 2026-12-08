"""Host DLL integration test: python test_nam_loader.py loader.dll A2.nam.

Build DLL from nam_loader.c with GCC C99. Tests real capture import, exact
float32 weights, topology validation, JSON bounds, I/O errors and transactionality.
No device access. This test deliberately exercises malformed model input.
"""
import argparse
import copy
import ctypes as C
import json
import random
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

from export_model import export

class Model(C.Structure):
    _fields_ = [('weights', C.c_float * 1871), ('sample_rate', C.c_uint)]

class Workspace(C.Structure):
    _fields_ = [('staged', Model), ('seen', C.c_ubyte * 512),
               ('flags', C.c_uint * 2), ('counts', C.c_uint * 2),
               ('rates', C.c_uint * 2), ('config_nodes', C.c_uint),
               ('bounds', C.c_double * 16), ('bound_seen', C.c_uint),
               ('models_seen', C.c_uint), ('submodels', C.c_uint),
               ('architecture', C.c_uint), ('container', C.c_uint),
               ('config_kind', C.c_uint)]

class GuardedWorkspace(C.Structure):
    _fields_ = [('before', C.c_uint64 * 8), ('value', Workspace), ('after', C.c_uint64 * 8)]

class GuardedModel(C.Structure):
    _fields_ = [('before', C.c_uint64 * 8), ('value', Model), ('after', C.c_uint64 * 8)]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dll', type=Path)
    parser.add_argument('model', type=Path)
    args = parser.parse_args()
    dll = C.CDLL(str(args.dll.resolve()))
    load = dll.a2nam_load_memory
    load.argtypes = [C.c_char_p, C.c_size_t, C.POINTER(Workspace), C.POINTER(Model), C.POINTER(C.c_size_t)]
    load.restype = C.c_int
    w, out = GuardedWorkspace(), GuardedModel()
    C.memset(C.byref(w), 0xa7, C.sizeof(w))
    C.memset(C.byref(out), 0x5b, C.sizeof(out))
    guards = [bytes(w.before), bytes(w.after), bytes(out.before), bytes(out.after)]
    raw = args.model.read_bytes()
    root = json.loads(raw)
    lite = root['config']['submodels'][0]['model']
    expected = struct.pack('<1871f', *lite['weights'])
    cases = 0

    def run(data, valid=False, rate=48000):
        nonlocal cases
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
        before = bytes(out.value)
        offset = C.c_size_t()
        result = load(data, len(data), C.byref(w.value), C.byref(out.value), C.byref(offset))
        assert [bytes(w.before), bytes(w.after), bytes(out.before), bytes(out.after)] == guards
        if valid:
            assert result == 0, (result, offset.value, data[max(0, offset.value-100):offset.value+20])
            assert bytes(out.value.weights) == expected and out.value.sample_rate == rate
        else:
            assert result < 0, 'Malformed/unsupported input accepted'
            assert bytes(out.value) == before, 'Failed import changed destination'
        cases += 1

    run(raw, True)
    run(lite, True)
    with TemporaryDirectory(dir=args.dll.resolve().parent) as directory:
        folder = Path(directory)
        standalone = folder / 'lite.nam'
        standalone.write_text(json.dumps(lite), encoding='utf-8')
        for index, source in enumerate((args.model, standalone)):
            prepared = folder / f'prepared-{index}.nam'
            export(source, prepared, sd_model=True)
            run(prepared.read_bytes(), True)
    # Object order and whitespace must not affect recognition.
    def shuffled(value):
        if isinstance(value, dict):
            items = list(value.items()); random.Random(len(items)).shuffle(items)
            return {k: shuffled(v) for k, v in items}
        if isinstance(value, list):
            return [shuffled(v) for v in value]
        return value
    run(shuffled(root), True)
    child = copy.deepcopy(lite); child['sample_rate'] = 44100
    run(child, True, 44100)
    inherited = copy.deepcopy(root); del inherited['config']['submodels'][0]['model']['sample_rate']
    run(inherited, True)
    metadata = copy.deepcopy(lite)
    metadata['metadata'] = {'name': 'Árvíztűrő 🎸', 'long': 'x' * 5000, 'nested': [True, False, None]}
    run(metadata, True)
    escaped = json.dumps(lite, ensure_ascii=True).encode().replace(b'"architecture"', b'"\\u0061rchitecture"')
    run(escaped, True)

    for key in ('version', 'architecture', 'config', 'weights', 'sample_rate'):
        bad = copy.deepcopy(lite); del bad[key]; run(bad)
    for field, value in [('version', '0.6.0'), ('architecture', 'LSTM'), ('sample_rate', 96000), ('sample_rate', True)]:
        bad = copy.deepcopy(lite); bad[field] = value; run(bad)
    for weights in (lite['weights'][:-1], lite['weights'] + [0], [True] * 1871,
                    [1e39] * 1871, [float('nan')] * 1871):
        bad = copy.deepcopy(lite); bad['weights'] = weights; run(bad)
    for key, value in [('channels', 8), ('kernel_sizes', [6] * 23), ('activation', []), ('new_field', 1)]:
        bad = copy.deepcopy(lite); bad['config']['layers'][0][key] = value; run(bad)
    bad = copy.deepcopy(lite); del bad['config']['head_scale']; run(bad)
    bad = copy.deepcopy(root); bad['sample_rate'] = 44100; run(bad)
    bad = copy.deepcopy(root); bad['config']['submodels'][1]['max_value'] = 0.5; run(bad)
    bad = copy.deepcopy(root); bad['config']['submodels'].reverse(); run(bad)
    bad = copy.deepcopy(root); bad['config']['submodels'] = []; run(bad)
    bad = copy.deepcopy(root); bad['weights'] = [0]; run(bad)
    # Duplicate core keys and schema members; escaped paths cannot spoof nodes.
    direct = json.dumps(lite, separators=(',', ':')).encode()
    run(b'{"version":"0.7.0",' + direct[1:])
    run(direct.replace(b'"channels":3', b'"channels":3,"channels":3', 1))
    run(direct.replace(b'"config":', b'"config~1spoof":', 1))
    for data in (raw[:-1], raw[:400], raw + b'x', b'[]', b'{}', b'{"x":01}',
                 b'{"x":1.}', b'{"x":+1}', b'{"x":1e}', b'{"x":"\xff"}',
                 b'{"x":"\\ud800"}', b'{"x":"\\udc00"}', b'{"x":"\\u0000"}',
                 b'{"x":"\xc0\xaf"}', b'[' * 18 + b']' * 18):
        run(data)
    for cut in range(0, len(direct), max(1, len(direct)//40)):
        run(direct[:cut])

    # A failing storage reader must not commit even partially parsed weights.
    reader_type = C.CFUNCTYPE(C.c_int, C.c_void_p)
    count = 0
    @reader_type
    def broken_reader(_):
        nonlocal count
        count += 1
        return raw[count-1] if count <= 300 else -2
    stream = dll.a2nam_load
    stream.argtypes = [reader_type, C.c_void_p, C.POINTER(Workspace), C.POINTER(Model), C.POINTER(C.c_size_t)]
    stream.restype = C.c_int
    before = bytes(out.value); offset = C.c_size_t()
    assert stream(broken_reader, None, C.byref(w.value), C.byref(out.value), C.byref(offset)) == -2
    assert bytes(out.value) == before and count == 301
    # Intentional destination/workspace alias is rejected before modification.
    before = bytes(w.value)
    assert load(raw, len(raw), C.byref(w.value), C.byref(w.value.staged), C.byref(offset)) == -1
    assert bytes(w.value) == before
    print(f'PASS {cases} model/JSON cases; exact real A2 weights, key ordering, bounds, UTF-8, I/O failure, unchanged destination; workspace_bytes={C.sizeof(Workspace)}')

if __name__ == '__main__':
    main()
