"""Fail-closed transport and recovery: no physical HID."""
import pytest
from drivers.boog75 import (Boog75Driver, validate_outgoing, rgb_packet, command_packet,
    packets, keymap_packets, edit_table, edit_rgb, edit_keymap, READ_COMMANDS)
from boog75_socd import packet as socd_packet
from boog75_dks import independent_depth_packet
from boog75_extra import mt_packet
from test_boog75_v19 import FullDev
from test_boog75_v3 import RGB
from test_boog75_preview import ORIGINAL
from test_boog75_v4 import VERSION
from test_boog75_v12 import BASE
from test_boog75_v161 import OPT
from boog75_web import Boog75Api

@pytest.fixture
def rig(tmp_path,monkeypatch):
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
    f=FullDev();d=Boog75Driver(None,f);d.connect=lambda:{}
    return f,d

def fix(p):
    p=bytearray(p);p[-1]=(0x55-sum(p[1:-1]))&255;return bytes(p)

def mutations(f): return [p for p in f.writes if p[2] not in READ_COMMANDS]

@pytest.mark.parametrize('offset,value',[(0,1),(1,1),(3,1),(4,25),(31,1),(63,1)])
def test_malformed_rgb(rig,offset,value):
    f,d=rig;p=bytearray(rgb_packet(0x18,RGB));p[offset]=value
    with pytest.raises((ValueError,IOError)):d._send(fix(p))
    assert not f.writes

@pytest.mark.parametrize('command',[0x61,0x75,0x00,0xff])
def test_unknown_commands(rig,command):
    f,d=rig;p=bytearray(65);p[2]=command
    with pytest.raises(ValueError):d._write(fix(p))
    assert not f.writes

@pytest.mark.parametrize('frame',[b'',b'\x00'*64,b'\x00'*66,bytes([0]*65)])
def test_bad_frame(rig,frame):
    f,d=rig
    with pytest.raises(ValueError):d._send(frame)
    assert not f.writes

@pytest.mark.parametrize('packet',[
    rgb_packet(0x18,RGB),next(packets(0x70,ORIGINAL)),next(keymap_packets(BASE)),
    socd_packet(),mt_packet(0,10,3,400,160,65),
    independent_depth_packet(OPT['depths'],OPT['actions']),
])
def test_wrong_firmware_all_writes(rig,packet):
    f,d=rig;f.wrong_version=True
    with pytest.raises(IOError,match='V30 / V11 / V18'):d._send(packet)
    assert [p[2] for p in f.writes]==[0x02] and not mutations(f)

@pytest.mark.parametrize('offset,value',[(4,58),(5,0x66),(6,1),(63,5)])
def test_trigger_firewall(rig,offset,value):
    f,d=rig;p=bytearray(list(packets(0x71,bytes(v for i in range(81) for v in (i,0,0,0))))[-1]);p[offset]=value
    with pytest.raises(ValueError):d._send(fix(p))
    assert not f.writes

@pytest.mark.parametrize('kind',['rgb','trigger','map'])
@pytest.mark.parametrize('actual',['original','target','third'])
def test_endpoint_recovery(rig,monkeypatch,kind,actual):
    f,d=rig
    if kind=='rgb':
        original=f.rgb;changed=edit_rgb(original,{'brightness':4});read='_read_rgb';write=lambda:d._set_rgb_raw(original,changed);get=lambda:f.rgb;setstate=lambda x:setattr(f,'rgb',x);expected=1
        third=edit_rgb(original,{'brightness':2})
    elif kind=='trigger':
        original=bytes(f.raw);changed=edit_table(original,[0],1.5,.4);read='_read_table';write=lambda:d._write_verified(original,changed);get=lambda:bytes(f.raw);setstate=lambda x:setattr(f,'raw',bytearray(x));expected=6
        third=edit_table(original,[1],1.6,.4)
    else:
        original=f.map;changed=edit_keymap(original,12,123,122);read='_read_keymap_raw';write=lambda:d._verified_keymap(original,changed,'test backup');get=lambda:f.map;setstate=lambda x:setattr(f,'map',x);expected=3
        third=edit_keymap(original,12,123,121)
    real=getattr(d,read);calls=0
    def failed_read():
        nonlocal calls
        calls+=1
        if calls==1:
            setstate({'original':original,'target':changed,'third':third}[actual])
            raise IOError('simulated first read failure')
        return real()
    monkeypatch.setattr(d,read,failed_read)
    with pytest.raises(IOError,match='Write Lock' if actual=='third' else 'original restored'):write()
    assert len(mutations(f))==expected*(2 if actual=='target' else 1)
    assert get()==(third if actual=='third' else original)
    assert d.safety_status()['locked']==(actual=='third')

def test_short_write_stops_remaining_pages(rig,monkeypatch):
    f,d=rig;real=f.write
    def short(p):
        n=real(p)
        return 64 if p[2]==0x70 else n
    monkeypatch.setattr(f,'write',short)
    before=bytes(f.raw)
    with pytest.raises(IOError,match='Write Lock'):d._write_verified(before,edit_table(before,[0],1.5,.4))
    assert len(mutations(f))==1 and d.safety_status()['locked']
    assert d.read_rgb()['effect']==1

def test_disconnect_does_not_unlock(rig,monkeypatch):
    f,d=rig;monkeypatch.setattr(f,'close',lambda:None,raising=False)
    d._lock_writes('test fault');d.disconnect();assert d.safety_status()['locked']
    a=Boog75Api(d);n=len(f.writes)
    assert a.safety_status()['locked'] and not a.apply_rgb({'brightness':4})['ok']
    assert len(f.writes)==n
    assert a.read_rgb()['ok'] and not mutations(f)

def test_read_only_diagnostics_do_not_verify_or_write(rig):
    f,d=rig;assert not d.safety_status()['firmware_verified']
    d.read_rgb();d.read_make_break();d.read_keymap()
    assert not mutations(f) and not d.safety_status()['firmware_verified']
    assert d.read_version()==dict(firmware='V30',protocol='V11',mcu2='V18')
    assert d.safety_status()['firmware_verified']

def test_first_unknown_readback_cannot_be_retried_into_write(rig,monkeypatch):
    f,d=rig;real=d._read_rgb;calls=0
    def read():
        nonlocal calls
        calls+=1
        if calls==2:return RGB[:1]+bytes([8])+RGB[2:]
        return real()
    monkeypatch.setattr(d,'_read_rgb',read)
    with pytest.raises(IOError,match='Write Lock'):d.set_rgb({'brightness':4})
    assert calls==2 and len(mutations(f))==1
