"""Generate normalized, causal 80-tap Blackman-windowed sinc polyphase tables."""
import argparse
import math
import struct
from pathlib import Path

TAPS=80
def table(up,down):
    cutoff=0.90*min(1.0,up/down)
    result=[]
    for phase in range(up):
        values=[]
        for k in range(TAPS):
            t=k+phase/up-(TAPS-1)/2
            window=0 if abs(t)>(TAPS-1)/2 else 0.42+0.5*math.cos(2*math.pi*t/(TAPS-1))+0.08*math.cos(4*math.pi*t/(TAPS-1))
            x=cutoff*t
            values.append(cutoff*(1 if x==0 else math.sin(math.pi*x)/(math.pi*x))*window)
        norm=sum(values)
        result.extend(struct.unpack('<f',struct.pack('<f',v/norm))[0] for v in values)
    return result

def generate(path):
    text='/* Generated normalized 80-tap polyphase FIR tables. */\n'
    for up,down in ((160,147),(147,160)):
        values=table(up,down)
        text+=f'const float g6_rate_{up}_{down}[{len(values)}] = {{\n'
        for i in range(0,len(values),4):text+='    '+', '.join(v.hex()+'f' for v in values[i:i+4])+',\n'
        text+='};\n'
    path.write_text(text,encoding='ascii')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output_c',type=Path)
    generate(p.parse_args().output_c)
