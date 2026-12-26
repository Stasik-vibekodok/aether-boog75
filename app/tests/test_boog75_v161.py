import json
from pathlib import Path
import pytest
from boog75_usb import UsbTrace, ack_counter, slot_read_preview
from boog75_bindings import Bindings
from drivers.boog75 import Boog75Driver
from boog75_web import Boog75Api
from test_boog75_v14 import DksDev
from test_boog75_v12 import BASE

ACTIONS=[dict(code=65,spans=[[0,0]]),dict(code=66,spans=[[1,1]]),dict(code=0,spans=[]),dict(code=0,spans=[])]
OPT=dict(target=32,depths=[8,19,19,8],actions=ACTIONS)


def ack(cmd,counter,status=0):
    p=bytearray(64);p[:4]=bytes([0,cmd,status,4]);p[4:8]=counter.to_bytes(4,'little');p[-1]=(0x55-sum(p[:-1]))&255
    return bytes(p)

class CounterDev(DksDev):
    def __init__(self):
        super().__init__();self.counter=0x020a;self.status=0;self.fn={};self.silent=None
    def write(self,p):
        if p[2]==0x1c:                          # a key of an Fn layer. `silent`: that many are taken before one stays without an answer
            self.writes.append(p);self.fn[p[5],p[6]]=p[7];self.counter+=1
            if self.silent!=0:self.rx.append(ack(0x1c,self.counter))
            if self.silent is not None:self.silent-=1
            return 65
        if p[2] in (0x60,0x34):
            self.writes.append(p);self.counter+=1;self.rx.append(ack(p[2],self.counter,self.status));return 65
        n=super().write(p)
        if p[2]==0x5a:
            if p[5]==0x32:self.counter+=1
            self.rx.append(ack(0x5a,self.counter))
        return n

@pytest.fixture
def rig(tmp_path,monkeypatch):
    f=CounterDev();d=Boog75Driver(None,f);d.connect=lambda:{}
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
    return f,d,Boog75Api(d),Bindings(d)


def test_real_trace_counter():
    doc=json.loads((Path(__file__).parent/'fixtures/boog75-dks-debug.json').read_text())
    replies=[bytes.fromhex(f['hex']) for f in doc['frames'] if f['direction']=='RX' and f['hex'].startswith(('00 60','00 5a'))]
    counts=[ack_counter(p,p[1]) for p in replies]
    assert counts==[522,522,523,524,524,524,525,525,525,526]
    p=next(bytes.fromhex(f['hex']) for f in doc['frames'] if f['direction']=='TX' and f['hex'].startswith('00 60'))
    assert p[12:16]==b'\0\0A\0' and p[16:20]==b'\0\0B\0'


def test_dks_counter_02(rig):
    f,d,a,b=rig;original=f.map
    r=a.bindings_apply('dks',OPT,None,True,True);assert r['ok'],r
    assert f.map[64:66]==b'\xda\0' and b.status()['records'][0]['slot']==0
    assert a.bindings_remove(0,True,True)['ok'] and f.map==original
    r=a.usb_trace_report();assert r['ok'];doc=json.loads(r['usb_text']);assert doc['slot_read_0x75']['enabled'] is False
    assert Path(r['usb_path']).is_file() and all(p[2]!=0x75 for p in f.writes)
    assert any(x['direction']=='RX' and x['hex'].startswith('00 60 00 04') for x in doc['frames'])


def test_unverified_counter_quarantine(rig):
    f,d,a,b=rig;r=a.bindings_apply('dks',OPT,None,True);assert not r['ok'] and 'Unverified ACK data' in r['error'];assert f.map==BASE
    n=len([p for p in f.writes if p[2] in (0x60,0x5a,0x70,0x34)])
    assert a.bindings_recover(True)['ok'];assert b.status()['uncertain_slots']==[0]
    assert len([p for p in f.writes if p[2] in (0x60,0x5a,0x70,0x34)])==n
    r=a.bindings_apply('dks',OPT,None,True,True);assert r['ok'],r
    assert f.map[64:66]==b'\xda\1' and b.status()['uncertain_slots']==[0]

def test_real_status_error_still_blocks(rig):
    f,d,a,b=rig;assert a.bindings_apply('mt',dict(target=47,hold=160,tap=65,duration=400),None,True,True)['ok'];before=f.map;f.status=2
    assert d.usb_trace.proof is not None and not a.bindings_apply('dks',OPT,None,True,True)['ok'];assert f.map==before
    assert d.usb_trace.proof is None


def test_offline_75():
    a,b=map(bytes.fromhex,slot_read_preview());assert len(a)==len(b)==64
    assert a[:5]==bytes([0,0x75,0,59,0x20]);assert b[:5]==bytes([0,0x75,0,3,0x21])
    assert a[5:63]+b[5:7]==bytes(v for i in range(20) for v in (i,0,0))
    assert sum(a)%256==sum(b)%256==0x55


def test_trace_bounded_and_filtered():
    t=UsbTrace(2);t.record('RX',bytes(64));assert not t.frames
    for i in range(4):t.record('RX',ack(0x60,i))
    assert len(t.frames)==2 and t.export()['dropped']==2


def test_legacy_pending_quarantine(rig):
    f,d,a,b=rig;state=dict(schema=1,device='36B5:2F8F V30/V11/V18',map=BASE.hex(),table=bytes(f.raw).hex(),records=[],pending={'desired':[dict(id=0,kind='dks',slot=0,**OPT)]});b._save(state)
    assert a.bindings_recover(True)['ok'];assert b.status()['uncertain_slots']==[0] and f.map==BASE

@pytest.mark.parametrize('counter',[0x0200,0x020c,0x0300])
def test_legacy_shape_not_blindly_accepted(counter):
    t=UsbTrace()
    with pytest.raises(IOError):t.check_advanced(ack(0x60,counter),0x60)
