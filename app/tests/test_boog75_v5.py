import json
from pathlib import Path
import pytest
from test_boog75_v4 import DiagnosticDev, VERSION
from drivers.boog75 import Boog75Driver, keymap_packets, edit_keymap
from boog75_web import Boog75Api

class RemapDev(DiagnosticDev):
    def __init__(self):
        super().__init__(); self.map=bytes([27,0]+[112,0]*80); self.fail=False; self.wrong_version=False
    def write(self,p):
        if p[2]!=0x5a:
            n=super().write(p)
            if p[2]==2 and self.wrong_version:
                r=bytearray(self.rx[-1]); r[9]=0x12; r[-1]=(0x55-sum(r[:-1]))&255; self.rx[-1]=bytes(r)
            return n
        assert len(p)==65 and sum(p[1:])%256==0x55
        self.writes.append(p); off=(p[5]-0x30)*58; size=p[4]-1
        m=bytearray(self.map); m[off:off+size]=p[6:6+size]; self.map=bytes(m)
        if self.fail and off==116:
            self.fail=False; m=bytearray(self.map); m[2]=113; self.map=bytes(m)
        return 65

@pytest.fixture
def setup(tmp_path,monkeypatch):
    f=RemapDev(); d=Boog75Driver(None,f); d.connect=lambda:{}
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
    return f,d,Boog75Api(d)

def test_packets(setup):
    f,d,a=setup; p=list(keymap_packets(f.map)); assert [x[4:6] for x in p]==[bytes([59,48]),bytes([59,49]),bytes([47,50])]
    assert b''.join(x[6:5+x[4]] for x in p)==f.map
    assert all(x[2]==0x5a and sum(x[1:])%256==0x55 for x in p)

def test_remap_undo(setup):
    f,d,a=setup; before=f.map; r=a.read_keymap(); assert 12 in r['remap_indices'] and 77 not in r['remap_indices']
    r=a.remap_key(12,112,122); assert r['ok'] and f.map[24]==122 and f.map[:24]+f.map[25:]==before[:24]+before[25:]
    b=json.loads(Path(r['backup']).read_text()); assert bytes.fromhex(b['before'])==before and bytes.fromhex(b['after'])==f.map
    assert a.undo_remap()['ok'] and f.map==before
    assert not a.undo_remap()['ok']

def test_only_a_reassigned_key_is_marked(setup):
    from boog75_socd import PLAIN_CODES
    f,d,a=setup; f.map=type(f.map)(bytes(v for c in PLAIN_CODES for v in (c,0))); moved=lambda r:[k['index'] for k in r['keymap'] if k['changed']]
    assert moved(a.read_keymap())==[]; r=a.remap_key(12,123,122); assert r['ok'] and moved(r)==[12]; assert moved(a.undo_remap())==[]

def test_rollback(setup):
    f,d,a=setup; before=f.map; f.fail=True; r=a.remap_key(12,112,122); assert not r['ok'] and 'Write Lock' in r['error']; assert f.map!=before and d.safety_status()['locked']
    assert sum(p[2]==0x5a for p in f.writes)==3
    n=len(f.writes);assert not a.undo_remap()['ok'] and len(f.writes)==n

def test_stale_undo(setup):
    f,d,a=setup; assert a.remap_key(12,112,122)['ok']; f.map=bytes([28])+f.map[1:]; n=len(f.writes); assert not a.undo_remap()['ok']; assert all(p[2]!=0x5a for p in f.writes[n:])

@pytest.mark.parametrize('index,expected,code',[(77,112,122),(77,245,65),(59,112,148),(59,112,250),(81,112,122),(12,113,122),(12,112,245),(12,112,218),(True,112,122)])
def test_protected(setup,index,expected,code):
    f,d,a=setup; assert not a.remap_key(index,expected,code)['ok']; assert all(p[2]!=0x5a for p in f.writes)

def test_special_parameter(setup):
    f,d,a=setup; m=bytearray(f.map); m[25]=1; f.map=bytes(m); assert not a.remap_key(12,112,122)['ok']; assert all(p[2]!=0x5a for p in f.writes)

def test_bad_version(setup):
    f,d,a=setup; f.wrong_version=True; assert not a.remap_key(12,112,122)['ok']; assert all(p[2]!=0x5a for p in f.writes)
