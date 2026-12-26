"""DKS V30 source-derived encoding, fault injection and local recovery.
The fake 0x60 ACK is a hypothesis, not a capture or hardware verification.
"""
import json
import pytest
from boog75_dks import DksController, action_mask, packet, TARGETS, OUTPUTS
from boog75_web import Boog75Api
from drivers.boog75 import Boog75Driver
from test_boog75_v12 import SocdDev, BASE

ACTIONS=[dict(code=65,spans=[[0,0]]),dict(code=160,spans=[[0,3]]),dict(code=66,spans=[[1,2]]),dict(code=67,spans=[[3,3]])]

class DksDev(SocdDev):
    def __init__(self):
        super().__init__();self.dks_ack='ok'
    def write(self,p):
        if p[2]!=0x60:return super().write(p)
        self.writes.append(p)
        if self.dks_ack!='missing':
            r=bytearray(64);r[:6]=bytes([0,0x60,0,4,1,1]);r[-1]=(0x55-sum(r[:-1]))&255
            if self.dks_ack=='bad':r[-1]^=1
            self.rx.append(bytes(r))
        return 65

@pytest.fixture
def setup(tmp_path,monkeypatch):
    f=DksDev(); d=Boog75Driver(None,f);d.connect=lambda:{}
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
    return f,d,Boog75Api(d),DksController(d)

@pytest.mark.parametrize('a,b,expected',[(0,0,1),(0,1,3),(0,2,31),(0,3,255),(1,1,8),(1,2,24),(1,3,248),(2,2,64),(2,3,192),(3,3,512)])
def test_mask(a,b,expected): assert action_mask([[a,b]])==expected

def test_combined():assert action_mask([[0,0],[2,3]])==193

def test_source_packet():
    expected=bytes.fromhex('00 60 00 16 00 04 00 03 0a 24 24 0a 01 00 41 00 ff 00 a0 00 18 00 42 00 00 02 43 00')+bytes(35)
    assert packet(10,36,ACTIONS)[1:]==expected+bytes([(0x55-sum(expected))%256])
    p=packet(8,19,ACTIONS,True); assert p[9:13]==bytes([8,19,19,8]) and sum(p[1:])%256==0x55

@pytest.mark.parametrize('spans',[[[0,2],[2,3]],[[3,0]],[[4,4]],[[True,1]],[[2,2],[0,0]],[[1]],None])
def test_invalid_spans(spans):
    with pytest.raises(ValueError):action_mask(spans)

@pytest.mark.parametrize('shallow,deep,extended',[(10,19,False),(19,19,True),(0,36,False),(True,36,False),(10,37,True),(10,36,1)])
def test_invalid_depth(shallow,deep,extended):
    with pytest.raises(ValueError):packet(shallow,deep,ACTIONS,extended)

@pytest.mark.parametrize('actions',[[dict(code=0,spans=[[0,0]])]*4,[dict(code=65,spans=[[0,0]])]*4,[dict(code=65,spans=[])]*4,[dict(code=91,spans=[[0,0]])]*4,[dict(code=0,spans=[])]*4,[]])
def test_invalid_actions(actions):
    with pytest.raises(ValueError):packet(10,36,actions)

@pytest.mark.parametrize('deep,extended',[(36,False),(19,True)])
def test_roundtrip(setup,deep,extended):
    f,d,a,c=setup
    assert a.socd_status()['dks']['state']=='unknown' and not f.writes
    r=a.dks_apply(32,8,deep,ACTIONS,extended,True);assert r['ok'],r
    assert r['dks']['state']=='acknowledged' and f.map==BASE[:64]+b'\xda\0'+BASE[66:]
    assert [p for p in f.writes if p[2]==0x60]==[packet(8,deep,ACTIONS,extended)]
    n=len(f.writes);assert not a.dks_apply(32,8,deep,ACTIONS,extended,True)['ok']
    assert not a.socd_apply(0,True,True)['ok'] and not a.remap_key(12,123,122)['ok'] and not a.apply([32],1,.3)['ok'] and len(f.writes)==n
    assert a.dks_clear(True)['dks']['state']=='cleared' and f.map==BASE
    assert len([p for p in f.writes if p[2]==0x60])==1 # no invented erase

@pytest.mark.parametrize('case',['consent','target','version','da','remapped','socd'])
def test_guard(setup,case):
    f,d,a,c=setup
    if case=='version':f.wrong_version=True
    if case=='da':f.map=b'\xda\0'+f.map[2:]
    if case=='remapped':f.map=f.map[:64]+b'A\0'+f.map[66:]
    if case=='socd':assert a.socd_apply(0,True,True)['ok']
    n=len(f.writes);assert not a.dks_apply(77 if case=='target' else 32,10,36,ACTIONS,False,case!='consent')['ok']
    assert all(p[2] not in (0x60,0x5a) for p in f.writes[n:]) and not c.path.exists()

def test_bad_ack_recovery(setup):
    f,d,a,c=setup;f.dks_ack='bad';r=a.dks_apply(32,10,36,ACTIONS,False,True)
    assert not r['ok'] and c.status()['state']=='pending' and f.map==BASE and not any(p[2]==0x5a for p in f.writes)
    assert a.dks_clear(True)['ok'] and c.status()['state']=='cleared' and f.map==BASE

def test_stale_map(setup):
    f,d,a,c=setup;assert a.dks_apply(32,10,36,ACTIONS,False,True)['ok'];f.map=b'\x1c'+f.map[1:];n=len(f.writes)
    assert not a.dks_clear(True)['ok'] and not any(p[2]==0x5a for p in f.writes[n:])

def test_corrupt_journal(setup):
    f,d,a,c=setup;c.folder.mkdir();c.path.write_text('{}');assert not a.dks_status()['ok'] and not a.dks_apply(32,10,36,ACTIONS,False,True)['ok'] and not f.writes

def test_no_ack(setup,monkeypatch):
    f,d,a,c=setup;f.dks_ack='missing'; ticks=iter(range(100));monkeypatch.setattr('boog75_dks.time.monotonic',lambda:next(ticks))
    # isolated ACK path; no accidental map writes after timeout
    with pytest.raises(IOError,match='No recognized'): c._ack_dks(packet(10,36,ACTIONS))
    assert not any(p[2]==0x5a for p in f.writes)
