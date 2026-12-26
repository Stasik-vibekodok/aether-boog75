"""Full profiles: actual managed protocol against simulated V30 HID."""
import copy,json
import pytest
from test_boog75_v161 import CounterDev,OPT,ack
from test_boog75_v3 import RGBDev,RGB
from test_boog75_v12 import BASE
from test_boog75_v16 import writes
from boog75_web import Boog75Api
from boog75_bindings import Bindings
from boog75_full_profiles import FullProfiles,atomic,validate_state
from drivers.boog75 import Boog75Driver
from boog75_usb import UsbTrace

class FullDev(CounterDev):
    def __init__(self):
        super().__init__();self.rgb=RGB;self.bad=False;self.fail_rgb=False;self.fail_slot_once=False
    def write(self,p):
        if p[2] in (0x18,0x19):
            if p[2]==0x18:
                self.writes.append(p)
                if self.fail_rgb:self.fail_rgb=False
                else:self.rgb=bytes(p[5:31])
                return 65
            r=bytearray(64);r[:4]=bytes([0,0x19,0,26]);r[4:30]=self.rgb;r[-1]=(0x55-sum(r[:-1]))&255;self.writes.append(p);self.rx.append(bytes(r));return 65
        if self.fail_slot_once and p[2]==0x60:
            self.fail_slot_once=False;self.status=2
            try:return super().write(p)
            finally:self.status=0
        return super().write(p)

@pytest.fixture
def fullrig(tmp_path,monkeypatch):
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
    f=FullDev();d=Boog75Driver(None,f);d.connect=lambda:{}
    a=Boog75Api(d);return f,d,a,FullProfiles(d)

def ok(r):assert r['ok'],r;return r

def bind(a,kind,opt):return ok(a.bindings_apply(kind,opt,None,True,True))
def review(a,name):return ok(a.preview_full_profile(name))['profile_preview']
def switch(a,name):return ok(a.apply_full_profile(name,review(a,name)['token'],True))

def make_profiles(a,mode='socd'):
    ok(a.save_full_profile('Daily',True));ok(a.remap_key(12,123,122));ok(a.apply([32],0.5,0.2));ok(a.apply_rgb({'brightness':3}))
    bind(a,'dks',OPT);bind(a,'mt',dict(target=47,hold=160,tap=65,duration=400));bind(a,mode,dict(pair=[46,48],priority=0,alternative=False));bind(a,'toggle',dict(target=49));ok(a.save_full_profile('Game',True))

@pytest.mark.parametrize('mode',['socd','rs'])
def test_roundtrip(fullrig,mode):
    f,d,a,c=fullrig;make_profiles(a,mode);game=c.capture();n=len(f.writes);preview=review(a,'Daily');assert preview['map_changes'] and preview['trigger_changes'] and preview['rgb_changed'];assert all(p[2] in (0x02,0x5b,0x71,0x19) for p in f.writes[n:]);assert not a.apply_full_profile('Daily',preview['token'],False)['ok'];switch(a,'Daily');assert c.capture()==a._profiles.full('Daily');d.usb_trace=UsbTrace();switch(a,'Game');assert c.capture()==game;assert not c.path.exists();assert all(p[2]!=0x75 for p in f.writes)
    n=len(f.writes);switch(a,'Game');assert all(p[2] in (0x02,0x5b,0x71,0x19) for p in f.writes[n:])

def test_portable_and_crud(fullrig):
    f,d,a,c=fullrig;make_profiles(a);n=len(f.writes);data=json.loads(ok(a.export_profile('Game'))['profile_text']);assert data['schema']==4;assert all('id' not in r and 'slot' not in r for r in data['bindings']);data['name']='Imported';ok(a.import_profile(json.dumps(data)));assert not a.import_profile(json.dumps(data))['ok'];ok(a.manage_profile('duplicate','Imported','Copy',True));ok(a.manage_profile('rename','Copy','Renamed',True));ok(a.manage_profile('delete','Renamed','',True));assert len(f.writes)==n;assert a._profiles.full('Imported')==a._profiles.full('Game')

def test_stale_and_invalid(fullrig):
    f,d,a,c=fullrig;ok(a.save_full_profile('Daily',True));p=review(a,'Daily');ok(a.apply([32],0.6,0.3));n=len(f.writes);assert not a.apply_full_profile('Daily',p['token'],True)['ok'];assert all(w[2] in (0x02,0x5b,0x71,0x19) for w in f.writes[n:]);bad=a._profiles.full('Daily');m=bad['map'];bad['map']=m[:4*77]+'41'+m[4*77+2:];a._profiles.save_full('Protected',bad);assert not a.preview_full_profile('Protected')['ok'];bad['map']='94'+m[2:];a._profiles.save_full('Special',bad);assert not a.preview_full_profile('Special')['ok']

