import pytest
from boog75_bindings import Bindings
from test_boog75_v16 import setup, apply, dks, mt, pair, writes, BASE

def stale(setup):
    f,d,a,c=setup
    apply(a,'dks',dks());apply(a,'mt',mt());apply(a,'socd',pair());apply(a,'toggle',{'target':1})
    b=Bindings(d); old=b._load();old['uncertain_slots']=[2];b._save(old)
    f.map=BASE; f.raw=bytearray(bytes.fromhex(old['table']));f.raw[2]=14
    return f,d,a,b

def test_resync_reproduces_report(setup):
    f,d,a,b=stale(setup); before=b.path.read_bytes();n=len(writes(f))
    r=a.bindings_resync(True);assert r['ok'],r
    assert len(writes(f))==n
    assert b.status()['records']==[] and b.status()['uncertain_slots']==[0,1,2]
    from pathlib import Path
    assert Path(r['managed']['resync_archive']).read_bytes()==before
    assert a.apply([32],1.2,.3)['ok']
    assert apply(a,'dks',dks())[0]['slot']==3

def test_a_reset_beside_a_pair_no_longer_blocks(setup):
    # Until 2.0.12 a pair in the journal kept everything closed until a resync, because the keyboard cannot be asked for it.
    f,d,a,b=stale(setup); before=b.path.read_bytes();n=len(writes(f));r=a.apply([32],1.2,.3)
    assert r['ok'] and {p[2] for p in writes(f)[n:]}=={0x70}, 'the pair is not sent by itself'
    s=b.status(); assert [q['kind'] for q in s['records']]==['socd'] and s['pair_unknown'] and s['uncertain_slots']==[0,1,2]
    archive,=b.folder.glob('advanced-v16-pre-resync-*'); assert archive.read_bytes()==before
    assert a.bindings_remove(s['records'][0]['id'],True)['ok'] and b.status()['records']==[] and not b.status()['pair_unknown']

@pytest.mark.parametrize('case',['consent','reference','macro','toggle','pending','match'])
def test_resync_rejects_unsafe(setup,case):
    f,d,a,b=stale(setup)
    if case=='reference': f.map=b'\xda\0'+f.map[2:]
    if case=='macro': f.map=b'\x98\0'+f.map[2:]
    if case=='toggle': f.raw[1]=4
    if case=='pending':
        old=b._load();old['pending']={'desired':old['records'][1:]};b._save(old)
    if case=='match': f.map,table=b._expected(b._load(),b._load()['records']);f.raw=bytearray(table)
    old=b.path.read_bytes();n=len(writes(f));r=a.bindings_resync(case!='consent');assert not r['ok'],r
    assert len(writes(f))==n and b.path.read_bytes()==old
    assert not list(b.folder.glob('advanced-v16-pre-resync-*'))
