"""Managed binding transactions; simulated HID, not physical validation."""
import pytest
from drivers.boog75 import Boog75Driver
from boog75_web import Boog75Api
from boog75_bindings import Bindings, slot_packet, materialize, LIMIT
from boog75_dks import DksController, independent_depth_packet
from test_boog75_v14 import setup, ACTIONS
from test_boog75_v12 import BASE
from test_boog75_v15 import mt_packet


def dks(target=32,depths=None):return dict(target=target,depths=depths or [8,19,19,8],actions=ACTIONS)
def mt(target=47,duration=400):return dict(target=target,hold=160,tap=67,duration=duration)
def pair(keys=None):return dict(pair=keys or [46,48],priority=0,alternative=True)
def apply(a,kind,opts,edit=None):
    r=a.bindings_apply(kind,opts,edit,True);assert r['ok'],r;return r['managed']['records']
def remove(a,i):
    r=a.bindings_remove(i,True);assert r['ok'],r;return r['managed']['records']
def writes(f):return [p for p in f.writes if p[2] in (0x60,0x34,0x5a,0x70)]


def test_independent_remove_and_reuse(setup):
    f,d,a,c=setup
    assert not a.bindings_status()['managed']['initialized'] and not f.writes
    r=apply(a,'dks',dks());w=r[0];r=apply(a,'mt',mt());s=r[1]
    assert (w['slot'],s['slot'])==(0,1)
    assert f.map[64:66]==b'\xda\0' and f.map[94:96]==b'\xda\1'
    n=len(writes(f));assert remove(a,w['id'])==[s]
    assert f.map[64:66]==BASE[64:66] and f.map[94:96]==b'\xda\1'
    assert [p[2] for p in writes(f)[n:]]==[0x5a]*3
    assert a.bindings_status()['managed']['slot_usage']['protected']==[0]
    r=apply(a,'dks',dks(33));assert r[-1]['slot']==2
    assert [p[7] for p in writes(f)[n:] if p[2]==0x60]==[2]
    assert f.map[94:96]==bytes([218,1])
    remove(a,s['id']);remove(a,r[-1]['id']);assert f.map==BASE


def test_mix_slots_edit_and_remove_arbitrary(setup):
    f,d,a,c=setup
    r=apply(a,'dks',dks());w=r[0]
    r=apply(a,'dks',dks(33));e=r[-1]
    r=apply(a,'mt',mt());s=r[-1]
    r=apply(a,'mt',mt(49));g=r[-1]
    assert [x['slot'] for x in r]==[0,1,2,3]
    r=apply(a,'dks',dks(32,[8,20,25,3]),w['id']);w2=r[0]
    assert w2['slot']==4 and f.map[64:66]==b'\xda\x04'
    p=[p for p in writes(f) if p[2]==0x60][-1]
    assert p[7]==4 and p[9:13]==bytes([8,20,25,3]) and sum(p[1:])%256==0x55
    r=apply(a,'mt',mt(47,700),s['id']);assert r[2]['slot']==5 and r[2]['duration']==700
    assert [p[7] for p in writes(f) if p[2]==0x60][-1]==5
    assert f.map[66:68]==b'\xda\1' and f.map[98:100]==b'\xda\3'
    for i in (e['id'],w2['id'],g['id'],s['id']):remove(a,i)
    assert f.map==BASE


@pytest.mark.parametrize('kind',['socd','rs'])
def test_pair_toggle_coexistence(setup,kind):
    f,d,a,c=setup; original=bytes(f.raw)
    r=apply(a,'dks',dks());w=r[0]
    r=apply(a,'mt',mt());s=r[-1]
    opts=pair() if kind=='socd' else dict(pair=[46,48],priority=0,alternative=False)
    r=apply(a,kind,opts);p=r[-1]
    r=apply(a,'toggle',{'target':49});t=r[-1]
    r=apply(a,'toggle',{'target':50});u=r[-1]
    assert f.raw[4*49+1]==f.raw[4*50+1]==4
    if kind=='socd':
        r=apply(a,kind,{**opts,'priority':3},p['id']);assert r[2]['priority']==3
    remove(a,w['id']);remove(a,t['id']);assert f.raw[4*50+1]==4
    before=f.map;remove(a,p['id']);assert f.map==before and f.map[94:96]==b'\xda\1'
    remove(a,s['id']);remove(a,u['id']);assert f.map==BASE and bytes(f.raw)==original


