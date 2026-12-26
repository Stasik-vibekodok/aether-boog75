"""Portable V30 profiles and durable, guarded multi-operation rollback.
No slot read/erase. Slot addresses and local binding IDs are never exported.
"""
import copy
import hashlib
import json
from boog75_bindings import Bindings, LIMIT, SLOT, PAIR, atomic, materialize, portable, writable_slots
from boog75_dks import packet
from drivers.boog75 import validate, validate_rgb, validate_rgb_write, decode_rgb, validate_keymap, can_remap, validate_trigger_record

DEVICE='36B5:2F8F'
MAX_BYTES=8_000_000                      # with macros of 300 steps, as in a file of macros

def parse(text):
    if not isinstance(text,str) or len(text.encode('utf-8'))>MAX_BYTES:raise ValueError('Profile JSON is too large')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError('Duplicate JSON field')
            d[k]=v
        return d
    return json.loads(text,object_pairs_hook=unique)

def unhex(v,n):
    if not isinstance(v,str) or len(v)!=2*n:raise ValueError('Invalid hex size')
    b=bytes.fromhex(v)
    if len(b)!=n:raise ValueError('Invalid hex data')
    return b

def assigned(records,free=range(LIMIT)):
    free=iter(free);out=[]
    for i,r in enumerate(records):
        x=dict(id=i,**copy.deepcopy(r))
        if r['kind'] in SLOT:
            try:x['slot']=next(free)
            except StopIteration:raise ValueError('Insufficient non-quarantined slots') from None
        out.append(x)
    return out

def validate_state(s):
    if not isinstance(s,dict) or set(s)!={'map','table','rgb','bindings'}:raise ValueError('Invalid full profile fields')
    m=validate_keymap(unhex(s['map'],162));t=validate(unhex(s['table'],324));validate_rgb(unhex(s['rgb'],26))
    for i in range(1,324,4): validate_trigger_record(*t[i:i+3])
    rr=s['bindings']
    if not isinstance(rr,list) or len(rr)>LIMIT:raise ValueError('Invalid binding list')
    for r in rr:
        if not isinstance(r,dict) or 'id' in r or 'slot' in r:raise ValueError('Profile must not contain hardware slot or ID')
        if r.get('kind')=='dks':
            ds=r['depths']
            if not isinstance(ds,list) or len(ds)!=4 or ds[0]!=ds[3] or ds[1]!=ds[2]:raise ValueError('A full profile keeps only DKS with equal depths 1/4 and 2/3: edit this DKS or remove it, then save again')
            packet(ds[0],ds[1],r['actions'],True)
    materialize(m,t,assigned(rr))
    return copy.deepcopy(s)

def map_changes(a,b):
    changes=[]
    for i in range(81):
        x,y=a[2*i:2*i+2],b[2*i:2*i+2]
        if x==y:continue
        if not can_remap(i,x,y):raise ValueError(f'Protected or unsupported remap at key {i}')
        changes.append(dict(index=i,before=x[0],after=y[0]))
    return changes

def digest(a,b,quarantine):
    return hashlib.sha256(json.dumps([a,b,quarantine],sort_keys=True,separators=(',',':')).encode()).hexdigest()

