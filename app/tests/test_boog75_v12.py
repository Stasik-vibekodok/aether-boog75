import json
from pathlib import Path
import pytest
from test_boog75_v5 import RemapDev
from drivers.boog75 import Boog75Driver, keymap_packets
from boog75_socd import packet, SocdController
from boog75_web import Boog75Api

FRAMES=json.loads((Path(__file__).parent/'fixtures/boog75-socd-capture.json').read_text(encoding='utf-8'))['frames']
def frames(stage,direction,cmd):
    return [bytes.fromhex(f['hex']) for f in FRAMES if f['stage']==stage and f['direction']==direction and bytes.fromhex(f['hex'])[1]==cmd]
from boog75_socd import BASE_CODES
BASE=bytes(v for c in BASE_CODES for v in (c,0))

class SocdDev(RemapDev):
    def __init__(self):
        super().__init__(); self.map=BASE; self.bad_ack=False
    def write(self,p):
        if p[2]!=0x34: return super().write(p)
        self.writes.append(p)
        r=bytearray(frames('socd-set' if p[8]==1 else 'socd-clear','RX',0x34)[0]);
        if self.bad_ack: r[-1]^=1
        self.rx.append(bytes(r)); return 65

@pytest.fixture
def setup(tmp_path,monkeypatch):
    f=SocdDev(); d=Boog75Driver(None,f); d.connect=lambda:{}
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
    return f,d,Boog75Api(d),SocdController(d)

def test_trace_packets():
    assert packet()[1:]==frames('socd-set','TX',0x34)[0]
    assert packet(clear=True)[1:]==frames('socd-clear','TX',0x34)[0]
    chunks=list(keymap_packets(BASE))
    assert len(chunks)==3 and all(sum(p)%256==0x55 for p in chunks)
    assert b''.join(p[6:5+p[4]] for p in chunks)==BASE

@pytest.mark.parametrize('priority',range(4))
@pytest.mark.parametrize('alt',[True,False])
def test_flags(priority,alt):
    p=packet(priority,alt); assert p[10]==priority|(128 if alt else 0) and p[11:13]==bytes([46,48]); assert sum(p[1:])%256==0x55

@pytest.mark.parametrize('priority,alt',[(True,True),(4,False),(-1,True),(0,1),(0,'true')])
def test_invalid(priority,alt):
    with pytest.raises(ValueError): packet(priority,alt)

def test_roundtrip(setup):
    f,d,a,c=setup
    assert a.socd_status()['socd']['state']=='unknown' and not f.writes
    assert a.socd_apply(0,True,True)['socd']['state']=='acknowledged'
    assert f.map==BASE and c.path.exists()
    assert [p[2] for p in f.writes].count(0x34)==1
    n=len(f.writes); assert not a.socd_apply(1,True,True)['ok']; assert len(f.writes)==n
    assert not a.remap_key(12,123,122)['ok']
    assert a.socd_clear(True)['socd']['state']=='cleared' and f.map==BASE
    assert [p[1:] for p in f.writes if p[2]==0x34]==[packet()[1:],packet(clear=True)[1:]]
    n=len(f.writes); assert not a.socd_clear(True)['ok']; assert len(f.writes)==n

@pytest.mark.parametrize('case',['consent','version','da','remap'])
def test_preflight(setup,case):
    f,d,a,c=setup
    if case=='version': f.wrong_version=True
    if case=='da': f.map=bytes([0xda])+f.map[1:]
    if case=='remap': f.map=f.map[:92]+b'B\0'+f.map[94:]
    assert not a.socd_apply(0,True,case!='consent')['ok']; assert all(p[2] not in (0x34,0x5a) for p in f.writes); assert not c.path.exists()

def test_uncertain_and_clear(setup):
    f,d,a,c=setup; f.bad_ack=True
    assert not a.socd_apply(0,True,True)['ok']; assert c.status()['state']=='pending'
    f.bad_ack=False; assert a.socd_clear(True)['ok']; assert c.status()['state']=='cleared'

def test_clear_stale_map(setup):
    f,d,a,c=setup; assert a.socd_apply(0,True,True)['ok']; f.map=bytes([28])+f.map[1:]; n=len(f.writes)
    assert not a.socd_clear(True)['ok']; assert all(p[2] not in (0x34,0x5a) for p in f.writes[n:]); assert c.status()['state']=='acknowledged'

def test_corrupt_journal(setup):
    f,d,a,c=setup; c.folder.mkdir(); c.path.write_text('{}',encoding='utf-8')
    assert not a.socd_apply(0,True,True)['ok'] and not f.writes