def test_migrate_lifo_without_write(setup):
    f,d,a,c=setup
    assert a.dks_apply(32,8,19,ACTIONS,True,True)['ok'];assert a.mt_apply(47,160,67,400,True)['ok']
    n=len(writes(f));assert a.bindings_status()['managed']['migration_allowed']
    r=a.bindings_migrate(True);assert r['ok'],r
    assert len(writes(f))==n and len(r['managed']['records'])==2
    assert not a.dks_clear(True)['ok']
    remove(a,0);assert f.map[94:96]==b'\xda\1';remove(a,1);assert f.map==BASE
    assert a.bindings_status()['managed']['legacy']==[]
    assert not a.mt_apply(47,160,65,200,True)['ok']
    assert a.apply([46],1,.3)['ok']


@pytest.mark.parametrize('kind',['dks','mt','toggle','pair'])
def test_migrate_single(setup,kind):
    f,d,a,c=setup
    if kind=='dks':r=a.dks_apply(32,8,19,ACTIONS,True,True)
    elif kind=='mt':r=a.mt_apply(47,160,67,400,True)
    elif kind=='toggle':r=a.toggle_apply(47,True)
    else:r=a.socd_apply(0,True,True)
    assert r['ok'],r;n=len(writes(f));r=a.bindings_migrate(True);assert r['ok'],r;assert len(writes(f))==n
    remove(a,0);assert f.map==BASE


def test_migration_stale_or_pending(setup):
    f,d,a,c=setup;assert a.dks_apply(32,8,19,ACTIONS,True,True)['ok']
    f.map=b'\x1c'+f.map[1:];n=len(writes(f));assert not a.bindings_migrate(True)['ok'];assert len(writes(f))==n
    f.map=BASE[:64]+b'\xda\0'+BASE[66:];r=c._load();r['state']='pending';c._save(r)
    assert not a.bindings_status()['managed']['migration_allowed'] and not a.bindings_migrate(True)['ok']
    assert not a.bindings_apply('mt',mt(),None,True)['ok'] and len(writes(f))==n


def test_failed_edit_leaves_old_slot_and_recover(setup):
    f,d,a,c=setup;r=apply(a,'dks',dks());orig=f.map;f.dks_ack='bad';n=len(writes(f))
    assert not a.bindings_apply('dks',dks(32,[8,20,25,3]),r[0]['id'],True)['ok']
    assert f.map==orig and [p[2] for p in writes(f)[n:]]==[0x60]
    assert a.bindings_status()['managed']['pending']
    assert not a.bindings_remove(0,True)['ok'] and not a.bindings_apply('mt',mt(),None,True)['ok']
    f.dks_ack='ok';assert a.bindings_recover(True)['ok'];assert f.map==orig
    assert a.bindings_status()['managed']['records']==r;remove(a,0)


def test_failed_toggle_restores_original(setup):
    f,d,a,c=setup;before=bytes(f.raw);f.fail_once=True
    assert not a.bindings_apply('toggle',{'target':47},None,True)['ok'];assert bytes(f.raw)!=before and d.safety_status()['locked']
    assert a.bindings_status()['managed']['pending'];n=len(f.writes);assert not a.bindings_recover(True)['ok'] and len(f.writes)==n


def test_pair_bad_ack_recover(setup):
    f,d,a,c=setup;f.bad_ack=True
    assert not a.bindings_apply('socd',pair(),None,True)['ok'];assert a.bindings_status()['managed']['pending']
    f.bad_ack=False;assert a.bindings_recover(True)['ok'];assert not a.bindings_status()['managed']['records']
    assert [p[8] for p in writes(f) if p[2]==0x34]==[1,2]


