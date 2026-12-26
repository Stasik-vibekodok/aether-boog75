"""Mock device tests: source-defined MT and toggle; no hardware verification."""
import pytest
from boog75_extra import mt_packet, ExtraController
from boog75_dks import independent_depth_packet
from test_boog75_v14 import DksDev, ACTIONS, setup
from test_boog75_v12 import BASE
from test_boog75_preview import ORIGINAL


def test_mt_packet():
    p=mt_packet(1,10,3,400,160,65)
    assert p[1:17]==bytes.fromhex('00 60 00 16 10 04 01 00 0a 03 90 01 a0 00 41 00')
    assert len(p)==65 and sum(p[1:])%256==0x55 and p[17:-1]==bytes(47)

@pytest.mark.parametrize('args',[(2,10,3,200,160,65),(0,0,3,200,160,65),(0,10,41,200,160,65),(0,10,3,9,160,65),(0,10,3,1001,160,65),(0,10,3,200,1,65),(0,10,3,200,65,0x0A),(0,10,3,200,0x94,65),(0,10,3,200,0,65),(0,10,3,200,65,65),(False,10,3,200,160,65)])
def test_mt_invalid(args):
    with pytest.raises(ValueError): mt_packet(*args)


def test_mt_roundtrip(setup):
    f,d,a,c=setup
    r=a.mt_apply(47,160,65,400,True);assert r['ok'],r
    assert r['mt']['slot']==0 and r['mt']['state']=='acknowledged' and f.map==BASE[:94]+b'\xda\0'+BASE[96:]
    assert [p for p in f.writes if p[2]==0x60]==[mt_packet(0,10,3,400,160,65)]
    assert not a.dks_apply(32,10,19,ACTIONS,True,True)['ok']
    assert not a.socd_apply(0,True,True)['ok']
    assert not a.toggle_apply(46,True)['ok']
    assert not a.apply([46],1,.3)['ok']
    assert not a.remap_key(12,123,122)['ok']
    r=a.extra_clear('mt',True);assert r['ok'],r
    assert r['mt']['state']=='cleared' and f.map==BASE
    assert len([p for p in f.writes if p[2]==0x60])==1


def test_combined_lifo(setup):
    f,d,a,c=setup
    r=a.dks_apply(32,8,19,ACTIONS,True,True);assert r['ok'],r
    parent=f.map
    assert not a.mt_apply(32,160,65,200,True)['ok']
    r=a.mt_apply(47,160,65,200,True);assert r['ok'],r
    assert r['mt']['slot']==1 and f.map==parent[:94]+b'\xda\x01'+parent[96:]
    assert [p for p in f.writes if p[2]==0x60][-1]==mt_packet(1,10,3,200,160,65)
    n=len(f.writes);assert not a.dks_clear(True)['ok'] and not a.socd_clear(True)['ok'] and len(f.writes)==n
    assert a.extra_clear('mt',True)['ok'] and f.map==parent
    assert a.dks_clear(True)['ok'] and f.map==BASE


def test_mt_bad_ack(setup):
    f,d,a,c=setup;f.dks_ack='bad'
    assert not a.mt_apply(47,160,65,200,True)['ok']
    assert a.socd_status()['mt']['state']=='pending' and f.map==BASE and not any(p[2]==0x5a for p in f.writes)
    assert a.extra_clear('mt',True)['ok'] and f.map==BASE


def test_mt_pending_combined(setup):
    f,d,a,c=setup;assert a.dks_apply(32,10,19,ACTIONS,True,True)['ok'];parent=f.map;f.dks_ack='bad'
    assert not a.mt_apply(47,160,65,200,True)['ok'] and f.map==parent
    assert not a.dks_clear(True)['ok'];assert a.extra_clear('mt',True)['ok'] and f.map==parent
    assert a.dks_clear(True)['ok'] and f.map==BASE

@pytest.mark.parametrize('case',['version','unknown_slot','macro','mode','consent','pair','changed_target'])
@pytest.mark.parametrize('kind',['mt','toggle'])
def test_extra_guards(setup,case,kind):
    f,d,a,c=setup
    if case=='version':f.wrong_version=True
    if case=='unknown_slot':f.map=b'\xda\x02'+f.map[2:]
    if case=='macro':f.map=b'\x98\x01'+f.map[2:]
    if case=='mode':f.raw[1]=4
    if case=='pair':assert a.socd_apply(0,True,True)['ok']
    if case=='changed_target':f.map=f.map[:94]+b'B\0'+f.map[96:]
    n=len(f.writes)
    r=a.mt_apply(47,160,65,200,case!='consent') if kind=='mt' else a.toggle_apply(47,case!='consent')
    assert not r['ok'] and all(p[2] not in (0x60,0x70,0x5a) for p in f.writes[n:])


def test_toggle_roundtrip(setup):
    f,d,a,c=setup;before=bytes(f.raw)
    r=a.toggle_apply(47,True);assert r['ok'],r
    assert bytes(f.raw)==before[:189]+b'\x04'+before[190:] and f.map==BASE
    assert r['keys'][47]['mode']==4
    assert len([p for p in f.writes if p[2]==0x70])==6
    assert not a.apply([46],1,.3)['ok'] and not a.mt_apply(46,160,65,200,True)['ok']
    r=a.extra_clear('toggle',True);assert r['ok'],r
    assert bytes(f.raw)==before and r['keys'][47]['mode']==2


def test_toggle_rollback(setup):
    f,d,a,c=setup;before=bytes(f.raw);f.fail_once=True
    assert not a.toggle_apply(47,True)['ok'] and bytes(f.raw)!=before and d.safety_status()['locked']
    assert a.socd_status()['toggle']['state']=='pending'
    n=len(f.writes);assert not a.extra_clear('toggle',True)['ok'] and len(f.writes)==n

@pytest.mark.parametrize('kind',['mt','toggle'])
def test_external_changes(setup,kind):
    f,d,a,c=setup
    assert (a.mt_apply(47,160,65,200,True) if kind=='mt' else a.toggle_apply(47,True))['ok']
    f.map=b'\x1c'+f.map[1:];n=len(f.writes)
    assert not a.extra_clear(kind,True)['ok'] and not any(p[2] in (0x5a,0x70) for p in f.writes[n:])


def test_toggle_external_trigger(setup):
    f,d,a,c=setup;assert a.toggle_apply(47,True)['ok'];f.raw[2]=11;n=len(f.writes)
    assert not a.extra_clear('toggle',True)['ok'] and not any(p[2]==0x70 for p in f.writes[n:])


def test_independent_offline():
    p=independent_depth_packet([8,20,25,3],ACTIONS);assert p[9:13]==bytes([8,20,25,3]) and sum(p[1:])%256==0x55
    for v in ([8,8,25,3],[8,20,3,3],[0,20,25,3],[8,20,37,3],[True,20,25,3]):
        with pytest.raises(ValueError):independent_depth_packet(v,ACTIONS)
