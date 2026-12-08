"""Cross-language packet checks; malformed input must preserve output/guards."""
import argparse
import ctypes as c
import hashlib
import json
from pathlib import Path
import struct
import zlib
from pack_model import pack, inspect
from export_model import load_weights


class Model(c.Structure):
    _fields_ = [('weights', c.c_float * 1871), ('sample_rate', c.c_uint)]


class Workspace(c.Structure):
    _fields_ = [('staged', Model), ('seen', c.c_ubyte * 512),
                ('flags', c.c_uint * 2), ('counts', c.c_uint * 2), ('rates', c.c_uint * 2),
                ('config_nodes', c.c_uint), ('bounds', c.c_double * 16),
                ('bound_seen', c.c_uint), ('models_seen', c.c_uint), ('submodels', c.c_uint),
                ('architecture', c.c_uint), ('container', c.c_uint), ('config_kind', c.c_uint)]


class GuardedModel(c.Structure):
    _fields_ = [('before', c.c_ubyte * 32), ('model', Model), ('after', c.c_ubyte * 32)]


class GuardedWorkspace(c.Structure):
    _fields_ = [('before', c.c_ubyte * 32), ('workspace', Workspace), ('after', c.c_ubyte * 32)]


def checks(dll_path, models):
    lib = c.CDLL(str(dll_path.resolve()))
    memory = lib.a2packed_load_memory
    memory.argtypes = [c.c_void_p, c.c_size_t, c.POINTER(Workspace), c.POINTER(Model), c.POINTER(c.c_size_t)]
    memory.restype = c.c_int
    Reader = c.CFUNCTYPE(c.c_int, c.c_void_p)
    stream = lib.a2packed_load
    stream.argtypes = [Reader, c.c_void_p, c.POINTER(Workspace), c.POINTER(Model), c.POINTER(c.c_size_t)]
    stream.restype = c.c_int
    results = []

    def objects():
        w, out = GuardedWorkspace(), GuardedModel()
        c.memset(c.addressof(w), 0xa5, c.sizeof(w))
        c.memset(c.addressof(out), 0x5a, c.sizeof(out))
        return w, out

    def guards(w, out):
        assert bytes(w.before) == bytes(w.after) == bytes([0xa5]) * 32
        assert bytes(out.before) == bytes(out.after) == bytes([0x5a]) * 32

    def reject(name, raw, expected=None):
        w, out = objects()
        old = bytes(out.model)
        buf, offset = c.create_string_buffer(raw), c.c_size_t(999)
        status = memory(buf, len(raw), c.byref(w.workspace), c.byref(out.model), c.byref(offset))
        assert status < 0 and (expected is None or status == expected), (name, status)
        assert bytes(out.model) == old, name
        guards(w, out)
        results.append(dict(case=name, rejected=True, output_unchanged=True))

    packets = []
    for path in models:
        packet, report = pack(path)
        weights, rate, _, whash = load_weights(path)
        w, out = objects()
        offset, buf = c.c_size_t(), c.create_string_buffer(packet)
        assert memory(buf, len(packet), c.byref(w.workspace), c.byref(out.model), c.byref(offset)) == 0
        assert out.model.sample_rate == rate
        assert bytes(out.model.weights) == struct.pack('<1871f', *weights)
        assert hashlib.sha256(bytes(out.model.weights)).hexdigest() == whash
        guards(w, out)
        packets.append(packet)
        results.append(dict(case='real_model_' + str(rate), weights_exact=True, model_sha256=report['model_source_sha256']))

    packet = packets[0]
    for i in range(32):
        broken = bytearray(packet)
        broken[i] ^= 1
        reject(f'header_byte_{i}', bytes(broken))
    for i in (32, 33, 100, 1024, 4095, 7480, 7515):
        broken = bytearray(packet)
        broken[i] ^= 1
        reject(f'payload_byte_{i}', bytes(broken), -3)
    for n in (0, 1, 7, 31, 32, 100, 7515):
        reject(f'truncated_{n}', packet[:n], -2)
    reject('trailing_byte', packet + b'X', -3)

    def seal(raw):
        struct.pack_into('<I', raw, 24, zlib.crc32(raw[32:]))
        struct.pack_into('<I', raw, 28, zlib.crc32(raw[:28]))
        return bytes(raw)

    for bits in (0x7f800000, 0xff800000, 0x7fc12345):
        broken = bytearray(packet)
        struct.pack_into('<I', broken, 32, bits)
        raw = seal(broken)
        try:
            inspect(raw)
        except ValueError:
            pass
        else:
            raise AssertionError('Python accepted non-finite weight')
        reject(f'nonfinite_crc_valid_{bits:x}', raw, -3)
    broken = bytearray(packet)
    struct.pack_into('<I', broken, 12, 96000)
    reject('unsupported_rate_crc_valid', seal(broken), -3)

    for fail_at in (0, 8, 31, 32, 100, 7515, 7516):
        w, out = objects()
        previous, position = bytes(out.model), [0]
        def read_byte(_):
            if position[0] == fail_at:
                return -2
            if position[0] == len(packet):
                return -1
            value = packet[position[0]]
            position[0] += 1
            return value
        callback = Reader(read_byte)
        offset = c.c_size_t()
        assert stream(callback, None, c.byref(w.workspace), c.byref(out.model), c.byref(offset)) == -2
        assert bytes(out.model) == previous
        guards(w, out)
        results.append(dict(case=f'io_error_at_{fail_at}', rejected=True, output_unchanged=True))

    w, out = objects()
    before = bytes(w)
    buf, offset = c.create_string_buffer(packet), c.c_size_t()
    overlapping = c.cast(c.byref(w.workspace), c.POINTER(Model))
    assert memory(buf, len(packet), c.byref(w.workspace), overlapping, c.byref(offset)) == -1
    assert bytes(w) == before
    assert memory(None, len(packet), c.byref(w.workspace), c.byref(out.model), c.byref(offset)) == -1
    results.extend([dict(case='overlapping_destination', rejected=True), dict(case='null_input', rejected=True)])
    return dict(format='packed A2 Lite v1', cases=results, passed=len(results),
                exact_packet_bytes=len(packet), workspace_bytes=c.sizeof(Workspace),
                physical_device_test=False, device_write_commands_sent=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dll', type=Path)
    p.add_argument('model', nargs='+', type=Path)
    p.add_argument('--report', type=Path, required=True)
    args = p.parse_args()
    result = checks(args.dll, args.model)
    args.report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f"PASS {result['passed']} Python/C loader cases; exact weights; rejected data preserve output")