@pytest.mark.parametrize('case',['wrong_version','foreign_slot','macro','unknown_mode','remap','consent','invalid_depth','bool_slot','wrong_options'])
def test_initial_guards(setup,case):
    f,d,a,c=setup;opts=dks();confirm=True
    if case=='wrong_version':f.wrong_version=True
    if case=='foreign_slot':f.map=b'\xda\x03'+f.map[2:]
    if case=='macro':f.map=b'\x98\0'+f.map[2:]
    if case=='unknown_mode':f.raw[1]=4
    if case=='remap':f.map=f.map[:64]+b'A\0'+f.map[66:]
    if case=='consent':confirm=False
    if case=='invalid_depth':opts['depths']=[8,8,25,3]
    if case=='bool_slot':opts['target']=True
    if case=='wrong_options':opts['slot']=0
    assert not a.bindings_apply('dks',opts,None,confirm)['ok'];assert not writes(f)


def test_conflicts_and_old_paths(setup):
    f,d,a,c=setup;apply(a,'dks',dks());n=len(writes(f))
    assert not a.bindings_apply('mt',mt(32),None,True)['ok']
    assert not a.bindings_apply('toggle',{'target':32},None,True)['ok']
    assert not a.bindings_apply('socd',pair([32,46]),None,True)['ok']
    assert not a.bindings_apply('mt',mt(),0,True)['ok']
    assert not a.bindings_remove(44,True)['ok']
    assert not a.dks_clear(True)['ok'] and not a.mt_apply(47,160,65,200,True)['ok']
    assert not a.remap_key(32,218,122)['ok'] and not a.remap_key(32,87,122)['ok'] and not a.apply([32],1,.3)['ok']
    assert len(writes(f))==n
    apply(a,'socd',pair());n=len(writes(f));assert not a.bindings_apply('rs',dict(pair=[49,50],priority=0,alternative=False),None,True)['ok'];assert len(writes(f))==n


@pytest.mark.parametrize('where',['map','table'])
def test_external_changes_block(setup,where):
    f,d,a,c=setup;apply(a,'dks',dks());n=len(writes(f))
    if where=='map':f.map=b'\x1c'+f.map[1:]
    else:f.raw[2]=11
    assert not a.bindings_remove(0,True)['ok'] and not a.bindings_apply('mt',mt(),None,True)['ok'];assert len(writes(f))==n


def test_capacity_offline(setup):
    f,d,a,c=setup;from boog75_socd import ELIGIBLE
    targets = [i for i, code in ELIGIBLE.items() if BASE[2*i] == code]
    table=bytes(f.raw); records=[dict(id=i,kind='dks',slot=i,**dks(t)) for i,t in enumerate(targets[:LIMIT])]
    m,t=materialize(BASE,table,records);assert sum(x==0xda for x in m[::2])==20
    assert slot_packet(records[-1],t)[7]==19
    with pytest.raises(ValueError):materialize(BASE,table,records+[dict(id=20,kind='toggle',target=targets[20])])
    bad=[*records[:-1],{**records[-1],'slot':0}]
    with pytest.raises(ValueError):materialize(BASE,table,bad)


MOVES=[('dks',dks(),dks(33),[33,46,47]),('mt',mt(),mt(49),[49]),('toggle',{'target':47},{'target':49},[49]),
       ('socd',pair(),pair([49,48]),[49,48]),('rs',dict(pair=[46,48],priority=0,alternative=False),dict(pair=[33,35],priority=0,alternative=False),[33,35])]


@pytest.mark.parametrize('kind,old,new,keys',MOVES)
def test_another_physical_key(setup,kind,old,new,keys):
    """25.12.2026: an assignment made for the wrong key could not be moved, only removed and made again."""
    f,d,a,c=setup; table=bytes(f.raw); other=apply(a,'mt',mt(50))[0]; m,t=f.map,bytes(f.raw)
    r=apply(a,kind,old)[-1]; n=len(writes(f)); q=apply(a,kind,new,r['id'])[-1]
    assert q['id']==r['id'] and {k:v for k,v in q.items() if k in new}==new and a.bindings_status()['managed']['records']==[other,q]
    if kind in ('dks','mt'):
        assert q['slot']!=r['slot'] and f.map[2*new['target']:][:2]==bytes([0xda,q['slot']]) and f.map[2*old['target']:][:2]==BASE[2*old['target']:][:2] and bytes(f.raw)==t
        assert {p[2] for p in writes(f)[n:]}=={0x60,0x5a}
    elif kind=='toggle':
        assert f.raw[4*49+1]==4 and bytes(f.raw[4*47:4*47+4])==t[4*47:4*47+4] and f.map==m and {p[2] for p in writes(f)[n:]}=={0x70}
    else:           # the keyboard holds one pair: one command with the new keys is all
        sent=writes(f)[n:]; assert len(sent)==1 and sent[0][2]==0x34 and list(new['pair'])==[v for v in sent[0] if v in new['pair']][:2] and f.map==m and bytes(f.raw)==t
    for bad in (dict(new,target=50) if 'target' in new else dict(new,pair=[50,48]), dict(new,target=77) if 'target' in new else dict(new,pair=[48,48])):       # taken by another assignment, protected
        n=len(writes(f)); assert not a.bindings_apply(kind,bad,q['id'],True)['ok'] and len(writes(f))==n
    assert not a.bindings_apply('toggle' if kind!='toggle' else 'mt',{'target':51} if kind!='toggle' else mt(51),q['id'],True)['ok']      # still the same kind
    assert apply(a,kind,old,q['id'])[-1]['id']==r['id']; remove(a,r['id']); assert f.map==m and bytes(f.raw)==t
    remove(a,other['id']); assert f.map==BASE and bytes(f.raw)==table


