"""Native C file transaction checks with injected read/close failures. No device."""
import argparse
import ctypes as c
import hashlib
import json
from pathlib import Path
from pack_model import pack
from test_packed_model import Model, Workspace, GuardedModel, GuardedWorkspace

Open = c.CFUNCTYPE(c.c_int, c.c_void_p, c.POINTER(c.c_uint32), c.c_char_p, c.c_uint32, c.c_uint32)
Read = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_uint32, c.c_void_p, c.c_uint32, c.POINTER(c.c_uint32))
Close = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_uint32)


class Ops(c.Structure):
    _fields_ = [('open', Open), ('read', Read), ('close', Close)]


def checks(dll, models):
    lib = c.CDLL(str(dll.resolve()))
    load = lib.g6_packed_file_load
    load.argtypes = [c.POINTER(Ops), c.c_void_p, c.c_char_p, c.POINTER(Workspace),
                     c.POINTER(Model), c.POINTER(c.c_size_t)]
    load.restype = c.c_int
    results = []

    def case(name, data, expected=0, chunk=128, read_error=None, close_error=False,
             open_error=False, oversize_count=False, file_name=b'A2L.g6nam', null_ops=False):
        w, out = GuardedWorkspace(), GuardedModel()
        c.memset(c.addressof(w), 0xa5, c.sizeof(w))
        c.memset(c.addressof(out), 0x5a, c.sizeof(out))
        old = bytes(out.model)
        state = dict(opens=0, reads=0, closes=0, pos=0, requested=0, errors=[])

        @Open
        def op(ctx, handle, path, mode, flags):
            if (ctx, path, mode, flags) != (0x1234, file_name, 0, 0):
                state['errors'].append('open ABI')
            state['opens'] += 1
            handle[0] = 0x12345678
            return -1 if open_error else 0

        @Read
        def rd(ctx, handle, dest, request, actual):
            if ctx != 0x1234 or handle != 0x12345678 or not 0 < request <= 128:
                state['errors'].append('read ABI/bounds')
            state['reads'] += 1
            state['requested'] += request
            if state['closes']:
                state['errors'].append('read after close')
            if read_error is not None and state['pos'] >= read_error:
                return -7
            if oversize_count:
                actual[0] = request + 1
                return 0
            n = min(chunk, request, len(data) - state['pos'])
            if n:
                c.memmove(dest, data[state['pos']:state['pos']+n], n)
            actual[0] = n
            state['pos'] += n
            return 0

        @Close
        def cl(ctx, handle):
            state['closes'] += 1
            if ctx != 0x1234 or handle != 0x12345678 or bytes(out.model) != old:
                state['errors'].append('close ABI or early commit')
            return -9 if close_error else 0

        ops, offset = Ops(op, rd, cl), c.c_size_t(999)
        status = load(None if null_ops else c.byref(ops), 0x1234, file_name,
                      c.byref(w.workspace), c.byref(out.model), c.byref(offset))
        assert status == expected, (name, status, expected)
        assert not state['errors'], (name, state)
        assert state['closes'] == (1 if state['opens'] and not open_error else 0), (name, state)
        assert state['pos'] <= 7517, (name, state)
        if status:
            assert bytes(out.model) == old, name
        else:
            assert bytes(out.model.weights) == data[32:] and out.model.sample_rate in (44100, 48000)
            assert state['pos'] == len(data) and state['closes'] == 1
        assert bytes(w.before) == bytes(w.after) == b'\xa5' * 32
        assert bytes(out.before) == bytes(out.after) == b'\x5a' * 32
        results.append(dict(case=name, status=status, parser_offset=offset.value,
                            output_unchanged_on_failure=bool(status), **state))

    for model in models:
        packet, _ = pack(model)
        for chunk in (1, 3, 127, 128):
            case(model.stem + '_chunk_' + str(chunk), packet, chunk=chunk)
    packet, report = pack(models[0])
    case('missing_file', packet, -2, open_error=True)
    case('close_failure_valid_packet', packet, -2, close_error=True)
    case('first_read_failure', packet, -2, read_error=0)
    case('middle_read_failure', packet, -2, read_error=1024)
    case('EOF_probe_failure', packet, -2, read_error=7516, chunk=1)
    case('invalid_actual_count', packet, -2, oversize_count=True)
    for size in (0, 1, 31, 32, 1024, 7515):
        case('truncated_' + str(size), packet[:size], -2)
    case('one_trailing_byte', packet + b'X', -3)
    case('unbounded_trailing_data', packet + b'X'*10000, -3)
    corrupt = bytearray(packet)
    corrupt[100] ^= 1
    case('payload_CRC', bytes(corrupt), -3)
    case('bad_CRC_and_failed_close', bytes(corrupt), -2, close_error=True)
    case('null_name', packet, -1, file_name=None)
    case('empty_name', packet, -1, file_name=b'')
    case('null_ops', packet, -1, null_ops=True)
    case('name_one_byte', packet, file_name=b'A')
    case('name_twelve_bytes', packet, file_name=b'ABCDEF.g6nam')
    case('name_thirteen_bytes', packet, -1, file_name=b'ABCDEFG.g6nam')
    case('host_path_is_not_resource_name', packet, -1, file_name=b'D:/models/amp.g6nam')
    return dict(passed=True, cases=len(results), results=results,
                source_model_sha256=report['model_source_sha256'],
                dll_sha256=hashlib.sha256(dll.read_bytes()).hexdigest(),
                physical_device_test=False, stock_DSP_execution=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dll', type=Path)
    p.add_argument('report', type=Path)
    p.add_argument('models', type=Path, nargs='+')
    args = p.parse_args()
    result = checks(args.dll, args.models)
    args.report.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(f"PASS: {result['cases']} native C buffered-file/transaction cases; no device access")
