"""1.3: source-derived packets, capture regression, journal compatibility and guardrails.
Fake HID validates framing/transactions, not actual switch behavior.
"""
import json
from pathlib import Path
import pytest
from boog75_socd import BASE_CODES, ELIGIBLE, packet, SocdController
from test_boog75_v12 import setup, BASE, frames


def writes(f):
    return [p for p in f.writes if p[2] in (0x34,0x5a)]


def test_baseline():
    assert len(BASE_CODES)==81 and BASE[::2]==BASE_CODES and BASE[1::2]==bytes(81)
    assert set(ELIGIBLE)==set(range(81))-{77}
    assert (ELIGIBLE[13],ELIGIBLE[43])==(0x7c,0xdc)


@pytest.mark.parametrize('mode,kind,clear_kind', [('socd',1,2),('rs',2,1)])
@pytest.mark.parametrize('pair',[(32,47),(78,80),(71,79),(48,46),(1,12),(31,66)])
def test_source_packets(mode,kind,clear_kind,pair):
    priority,alt=(3,True) if mode=='socd' else (0,False)
    p=packet(priority,alt,pair=pair,mode=mode)
    # WebHID body layout independently transcribed from stock index.tsx.
    expected=bytes([0,0x34,0,10,0,0,0,kind,0,priority+(128 if alt else 0),*pair])+bytes(51)
    assert p==b'\0'+expected+bytes([(0x55-sum(expected))%256])
    q=packet(0,False,pair=pair,mode=mode,clear=True)
    assert q[8]==clear_kind and q[10:13]==b'\0\xff\xff' and sum(q[1:])%256==0x55


def test_rs_golden():
    assert packet(0,False,mode='rs')[1:]==bytes.fromhex('00 34 00 0a 00 00 00 02 00 00 2e 30')+bytes(51)+b'\xb7'
    # Unlabelled earlier 0x34 clear-shaped frame matches source RS clear.
    # It does NOT establish an actual RS activation/deactivation.
    assert packet(0,False,mode='rs',clear=True)[1:]==bytes.fromhex(json.loads((Path(__file__).parent/'fixtures/boog75-rs-clear-shaped.json').read_text())['hex'])


@pytest.mark.parametrize('pair',[[32,32],[77,46],[True,48],['46',48],[46.0,48],[-1,48],[81,48],[],None,[46,48,32],{'a':46,'b':48}])
def test_invalid_pair_no_write(setup,pair):
    f,d,a,c=setup
    assert not a.socd_apply(0,True,True,pair,'socd')['ok'] and not f.writes and not c.path.exists()


@pytest.mark.parametrize('mode,priority,alt',[('rs',1,False),('rs',0,True),('DKS',0,False),(None,0,False)])
def test_mode_options(setup,mode,priority,alt):
    f,d,a,c=setup
    assert not a.socd_apply(priority,alt,True,[46,48],mode)['ok'] and not f.writes


@pytest.mark.parametrize('mode,pair',[('socd',[32,47]),('rs',[46,48]),('rs',[78,80])])
def test_roundtrip_pair(setup,mode,pair):
    f,d,a,c=setup
    assert a.socd_status()['binding_indices']==list(ELIGIBLE)
    assert a.socd_apply(0,mode=='socd',True,pair,mode)['ok']
    st=SocdController(d).status()
    assert st['pair']==pair and st['mode']==mode and st['state']=='acknowledged'
    r=json.loads(c.path.read_text()); assert r['schema']==2 and bytes.fromhex(r['keymap'])==BASE
    assert not a.socd_apply(0,False,True,[32,47],'rs')['ok']
    assert not a.remap_key(12,123,122)['ok']
    assert a.socd_clear(True)['ok'] and f.map==BASE
    packets=writes(f)
    assert packets[0]==packet(0,mode=='socd',pair=pair,mode=mode)
    assert packets[1]==packet(0,False,pair=pair,mode=mode,clear=True)
    assert len(packets)==5 and all(p[2]==0x5a for p in packets[2:])
    assert c.status()['state']=='cleared'


def test_schema1_migration(setup):
    f,d,a,c=setup
    c.folder.mkdir(); c.path.write_text(json.dumps(dict(schema=1,device='36B5:2F8F V30/V11/V18',state='acknowledged',priority=0,alternative=True,keymap=BASE.hex())))
    assert c.status()['pair']==[46,48] and c.status()['mode']=='socd'
    assert not a.socd_apply(0,False,True,[32,47],'rs')['ok'] and not f.writes
    assert a.socd_clear(True)['ok'] and writes(f)[0]==packet(clear=True)
    assert a.socd_apply(0,False,True,[32,47],'rs')['ok']
    assert json.loads(c.path.read_text())['schema']==2


@pytest.mark.parametrize('change',[(32,65,0),(47,83,1),(12,0xda,0)])
def test_map_guard(setup,change):
    f,d,a,c=setup; i,code,param=change
    f.map=f.map[:2*i]+bytes([code,param])+f.map[2*i+2:]
    assert not a.socd_apply(0,False,True,[32,47],'rs')['ok']
    assert not writes(f) and not c.path.exists()


def test_uncertain_rs(setup):
    f,d,a,c=setup; f.bad_ack=True
    assert not a.socd_apply(0,False,True,[32,47],'rs')['ok']
    assert c.status()['state']=='pending' and c.status()['mode']=='rs'
    n=len(f.writes); assert not a.socd_apply(0,True,True)['ok'] and len(f.writes)==n
    f.bad_ack=False; assert a.socd_clear(True)['ok']
    assert writes(f)[1]==packet(0,False,mode='rs',clear=True)


def test_schema2_invalid_blocks(setup):
    f,d,a,c=setup; c.folder.mkdir()
    c.path.write_text(json.dumps(dict(schema=2,device='36B5:2F8F V30/V11/V18',state='acknowledged',priority=0,alternative=False,keymap=BASE.hex(),mode='rs',pair=[77,48])))
    assert not a.socd_status()['ok'] and not a.socd_clear(True)['ok'] and not f.writes