@pytest.mark.parametrize('kind,old,new',[m[:3] for m in MOVES if m[0]!='toggle'])
def test_interrupted_move_recovers(setup,kind,old,new):
    f,d,a,c=setup; r=apply(a,kind,old); m,t=f.map,bytes(f.raw)
    if kind in ('dks','mt'): f.dks_ack='bad'
    else: f.bad_ack=True
    assert not a.bindings_apply(kind,new,r[0]['id'],True)['ok'] and a.bindings_status()['managed']['pending']
    x=a.bindings_status()['managed']['pending_detail']; assert x['previous']==r[0] and x['desired']['id']==r[0]['id']
    f.dks_ack='ok'; f.bad_ack=False; n=len(writes(f)); assert a.bindings_recover(True)['ok'] and a.bindings_status()['managed']['records']==r and (f.map,bytes(f.raw))==(m,t)
    if kind in ('socd','rs'): sent=[p for p in writes(f)[n:] if p[2]==0x34]; assert len(sent)==1 and [v for v in sent[0] if v in old['pair']][:2]==old['pair']            # the old pair is told again
    assert apply(a,kind,new,r[0]['id'])[0]['id']==r[0]['id']; remove(a,r[0]['id']); assert f.map==BASE


def test_corrupt_new_journal(setup):
    f,d,a,c=setup;b=Bindings(d);b.folder.mkdir();b.path.write_text('{}')
    assert not a.bindings_status()['ok'];assert not a.bindings_apply('mt',mt(),None,True)['ok'];assert not a.apply([46],1,.3)['ok'];assert not writes(f)


def test_failed_map_rolls_back_and_recover(setup):
    f,d,a,c=setup;apply(a,'dks',dks());before=f.map;f.fail=True
    r=a.bindings_apply('mt',mt(),None,True);assert not r['ok'] and 'Write Lock' in r['error']
    assert f.map!=before and a.bindings_status()['managed']['pending'] and d.safety_status()['locked']
    n=len(f.writes);assert not a.bindings_recover(True)['ok'] and len(f.writes)==n
    # Simulate manual diagnosis in stock configurator and a fresh process.
    f.map=before;fresh=Boog75Driver(None,f);fresh.connect=lambda:{};a=Boog75Api(fresh)
    assert a.bindings_recover(True)['ok'] and f.map==before
    apply(a,'mt',mt());remove(a,0);remove(a,1);assert f.map==BASE


def test_recovery_rejects_unknown_state(setup):
    f,d,a,c=setup;f.dks_ack='bad';assert not a.bindings_apply('dks',dks(),None,True)['ok']
    f.map=b'\x1c'+f.map[1:];n=len(writes(f));assert not a.bindings_recover(True)['ok'];assert len(writes(f))==n


def values(f, i): return tuple(f.raw[4*i+1:4*i+4])


