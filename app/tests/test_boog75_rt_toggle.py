import pytest
from drivers.boog75 import edit_table
from test_boog75_preview import ORIGINAL
from test_boog75_v19 import fullrig, ok, review, switch, bind
from boog75_bindings import Bindings

@pytest.mark.parametrize('make,release',[(.1,.1),(3.5,1),(2,2),(2,3),(2,0)])
def test_fixed_rejects_invalid(make,release):
    with pytest.raises(ValueError): edit_table(ORIGINAL,[32],make,release,mode=1)

def test_mixed_scope_and_return():
    x=edit_table(ORIGINAL,[32,46],2,1,mode=1)
    assert x[128:132]==bytes((32,1,20,10))
    assert {i for i,(a,b) in enumerate(zip(ORIGINAL,x)) if a!=b}=={129,130,131,185,186,187}
    y=edit_table(x,[32],2.5,None)
    assert y[128:132]==bytes((32,1,25,10))
    assert edit_table(y,[32,46],1,.3,mode=2)==ORIGINAL
    with pytest.raises(ValueError):edit_table(ORIGINAL,[32],2,None,mode=1)
    with pytest.raises(ValueError):edit_table(ORIGINAL,[32],2,1,mode=True)

def init(a,d):
    # Equivalent to empty managed journal after the user's resync.
    b=Bindings(d);s=b._start(b._live());b._save(s)

def test_hardware_model_modes_and_profiles(fullrig):
    f,d,a,c=fullrig;init(a,d)
    before=bytes(f.raw)
    assert not a.apply([32],2,1,1,False)['ok']; assert bytes(f.raw)==before
    ok(a.save_full_profile('Dynamic',True));ok(a.save_profile('Dynamic simple'))
    ok(a.apply([32],2,1,1,True));mixed=bytes(f.raw)
    assert mixed[128:132]==bytes((32,1,20,10));assert mixed[:128]==before[:128] and mixed[132:]==before[132:]
    ok(a.save_full_profile('Mixed',True));ok(a.save_profile('Mixed simple'))
    p=review(a,'Dynamic');assert p['trigger_changes'][0]['before_mode']==1 and p['trigger_changes'][0]['after_mode']==2
    switch(a,'Dynamic');assert bytes(f.raw)==before
    switch(a,'Mixed');assert bytes(f.raw)==mixed
    ok(a.load_profile('Dynamic simple'));assert bytes(f.raw)==before
    ok(a.load_profile('Mixed simple'));assert bytes(f.raw)==mixed
    ok(a.apply([32],1,.3,2,True));assert bytes(f.raw)==before

def test_advanced_rejected_with_fixed(fullrig):
    f,d,a,c=fullrig;init(a,d);ok(a.apply([32],2,1,1,True));n=len(f.writes)
    r=a.bindings_apply('toggle',dict(target=49),None,True,True)
    assert not r['ok'];assert all(p[2] in (2,0x5b,0x71,0x19) for p in f.writes[n:])

def test_unknown_advanced_map_blocks_mode_change(fullrig):
    f,d,a,c=fullrig;init(a,d);f.map=f.map[:64]+bytes([0xda,3])+f.map[66:];n=len(f.writes)
    r=a.apply([32],2,1,1,True);assert not r['ok'];assert not any(p[2]==0x70 for p in f.writes[n:])
