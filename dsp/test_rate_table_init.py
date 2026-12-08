"""Compare init-time C coefficients with the existing Python/libm generator.

Usage: python test_rate_table_init.py compiled_test_library.dll report.json
This checks coefficients, normalization and bounds, not G6 execution/timing.
"""
import argparse
import ctypes as C
import json
from pathlib import Path
from generate_rate_tables import table, TAPS


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('library',type=Path)
    p.add_argument('report',type=Path)
    args=p.parse_args()
    if args.library.resolve()==args.report.resolve():
        p.error('Report must not overwrite library')
    lib=C.CDLL(str(args.library.resolve()))
    generate=lib.g6_rate_table_generate
    generate.argtypes=[C.POINTER(C.c_float),C.c_size_t,C.c_uint,C.c_uint]
    generate.restype=C.c_int
    results=[]
    for up,down in ((160,147),(147,160)):
        n=up*TAPS
        storage=(C.c_float*(n+2))(*([123.25]*(n+2)))
        pointer=C.cast(C.byref(storage,4),C.POINTER(C.c_float))
        original=bytes(storage)
        for capacity,u,d in ((n-1,up,down),(n,0,147),(n,147,147),(n,160,160)):
            assert generate(pointer,capacity,u,d)==-1
            assert bytes(storage)==original
        assert generate(None,n,up,down)==-1
        assert generate(pointer,n,up,down)==0
        assert storage[0]==storage[n+1]==123.25
        reference=table(up,down)
        error=max(abs(pointer[i]-reference[i]) for i in range(n))
        norm=max(abs(sum(pointer[j*TAPS+k] for k in range(TAPS))-1) for j in range(up))
        # This is far below float accumulation error in the audio FIR.
        assert error<1e-10,(up,error)
        assert norm<1e-6,(up,norm)
        results.append(dict(up=up,down=down,coefficients=n,
                            max_coefficient_error=error,max_phase_dc_error=norm))
    args.report.write_text(json.dumps(dict(cases=results,
        limitations=['Native host execution only; C674x speed and integration unverified.']),indent=2)+'\n',encoding='utf-8')
    print('PASS both init-time FIR tables vs Python/libm, phase normalization, invalid input, guard bytes')