def test_distances_next_to_advanced_keys(setup):
    """22.12.2026: one Mod Tap on F stopped every change of distances."""
    f,d,a,c=setup; base=bytes(f.raw)
    apply(a,'mt',mt(49)); apply(a,'socd',pair()); apply(a,'toggle',{'target':1}); r=apply(a,'dks',dks())
    kept=f.map; own={i:values(f,i) for i in (49,1,32)}; n=len(writes(f))
    x=a.apply([33,46,48,49,32,1],0.1,0.1); assert x['ok'] and x['backup'],x
    assert {(k['index'],k['kind']) for k in x['kept']}=={(49,'mt'),(32,'dks'),(1,'toggle')}
    assert f.map==kept and {i:values(f,i) for i in own}==own and all(values(f,i)==(2,1,1) for i in (33,46,48))
    assert {p[2] for p in writes(f)[n:]}=={0x70}                                      # nothing but the table is written
    assert all(f.raw[4*i:4*i+4]==base[4*i:4*i+4] for i in range(81) if i not in (1,33,46,48))
    n=len(writes(f)); x=a.apply([33],0.1,0.1); assert x['ok'] and x['backup'] is None and len(writes(f))==n
    x=a.apply([49],0.5,None); assert not x['ok'] and x['local_guard'] and len(writes(f))==n
    for bad in ([],[81],[True],[33.0]): assert not a.apply(bad,0.1,0.1)['ok'] and len(writes(f))==n
    assert not a.apply([33],0.05,0.1)['ok'] and not a.apply([33],0.1,0.1,1,True)['ok'] and len(writes(f))==n      # modes stay blocked
    for q in list(r): remove(a,q['id'])
    assert f.map==BASE and all(values(f,i)==(2,1,1) for i in (33,46,48)) and values(f,1)==tuple(base[5:8])          # new distances outlive the bindings
    b=Bindings(d); assert not b._intent.exists()


@pytest.mark.parametrize('written',[False,True])
def test_distances_interrupted_before_the_journal(setup,written):
    f,d,a,c=setup; apply(a,'mt',mt(49)); b=Bindings(d); old=bytes(f.raw); save=Bindings._save
    if written:
        Bindings._save=lambda *x: (_ for _ in ()).throw(OSError('power lost'))
        try: assert not a.apply([33],0.3,0.4)['ok']
        finally: Bindings._save=save
        assert values(f,33)==(2,3,4)
    else:
        assert a.apply([33],0.3,0.4)['ok']; s=b._load(); f.raw=bytearray(old); s['table']=old.hex(); b._save(s)
        b._intent.write_text(__import__('json').dumps(dict(before=old.hex(),after=old.hex()[:-2]+'0b')))
    assert a.apply([34],0.5,0.6)['ok'] and values(f,34)==(2,5,6) and values(f,33)==((2,3,4) if written else tuple(old[133:136])) and not b._intent.exists()
    remove(a,b._load()['records'][0]['id']); assert f.map==BASE and values(f,34)==(2,5,6)


def test_distances_refuse_a_foreign_change(setup):
    f,d,a,c=setup; apply(a,'mt',mt(49)); f.raw[4*20+2]=33; n=len(writes(f)); journal=Bindings(d).path.read_bytes()
    x=a.apply([33],0.1,0.1); assert not x['ok'] and x['local_guard'] and len(writes(f))==n and Bindings(d).path.read_bytes()==journal


def reset(f, base):
    """The keyboard lost its settings, as on 22.12.2026: ordinary assignments, 1.0/1.0 everywhere, the journal still has a Mod Tap."""
    f.map=BASE; f.raw=bytearray(base); [f.raw.__setitem__(slice(4*i+1,4*i+4),bytes((2,10,10))) for i in range(81)]


@pytest.mark.parametrize('how',['distances','mode','remove','add','remap'])
def test_a_reset_keyboard_does_not_block(setup,how):
    f,d,a,c=setup; base=bytes(f.raw); apply(a,'mt',mt(49)); r=apply(a,'toggle',{'target':1}); reset(f,base); n=len(writes(f)); old=Bindings(d).path.read_bytes()
    if how=='distances': x=a.apply(list(range(81)),0.1,0.1); assert x['ok'] and all(values(f,i)==(2,1,1) for i in range(81))
    if how=='mode': x=a.apply([33],1.8,1.1,1,True); assert x['ok'] and values(f,33)==(1,18,11)
    if how=='remove': x=a.bindings_remove(r[0]['id'],True); assert x['ok'] and x['managed']['records']==[] and len(writes(f))==n          # nothing is sent
    if how=='add': x=a.bindings_apply('mt',mt(50),None,True); assert x['ok'] and [q['target'] for q in x['managed']['records']]==[50] and f.map[98:100]==BASE[98:100]
    if how=='remap': x=a.remap_key(12,123,122); assert x['ok'],x
    if how!='remap': assert {q['kind'] for q in x['forgotten']}=={'mt','toggle'}
    archive=list(Bindings(d).folder.glob('advanced-v16-pre-resync-*')); assert len(archive)==1 and archive[0].read_bytes()==old