class FullProfiles:
    def __init__(self,driver,folder=None):
        self.d=driver;self.b=Bindings(driver,folder,normal=True);self.path=self.b.folder/'profile-v19-recovery.json'
    def guard(self):
        if self.path.exists():raise IOError('Profile switch interrupted. Open Profiles and recover before any hardware write.')
    def status(self):
        if not self.path.exists():return {'pending':False}
        j=self._journal();return {'pending':True,'name':j['name'],'phase':j['phase'],'path':str(self.path)}
    def _journal(self):
        j=parse(self.path.read_text(encoding='utf-8'))
        if set(j)!={'schema','device','name','phase','original','target','allowed'} or j['schema']!=1 or j['device']!=DEVICE or j['phase'] not in ('apply','rollback') or not isinstance(j['name'],str) or not isinstance(j['allowed'],list) or not 1<=len(j['allowed'])<=2:raise ValueError('Invalid profile recovery journal')
        for s in [j['original'],j['target'],*j['allowed']]:validate_state(s)
        return j
    def _read(self):
        m,t=self.b._live();s=self.b._start((m,t))
        state=dict(map=s['map'],table=s['table'],rgb=self.d._read_rgb().hex(),bindings=portable(s['records']))
        return validate_state(state),s
    def capture(self):
        self.guard()
        with self.d.transaction():return self._read()[0]
    def _preflight(self,old,new,ledger):
        if old['rgb']!=new['rgb']:
            validate_rgb_write(bytes.fromhex(old['rgb']));validate_rgb_write(bytes.fromhex(new['rgb']))
        changes=map_changes(bytes.fromhex(old['map']),bytes.fromhex(new['map']))
        if all(old[k]==new[k] for k in ('map','table','bindings')):
            return changes
        # Rebuild in ascending order after unlinking. Quarantined neighbors stay protected.
        free=len(writable_slots(set(ledger['uncertain_slots'])))
        for s in (old,new):
            if sum(r['kind'] in SLOT for r in s['bindings'])>free:raise IOError('Not enough non-quarantined slots for profile or rollback')
        return changes
    def preview(self,target):
        self.guard();target=validate_state(target)
        with self.d.transaction():
            old,ledger=self._read();changes=self._preflight(old,target,ledger)
            a,b=bytes.fromhex(old['table']),bytes.fromhex(target['table'])
            return dict(token=digest(old,target,ledger['uncertain_slots']),map_changes=changes,trigger_changes=[dict(index=i,before_mode=a[4*i+1],after_mode=b[4*i+1],before=[a[4*i+2]/10,a[4*i+3]/10],after=[b[4*i+2]/10,b[4*i+3]/10]) for i in range(81) if a[4*i:4*i+4]!=b[4*i:4*i+4]],rgb_changed=old['rgb']!=target['rgb'],rgb_before=decode_rgb(bytes.fromhex(old['rgb'])),rgb_after=decode_rgb(bytes.fromhex(target['rgb'])),bindings_before=old['bindings'],bindings_after=target['bindings'],quarantined=ledger['uncertain_slots'],unchanged=old==target)
    def _checkpoint(self,j,old,new,op):
        # Only one known transition may be in flight. If interrupted, either
        # endpoint is allowed, after any nested binding recovery succeeds.
        if self._read()[0]!=old:raise IOError('State changed before profile step; no write')
        j['allowed']=[old,new];atomic(self.path,j)
        op()
        actual,_=self._read()
        if actual!=new:raise IOError('Profile step readback differs; recovery retained')
        j['allowed']=[new];atomic(self.path,j)
        return actual
    def _transition(self,j,old,target):
        if old==target:return
        _,ledger=self._read();self._preflight(old,target,ledger)
        # Keep bindings in place for RGB-only changes. Otherwise unlink before
        # changing base settings and recreate using the acknowledged allocator.
        if any(old[k]!=target[k] for k in ('map','table','bindings')):
            while old['bindings']:
                _,ledger=self._read();r=ledger['records'][-1]
                nxt={**old,'bindings':old['bindings'][:-1]}
                old=self._checkpoint(j,old,nxt,lambda:self.b.remove_binding(r['id'],True))
            for field in ('map','table'):
                if old[field]==target[field]:continue
                x,y=bytes.fromhex(old[field]),bytes.fromhex(target[field]);nxt={**old,field:target[field]}
                if field=='map':op=lambda:self.d._verified_keymap(x,y,str(self.path))
                else:op=lambda:self.d._write_verified(x,y)
                old=self._checkpoint(j,old,nxt,op)
            for r in target['bindings']:
                nxt={**old,'bindings':old['bindings']+[r]}
                old=self._checkpoint(j,old,nxt,lambda:self.b.apply_binding(r['kind'],{k:v for k,v in r.items() if k!='kind'},None,True))
        if old['rgb']!=target['rgb']:
            nxt={**old,'rgb':target['rgb']}
            self._checkpoint(j,old,nxt,lambda:self.d._set_rgb_raw(bytes.fromhex(old['rgb']),bytes.fromhex(target['rgb'])))
    def _recover(self,j):
        self.d.ensure_write_unlocked()
        if j['original']['rgb']!=j['target']['rgb']:
            validate_rgb_write(bytes.fromhex(j['original']['rgb']));validate_rgb_write(bytes.fromhex(j['target']['rgb']))
        s=self.b._load()
        if s and s['pending']:
            # Check nested journal belongs to this exact outer transition before
            # letting it write. Map/table must match one of its own endpoints.
            candidates=[dict(map=s['map'],table=s['table'],rgb=self.d._read_rgb().hex(),bindings=portable(r)) for r in (s['records'],s['pending']['desired'])]
            if any(c not in j['allowed'] for c in candidates):raise IOError('Nested journal does not match profile checkpoint; no recovery write')
            self.b.recover(True)
        old,_=self._read()
        if old not in j['allowed']:raise IOError('Unknown partial/external change; no recovery write; journal retained')
        j['phase']='rollback';j['allowed']=[old];atomic(self.path,j)
        self._transition(j,old,j['original'])
        if self._read()[0]!=j['original']:raise IOError('Profile rollback verification failed')
        self.path.unlink()
    def apply(self,name,target,token,confirmed):
        if confirmed is not True:raise ValueError('Explicit confirmation required')
        self.guard();target=validate_state(target)
        with self.d.transaction():
            self.d.ensure_write_unlocked()
            old,ledger=self._read();self._preflight(old,target,ledger)
            if token!=digest(old,target,ledger['uncertain_slots']):raise IOError('Profile or keyboard changed; review again')
            if old==target:return False
            j=dict(schema=1,device=DEVICE,name=name,phase='apply',original=old,target=target,allowed=[old]);atomic(self.path,j)
            try:
                self._transition(j,old,target)
                if self._read()[0]!=target:raise IOError('Final profile verification failed')
                self.path.unlink();return True
            except Exception as e:
                try:self._recover(self._journal())
                except Exception as restore:raise IOError(f'Profile switch failed: {e}; recovery retained: {restore}') from e
                raise IOError(f'Profile switch failed; previous configuration restored and verified: {e}') from e
    def recover(self,confirmed):
        if confirmed is not True:raise ValueError('Explicit confirmation required')
        with self.d.transaction():self._recover(self._journal())
