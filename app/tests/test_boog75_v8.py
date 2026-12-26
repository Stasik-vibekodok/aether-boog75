import json
import pytest
from test_boog75_v4 import setup
from test_boog75_preview import ORIGINAL
from test_boog75_v3 import RGB
from boog75_profiles import Profiles

@pytest.mark.parametrize('rgb',[None,RGB])
def test_profile_transfer(setup,rgb):
    f,d,a=setup
    a._profiles.save('Original',ORIGINAL,rgb)
    exported=a.export_profile('Original'); assert exported['ok']
    rec=json.loads(exported['profile_text']); rec['name']='Copy'
    assert a.import_profile(json.dumps(rec))['ok']
    assert a._profiles.load_combined('Copy')==(ORIGINAL,rgb)
    assert not a.import_profile(json.dumps(rec))['ok']
    assert f.writes==[]

@pytest.mark.parametrize('change',[{'device':'other'},{'schema':True},{'table':'00'},{'table':ORIGINAL[:2].hex()+'0000'+ORIGINAL[4:].hex()},{'extra':1},{'name':''},{'schema':2},{'rgb':RGB.hex()}])
def test_bad_import(setup,change):
    f,d,a=setup
    rec=dict(schema=1,device='36B5:2F8F',name='New',table=ORIGINAL.hex());rec.update(change)
    assert not a.import_profile(json.dumps(rec))['ok'];assert a._profiles.names()==[] and f.writes==[]

def test_duplicate_and_size(setup):
    f,d,a=setup
    assert not a.import_profile('{"schema":1,"schema":2}')['ok']
    assert not a.import_profile(' '*8193)['ok'];assert not a.import_profile([])['ok'];assert f.writes==[]

def test_snapshot_reads_only(setup):
    f,d,a=setup
    r=a.diagnostic_snapshot();assert r['ok'] and r['diagnostic_complete']
    doc=json.loads(r['diagnostic_text']);assert len(doc['reads']['trigger_table']['data'])==81
    assert len(doc['reads']['keymap']['data'])==81 and 'DKS slots' in doc['unavailable']
    assert [p[2] for p in f.writes]==[2]+[0x71]*6+[0x19]+[0x5b]*3

def test_partial_snapshot(setup):
    f,d,a=setup; f.bad_map=True
    r=a.diagnostic_snapshot();assert r['ok'] and not r['diagnostic_complete']
    doc=json.loads(r['diagnostic_text']);assert not doc['reads']['keymap']['ok'] and doc['reads']['rgb']['ok']
    assert set(p[2] for p in f.writes)=={2,0x71,0x19,0x5b}