@pytest.mark.parametrize('left',['pair','slot','toggle','macro','moving'])       # pair: alone, and the table is not that of a reset
def test_only_a_proved_reset_is_forgotten(setup,left,monkeypatch):
    f,d,a,c=setup; base=bytes(f.raw); apply(a,'socd',pair()) if left=='pair' else apply(a,'mt',mt(49))
    reset(f,base)
    if left=='pair': f.raw[4*20+2]=11
    if left=='slot': f.map=f.map[:66]+b'\xda\0'+f.map[68:]
    if left=='macro': f.map=f.map[:66]+b'\x98\0'+f.map[68:]
    if left=='toggle': f.raw[4*20+1]=4
    if left=='moving':
        real,seen=Bindings._live,[]
        def live(s): m,t=real(s); seen.append(1); return m,(t if len(seen)%2 else t[:-1]+b'\x0b')
        monkeypatch.setattr(Bindings,'_live',live)
    n=len(writes(f)); old=Bindings(d).path.read_bytes()
    assert not a.apply([33],0.1,0.1)['ok'] and not a.bindings_remove(0,True)['ok'] and len(writes(f))==n and Bindings(d).path.read_bytes()==old
    assert a.read()['ok'] and not a.bindings_status()['managed']['pair_unknown']


def pair_commands(f, n): return [p for p in writes(f)[n:] if p[2]==0x34]


@pytest.mark.parametrize('kind',['socd','rs'])
@pytest.mark.parametrize('beside',[False,True])
def test_a_pair_is_unknown_after_a_reset(setup,kind,beside):
    f,d,a,c=setup; base=bytes(f.raw); options={**pair(),**({'priority':0,'alternative':False} if kind=='rs' else {})}
    if beside: apply(a,'mt',mt(49))
    r=[q for q in apply(a,kind,options) if q['kind']==kind][0]; status=lambda: a.bindings_status()['managed']
    assert a.read()['ok'] and not status()['pair_unknown']                     # it works, and a reading changes nothing
    reset(f,base); n=len(writes(f)); assert a.read()['ok'] and status()['pair_unknown'] and len(writes(f))==n
    # Distances may be changed beside it, and it stays unknown until the keyboard has confirmed a command for a pair.
    x=a.apply([33],0.1,0.1); assert x['ok'] and values(f,33)==(2,1,1) and status()['pair_unknown'] and not pair_commands(f,n)
    assert [q['kind'] for q in status()['records']]==[kind] and [q['kind'] for q in x.get('forgotten',[])]==(['mt'] if beside else [])
    old=Bindings(d).path.read_bytes(); x=a.bindings_apply(kind,options,r['id'],True,True); assert x['ok'],x
    assert len(pair_commands(f,n))==1 and not status()['pair_unknown'] and Bindings(d).path.read_bytes()==old
    n=len(writes(f)); assert a.bindings_apply(kind,options,r['id'],True,True)['ok'] and len(writes(f))==n      # the same once more: nothing to send
    reset(f,base); d.usb_trace.proof=None; a.read(); assert status()['pair_unknown']; x=a.bindings_remove(r['id'],True,True); assert x['ok'],x
    assert status()['records']==[] and not status()['pair_unknown'] and len(pair_commands(f,n))==1


def test_an_unknown_pair_stays_unknown_without_a_reply(setup,monkeypatch):
    f,d,a,c=setup; base=bytes(f.raw); r=apply(a,'socd',pair())[0]; reset(f,base); a.read()
    monkeypatch.setattr(Bindings,'_ack',lambda s,p: (_ for _ in ()).throw(IOError('no reply')))
    assert not a.bindings_apply('socd',pair(),r['id'],True,True)['ok'] and a.bindings_status()['managed']['pair_unknown']