@pytest.mark.parametrize('error',['slot','rgb'])
def test_rollback(fullrig,error):
    f,d,a,c=fullrig;make_profiles(a);switch(a,'Daily');original=c.capture();p=review(a,'Game');
    if error=='slot':f.fail_slot_once=True
    else:f.fail_rgb=True
    r=a.apply_full_profile('Game',p['token'],True);assert not r['ok'],r;assert 'restored and verified' in r['error'],r;assert c.capture()==original;assert not c.path.exists()
    if error=='slot':assert c.b.status()['uncertain_slots']

def test_interruption_restart(fullrig,monkeypatch):
    f,d,a,c=fullrig;make_profiles(a);original=c.capture();p=review(a,'Daily');real=FullProfiles._checkpoint
    def crash(self,j,old,new,op):
        real(self,j,old,new,op);raise KeyboardInterrupt()
    monkeypatch.setattr(FullProfiles,'_checkpoint',crash)
    with pytest.raises(KeyboardInterrupt):a.apply_full_profile('Daily',p['token'],True)
    monkeypatch.setattr(FullProfiles,'_checkpoint',real);d.usb_trace=UsbTrace();a=Boog75Api(d);assert ok(a.list_profiles())['profile_recovery']['pending'];n=len(f.writes);assert not a.apply_rgb({'brightness':5})['ok'];assert not a.bindings_apply('dks',OPT,None,True,True)['ok'];assert not a.remap_key(12,122,123)['ok'];assert len(f.writes)==n;ok(a.recover_full_profile(True));assert c.capture()==original

def test_unknown_partial_no_write(fullrig):
    f,d,a,c=fullrig;ok(a.save_full_profile('Daily',True));old=c.capture();atomic(c.path,dict(schema=1,device='36B5:2F8F',name='Daily',phase='apply',original=old,target=old,allowed=[old]));f.raw[2]=17;n=len(f.writes);r=a.recover_full_profile(True);assert not r['ok'] and c.path.exists();assert all(p[2] in (0x02,0x5b,0x71,0x19) for p in f.writes[n:]);assert not a.apply([1],1.0,0.3)['ok']

def test_quarantine_and_research(fullrig):
    f,d,a,c=fullrig;bind(a,'dks',OPT);ok(a.save_full_profile('Game',True));s=c.b._load();s['uncertain_slots']=list(range(1,20));c.b._save(s);bad=a._profiles.full('Game');bad['bindings'].append(dict(kind='mt',target=47,hold=160,tap=65,duration=400));a._profiles.save_full('Too many',bad);assert not a.preview_full_profile('Too many')['ok'];bad['bindings'][0]['depths']=[8,19,25,8];with_error=False
    with pytest.raises(ValueError):validate_state(bad)

def test_crash_after_slot_ack_before_link(fullrig,monkeypatch):
    f,d,a,c=fullrig;make_profiles(a);switch(a,'Daily');original=c.capture();p=review(a,'Game');real=Bindings._write_expected
    def crash(self,*args,**kw):raise KeyboardInterrupt()
    monkeypatch.setattr(Bindings,'_write_expected',crash)
    with pytest.raises(KeyboardInterrupt):a.apply_full_profile('Game',p['token'],True)
    assert c.b.status()['pending'] and c.path.exists()
    monkeypatch.setattr(Bindings,'_write_expected',real);d.usb_trace=UsbTrace();ok(a.recover_full_profile(True));assert c.capture()==original

def test_rgb_only_keeps_bindings(fullrig):
    f,d,a,c=fullrig;make_profiles(a);target=c.capture();target['rgb']=RGB.hex();a._profiles.save_full('Light',target);p=review(a,'Light');n=len(f.writes);ok(a.apply_full_profile('Light',p['token'],True));assert all(w[2] not in (0x60,0x34,0x5a,0x70) for w in f.writes[n:]);assert c.capture()==target


def test_match_profiles_read_only(fullrig):
    f,d,a,c=fullrig;make_profiles(a);n=len(f.writes)
    assert ok(a.match_full_profiles())['matching_profiles']==['Game']
    assert all(w[2] in (0x02,0x5b,0x71,0x19) for w in f.writes[n:])
    ok(a.apply_rgb({'brightness':4}));assert ok(a.match_full_profiles())['matching_profiles']==[]
