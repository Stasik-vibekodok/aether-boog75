import copy
import pytest
from drivers.boog75 import Boog75Driver, rgb_packet, decode_rgb, command_packet, packets
from test_boog75_v3 import RGB,RGBDev
from test_boog75_v19 import FullDev
from test_boog75_preview import ORIGINAL
from boog75_full_profiles import FullProfiles,atomic,digest
from boog75_web import Boog75Api

READS={2,0x19,0x71,0x5b}
def changed(effect):return RGB[:1]+bytes([effect])+RGB[2:]
@pytest.fixture
def rig(tmp_path,monkeypatch):
 monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
 monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
 f=FullDev();d=Boog75Driver(None,f);d.connect=lambda:{};return f,d,FullProfiles(d)
@pytest.mark.parametrize('effect',range(7))
def test_supported_packet(effect):assert rgb_packet(0x18,changed(effect))[6]==effect
@pytest.mark.parametrize('effect',range(7,16))
def test_raw_gate(rig,effect):
 f,d,c=rig;p=bytearray(rgb_packet(0x18,RGB));p[6]=effect;p[-1]=(0x55-sum(p[1:-1]))&255
 with pytest.raises(ValueError):d._send(p)
 assert not f.writes
@pytest.mark.parametrize('source_unknown',[False,True])
def test_legacy_preflight(rig,source_unknown):
 f,d,c=rig;f.rgb=changed(8) if source_unknown else RGB;target=RGB if source_unknown else changed(8);table=bytearray(f.raw);table[2]=15
 with pytest.raises(ValueError):d.restore_combined(bytes(table),target)
 assert all(p[2] in READS for p in f.writes)
@pytest.mark.parametrize('source_unknown',[False,True])
def test_full_preflight(rig,source_unknown):
 f,d,c=rig;f.rgb=changed(8) if source_unknown else RGB;old,ledger=c._read();target=copy.deepcopy(old);target['rgb']=(RGB if source_unknown else changed(8)).hex();t=bytearray.fromhex(target['table']);t[2]=15;target['table']=t.hex();n=len(f.writes)
 with pytest.raises(ValueError):c.preview(target)
 with pytest.raises(ValueError):c.apply('test',target,digest(old,target,ledger['uncertain_slots']),True)
 assert all(p[2] in READS for p in f.writes[n:]);assert not c.path.exists()
@pytest.mark.parametrize('effect',[8,12])
def test_recovery_preflight(rig,effect):
 f,d,c=rig;old=c.capture();target=copy.deepcopy(old);target['rgb']=changed(effect).hex();atomic(c.path,dict(schema=1,device='36B5:2F8F',name='old',phase='apply',original=old,target=target,allowed=[old,target]));n=len(f.writes)
 with pytest.raises(ValueError):c.recover(True)
 assert len(f.writes)==n and c.path.exists()
def test_fault_blocks_mutations(rig,monkeypatch):
 f,d,c=rig;read=d._read_rgb;calls=0
 def fail():
  nonlocal calls
  calls+=1
  if calls>1:raise IOError('lost communication')
  return read()
 monkeypatch.setattr(d,'_read_rgb',fail)
 with pytest.raises(IOError,match='restore failed'):d.set_rgb({'brightness':4})
 assert d.rgb_write_fault and [p[2] for p in f.writes]==[0x19,0x02,0x18]
 n=len(f.writes)
 for cmd in (0x18,0x70,0x5a,0x34,0x60,0x75):
  p=bytearray(65);p[2]=cmd
  with pytest.raises(IOError,match='fault'):d._send(p)
 assert len(f.writes)==n
 monkeypatch.setattr(d,'_read_rgb',read);assert d.read_rgb()['brightness']==4

def test_unsafe_rollback_unknown_current(rig,monkeypatch):
 f,d,c=rig;real=f.write
 def write(p):
  out=real(p)
  if p[2]==0x18:f.rgb=changed(8)
  return out
 monkeypatch.setattr(f,'write',write)
 with pytest.raises(IOError):d.set_rgb({'brightness':4})
 assert [p[2] for p in f.writes].count(0x18)==1, 'rollback write after unknown live effect'

def test_unsafe_rollback_external_change(rig,monkeypatch):
 f,d,c=rig;real=f.write
 def write(p):
  out=real(p)
  if p[2]==0x18:f.rgb=RGB[:2]+bytes([2])+RGB[3:]
  return out
 monkeypatch.setattr(f,'write',write)
 with pytest.raises(IOError):d.set_rgb({'brightness':4})
 assert [p[2] for p in f.writes].count(0x18)==1, 'rollback overwrites unexpected third state'

def test_raw_malformed(rig):
 f,d,c=rig;p=bytearray(rgb_packet(0x18,RGB));p[-1]^=1
 with pytest.raises((ValueError,IOError)):d._send(p)
 assert not f.writes

def test_unknown_opcode(rig):
 f,d,c=rig;p=bytearray(65);p[2]=0x75;p[-1]=(0x55-sum(p[1:-1]))&255
 with pytest.raises((ValueError,IOError)):d._send(p)
 assert not f.writes
