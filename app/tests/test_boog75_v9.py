import pytest
from tools.boog75_analyze_trace import analyze

def trace_frame(cmd,direction='TX',bad=False):
    b=bytearray(64);b[1]=cmd;b[3]=10;b[7]=2;b[9]=1;b[10:12]=bytes([46,48]);b[5]=4
    b[-1]=(0x55-sum(b[:-1]))%256
    if bad:b[-1]^=1
    return {'direction':direction,'reportId':0,'hex':b.hex(' ')}

def test_trace():
    d={'schema':1,'device':'36B5:2F8F','dropped':0,'frames':[trace_frame(0x34),trace_frame(0x34,'RX'),trace_frame(0x60),trace_frame(0x75,'RX',True)]}
    r=analyze(d);assert r['checksum_mismatches']==[3] and len(r['observations'])==3
    assert r['observations'][0]['indices']==[46,48] and r['observations'][2]['slot']==0
    d['frames'].append(trace_frame(0x70));
    with pytest.raises(ValueError): analyze(d)
