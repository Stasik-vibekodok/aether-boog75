"""Offline BOOG75 regression checks, no physical HID device required."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest
# Aether imports hid on startup; use an inert stub only where absent.
try:
    import hid
except ImportError:
    sys.modules['hid'] = SimpleNamespace()
from drivers.boog75 import Boog75Driver, packets, decode_table, edit_table, raw_mm
from boog75_web import Boog75Api

CAPTURE = Path(__file__).parent / 'fixtures/boog75-read-capture.txt'
FRAMES = [bytes.fromhex(line[3:]) for line in CAPTURE.read_text().splitlines()]
ORIGINAL = bytes(v for i in range(81) for v in (i, 2, 10, 3))

class FakeDev:
    def __init__(self):
        self.raw = bytearray(ORIGINAL)
        self.rx = []
        self.writes = []
        self.fail_once = False
    def is_open(self): return True
    def write(self, p):
        assert len(p) == 65 and sum(p[1:]) % 256 == 0x55
        self.writes.append(p)
        offset = (p[5]-0x60)*58
        size = p[4]-1
        if p[2] == 0x02:
            from test_boog75_v4 import VERSION
            self.rx.append(VERSION)
        elif p[2] == 0x71:
            r = bytearray(p[1:]); r[5:5+size] = self.raw[offset:offset+size]
            r[-1] = (0x55-sum(r[:-1])) & 255
            self.rx.append(bytes(r))
        elif p[2] == 0x70:
            self.raw[offset:offset+size] = p[6:6+size]
            if self.fail_once:
                self.fail_once = False
                self.raw[2] = 99
            self.rx.append(bytes.fromhex('00 70') + bytes(62))
        else: raise AssertionError('unexpected command')
        return 65
    def read_soft(self, *args): return self.rx.pop(0) if self.rx else []


def test_capture():
    query = bytes(v for i in range(81) for v in (i,0,0,0))
    assert list(packets(0x71,query)) == FRAMES[::2]
    fake = FakeDev(); fake.rx = FRAMES[1::2].copy()
    # Real capture used directly as the response stream.
    fake.write = lambda p: 65
    assert Boog75Driver(None,fake)._read_table() == ORIGINAL


def test_independent_changes():
    changed=edit_table(ORIGINAL,[32,46],'.4','.2')
    assert {i for i,(a,b) in enumerate(zip(ORIGINAL,changed)) if a!=b} == {130,131,186,187}
    assert decode_table(changed)[32] == {'index':32,'mode':2,'make':.4,'break':.2}
    assert edit_table(ORIGINAL,[0],None,.5)[:4] == bytes((0,2,10,5))
    assert edit_table(ORIGINAL,[0],1.2,None)[:4] == bytes((0,2,12,3))

@pytest.mark.parametrize('v',[0,4.1,0.05,'NaN','Infinity',True,None])
def test_invalid(v):
    with pytest.raises(ValueError): raw_mm(v)


def test_protect_other_modes():
    raw=bytearray(ORIGINAL); raw[1]=5
    with pytest.raises(IOError): edit_table(bytes(raw),[0,1],.5,.2)
    assert edit_table(bytes(raw),[1],.5,.2)[:4] == bytes(raw[:4])


def test_write_backup_and_rollback(tmp_path,monkeypatch):
    monkeypatch.setenv('BOOG75_ENABLE_WRITE','1')
    fake=FakeDev(); d=Boog75Driver(None,fake)
    with patch('drivers.boog75.Path.home',return_value=tmp_path), patch('drivers.boog75.time.sleep'):
        result=d.set_make_break([32],.4,.2)
        assert Path(result['backup']).read_bytes()==ORIGINAL
        before=bytes(fake.raw)
        fake.fail_once=True
        n=len(fake.writes)
        with pytest.raises(IOError,match='Write Lock'): d.set_make_break([0],1.5,.4)
        assert bytes(fake.raw)!=before and fake.raw[2]==99 and d.safety_status()['locked']
        assert sum(p[2]==0x70 for p in fake.writes[n:])==6
        n=len(fake.writes)
        with pytest.raises(IOError,match='Write Lock'): d.set_make_break([0],1.5,.4)
        assert not any(p[2]==0x70 for p in fake.writes[n:])
        assert len(list((tmp_path/'BOOG75-backups').glob('*.bin')))==2


def test_no_write_without_opt_in(monkeypatch):
    monkeypatch.delenv('BOOG75_ENABLE_WRITE',raising=False)
    fake=FakeDev()
    with pytest.raises(IOError,match='read-only'): Boog75Driver(None,fake).set_make_break([0],.4,.2)
    assert fake.writes==[]


def test_api(tmp_path,monkeypatch):
    fake=FakeDev(); d=Boog75Driver(None,fake); d.connect=lambda: {}
    api=Boog75Api(d)
    assert api.read()['keys'][0]['make']==1
    assert len(api.read()['layout'])==81
    monkeypatch.delenv('BOOG75_ENABLE_WRITE',raising=False)
    with patch('drivers.boog75.Path.home',return_value=tmp_path), patch('drivers.boog75.time.sleep'):
        result=api.apply([0],None,'0.5')
    assert result['ok'] and result['keys'][0]['break']==.5
    assert 'BOOG75_ENABLE_WRITE' not in os.environ
