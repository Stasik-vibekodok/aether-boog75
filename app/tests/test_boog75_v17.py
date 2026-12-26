"""1.7 main UI/API path. Simulated hardware, not physical validation."""
import copy,json
from pathlib import Path
from test_boog75_v161 import rig, OPT, ack
from test_boog75_v12 import BASE
from boog75_usb import UsbTrace
from boog75_bindings import Bindings
from test_boog75_v16 import writes

def apply(a,kind='dks',opt=OPT,edit=None):
    return a.bindings_apply(kind,opt,edit,True,True)

def test_auto_ack_without_probe_and_restart(rig):
    f,d,a,b=rig
    assert d.usb_trace.proof is None and not f.writes
    r=apply(a);assert r['ok'],r
    assert d.usb_trace.proof_origin=='V30 managed write'
    assert f.map[64:66]==b'\xda\0'
    d.usb_trace=UsbTrace() # restart with live slot still linked
    r=apply(a,'mt',dict(target=47,hold=160,tap=65,duration=400));assert r['ok'],r
    assert f.map[94:96]==b'\xda\1' and f.map[64:66]==b'\xda\0'
    assert a.bindings_remove(0,True,True)['ok'] and f.map[94:96]==b'\xda\1'
    assert a.bindings_remove(1,True,True)['ok'] and f.map==BASE

def test_normal_pairs_only_and_old_research_read(rig):
    f,d,a,b=rig;opts={**OPT,'depths':[8,20,25,3]}
    r=apply(a,opt=opts);assert not r['ok'] and not writes(f)
    f.counter=0x00ff;r=a.bindings_apply('dks',{**OPT,'depths':[5,10,36,3]},None,True);assert r['ok'],r      # as an experiment of an old version left it
    before=f.map;assert b.status()['records'][0]['depths']==[5,10,36,3]
    assert apply(a,opt=OPT,edit=0)['ok'];assert f.map!=before
    assert b.status()['records'][0]['depths']==[8,19,19,8]

def test_identical_edit_no_writes(rig):
    f,d,a,b=rig;assert apply(a)['ok'];n=len(writes(f))
    assert apply(a,edit=0)['ok'] and len(writes(f))==n
    assert b.status()['slot_usage']['linked']==[0]

def test_invalid_status_recovery_and_quarantine(rig):
    f,d,a,b=rig;f.status=2
    r=apply(a);assert not r['ok'] and r['managed']['pending']
    assert r['managed']['slot_usage']['reserved']==[0]
    assert f.map==BASE and d.usb_trace.proof is None
    n=len(writes(f));r=a.bindings_recover(True,True);assert r['ok'] and len(writes(f))==n
    assert r['managed']['slot_usage']['quarantined']==[0]
    f.status=0;assert apply(a)['ok'];assert f.map[64:66]==b'\xda\1'

def test_counter_discontinuity_no_link(rig):
    f,d,a,b=rig;assert apply(a)['ok'];before=f.map;f.counter=5
    r=apply(a,'mt',dict(target=47,hold=160,tap=65,duration=400));assert not r['ok'] and f.map==before
    assert a.bindings_recover(True,True)['ok'] and b.status()['uncertain_slots']==[1]
    r=apply(a,'mt',dict(target=47,hold=160,tap=65,duration=400));assert r['ok'],r      # nothing else is needed after the jump

def test_post_commit_refresh_failure_is_not_failed_write(rig,monkeypatch):
    f,d,a,b=rig
    def fail():raise IOError('simulated refresh timeout')
    monkeypatch.setattr(d,'read_make_break',fail)
    r=apply(a);assert r['ok'] and 'committed' in r['warning'] and f.map[64:66]==b'\xda\0'
    assert b.status()['records'][0]['slot']==0 and not b.status()['pending']
    doc=json.loads((b.folder/'usb-v1171-last.json').read_text());assert doc['bindings']['records'][0]['slot']==0
    assert any(e['operation']=='post_commit_refresh' for e in doc['events'])

def test_recover_pair_after_restart(rig):
    f,d,a,b=rig;f.status=2
    opt=dict(pair=[46,48],priority=0,alternative=True)
    assert not apply(a,'socd',opt)['ok'];d.usb_trace=UsbTrace();f.status=0
    assert a.bindings_recover(True,True)['ok'];assert not b.status()['pending'] and f.map==BASE

def test_auto_guard_still_requires_version_and_confirmation(rig,monkeypatch):
    f,d,a,b=rig;assert not a.bindings_apply('dks',OPT,None,False,True)['ok'] and not writes(f)
    monkeypatch.setattr(d,'read_version',lambda:dict(firmware='V29',protocol='V11',mcu2='V18'))
    assert not apply(a)['ok'] and not writes(f)

def test_first_counter_32bit_unverified_still_rejected():
    t=UsbTrace();t.managed_v30=True
    import pytest
    with pytest.raises(IOError):t.check_advanced(ack(0x60,0x10000),0x60)
    assert t.proof is None
