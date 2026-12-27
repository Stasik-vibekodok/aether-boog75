from contextlib import nullcontext
from threading import RLock
from types import SimpleNamespace
import json
import boog75_calibration as cal


class Board:
    def __init__(self):
        self.dev = self
        self.values = {239:139}
        self.links = self.writes = 0
        self.corrupt = False

    def transaction(self): return nullcontext()
    def is_open(self): return True
    def _connection_token(self): return self.links
    def ensure_write_unlocked(self): pass

    def write(self, packet):
        assert len(packet)==65 and packet[13:15]==b'CA'
        q = bytearray(packet[1:])
        assert q[63]==cal.checksum(q)
        op,k,v = q[8:11]
        if op:
            self.writes += 1
            self.values[k] = v
        q[2],q[10] = 0xa1,self.values[k]
        q[63] = cal.checksum(q) ^ int(self.corrupt)
        self.frame = q
        return 65

    def read_soft(self, *args):
        return self.frame


def setup_cal(tmp_path, version=139):
    return cal.Calibration(SimpleNamespace(driver=Board(),gate=RLock(),paused=False,
                           path=tmp_path/'points.json',_ask=lambda op,k:version))


def test_unsupported(tmp_path):
    c = setup_cal(tmp_path,138)
    assert c.run('open')['stage']=='unsupported'
    assert not hasattr(c.driver,'frame') and not c.path.exists()


def test_two_holds_save_restore_reset(tmp_path,monkeypatch):
    monkeypatch.setattr(cal.time,'sleep',lambda t:None)
    c = setup_cal(tmp_path)
    assert c.run('open')['stage']=='ready'
    assert c.run('start',1)['stage']=='rest'
    for sample in [81]*3+([82]+[143]*4+[81]*3)*2:
        c.driver.values[238] = sample
        result = c.run('sample')
    assert result['stage']=='done' and result['pending']==[1] and not c.path.exists()
    assert c.run('save',auto=True)['stage']=='applied'
    assert c.driver.values[157]==100
    assert set(json.loads(c.path.read_text()))=={'version','auto','spans'}
    b = setup_cal(tmp_path)
    b.poll(False)
    b.poll(False)
    assert b.driver.writes==1 and b.driver.values[157]==100
    b.driver.links+=1
    b.poll(False)
    assert b.driver.writes==2
    assert b.run('reset')['stage']=='applied'
    assert b.driver.values[157]==cal.BASE[1] and not b.auto and not b.saved


def test_mismatch_and_outliers():
    for a,b in [(143,160),(254,254),(90,90)]:
        m = cal.Measurement(1)
        for sample in [81]*3+[a]*4+[81]*3+[b]*4+[81]*3:
            assert m.feed(sample) is None
            if m.stage=='retry': break
        assert m.stage=='retry'


def test_no_bad_reply_or_reconnect_write(tmp_path):
    c = setup_cal(tmp_path)
    c.run('open')
    c.pending[1]=120
    c.driver.links+=1
    assert c.run('save')['stage']=='error'
    c.driver.corrupt=True
    assert c.run('open')['stage']=='error'
    assert not c.driver.writes and not c.path.exists()


def test_bad_local_profile(tmp_path):
    c = setup_cal(tmp_path)
    c.path.write_text(json.dumps(dict(version=139,auto=True,spans=[True]*81)))
    c = setup_cal(tmp_path)
    c.poll(False)
    assert c.failed and not c.driver.writes
