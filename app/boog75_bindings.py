"""V30 managed bindings. No slot read/erase. Map/table readback is not slot readback.
Every write has a durable before/desired journal; recovery rolls back one operation.
"""
import copy
import json
import os
import tempfile
import uuid
from boog75_dks import DksController, DEVICE, TARGETS, independent_depth_packet
from boog75_extra import mt_packet, ExtraController
from boog75_socd import SocdController, ELIGIBLE, PLAIN_CODES, validate_pair, packet as pair_packet
from drivers.boog75 import can_remap, decode_table, edit_keys, edit_table, is_reset, validate, validate_keymap, NORMAL_MODES, validate_trigger_record

LIMIT = 20  # stock UI limit; hardware capacity above slots 0/1 is not verified
PAIR = ('socd', 'rs')
SLOT = ('dks', 'mt')
# V30 stores 320 bytes. A 22-byte transfer also touches the next 21-byte record.
# Keep LIMIT for journal decoding and for bindings that don't consume a slot.
SAVED_SLOTS = 320 // 21
PARKED = 40                              # assignments that are switched off, at most

def writable_slots(occupied):
    return [i for i in range(SAVED_SLOTS) if i not in occupied and i+1 not in occupied]



def slot_packet(r, table):
    slot = r['slot']
    if type(slot) is not int or not 0 <= slot < LIMIT:
        raise ValueError('Invalid slot')
    if r['kind'] == 'dks':
        p = bytearray(independent_depth_packet(r['depths'], r['actions']))
    elif r['kind'] == 'mt':
        make, release = table[4*r['target']+2:4*r['target']+4]
        # Reuse the reviewed encoder; only the slot address and checksum differ.
        p = bytearray(mt_packet(0, make, release, r['duration'], r['hold'], r['tap']))
    else:
        raise ValueError('Not a slot binding')
    p[7] = slot
    p[-1] = (0x55 - sum(p[1:-1])) & 255
    return bytes(p)


def indices(r):
    return validate_pair(r['pair']) if r['kind'] in PAIR else (r['target'],)


def materialize(base_map, base_table, records):
    """Validate the entire ownership model and derive exact expected readbacks."""
    m = bytearray(validate_keymap(base_map)); t = bytearray(validate(base_table))
    if 0xda in m[::2] or 0x98 in m[::2] or any(v not in NORMAL_MODES for v in t[1::4]):
        raise ValueError('Baseline contains unknown advanced references, macros or trigger modes')
    if not isinstance(records, list) or len(records) > LIMIT:
        raise ValueError('Invalid binding count')
    if 1 in t[1::4]:
        if records: raise ValueError('Return all fixed keys to RT On before adding Advanced Keys')
        for i in range(81):
            if t[4*i+1]==1: validate_trigger_record(*t[4*i+1:4*i+4])
    slots, keys, ids = set(), set(), set()
    pairs = 0
    for r in records:
        if not isinstance(r, dict) or type(r.get('id')) is not int or r['id'] < 0 or r['id'] in ids:
            raise ValueError('Invalid binding ID')
        ids.add(r['id']); kind = r['kind']
        fields = {'id','kind'} | ({'pair','priority','alternative'} if kind in PAIR else {'target'} | ({'slot','depths','actions'} if kind=='dks' else {'slot','hold','tap','duration'} if kind=='mt' else set()))
        if kind not in (*PAIR,*SLOT,'toggle') or set(r)!=fields:
            raise ValueError('Invalid binding fields')
        for i in indices(r):
            if type(i) is not int or i not in (ELIGIBLE if kind in PAIR else TARGETS) or i in keys or base_map[2*i:2*i+2] != bytes([ELIGIBLE[i],0]):
                raise ValueError('Physical key already assigned, protected or remapped')
            keys.add(i)
        if kind in PAIR:
            pairs += 1
            if pairs > 1: raise ValueError('Only one SOCD or Rappy Snappy pair is supported by stock protocol')
            pair_packet(r['priority'],r['alternative'],pair=r['pair'],mode=kind)
        elif kind in SLOT:
            slot_packet(r, base_table)
            slot = r['slot']
            if slot in slots: raise ValueError('Duplicate hardware slot')
            slots.add(slot); m[2*r['target']:2*r['target']+2] = bytes([0xda,slot])
        else:
            t[4*r['target']+1] = 4
    return bytes(m), bytes(t)


def atomic(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
            tmp=f.name;json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp and os.path.exists(tmp):os.unlink(tmp)


def portable(records):
    """Without what belongs to one keyboard and one list: the number and the slot."""
    return [{k:copy.deepcopy(v) for k,v in r.items() if k not in ('id','slot')} for r in records]


def check_parked(r):
    """An assignment that is switched off: checked as one that is on, on a keyboard with its usual keys. Returns a clean copy."""
    try:
        r=portable([r])[0]
        if r['kind']=='dks' and (len(r['depths'])!=4 or r['depths'][0]!=r['depths'][3] or r['depths'][1]!=r['depths'][2]): raise ValueError('Normal DKS requires linked depths 1/4 and 2/3')
        materialize(bytes(v for c in PLAIN_CODES for v in (c,0)),bytes(v for i in range(81) for v in (i,2,10,10)),[dict(r,id=0,**({'slot':0} if r['kind'] in SLOT else {}))])
        return r
    except (KeyError,TypeError,AttributeError): raise ValueError('Invalid Advanced Key') from None


class BindingsDiffer(IOError):
    """Refused before any write."""


class Bindings(DksController):
    def __init__(self,driver,folder=None,normal=False):
        super().__init__(driver,folder); self.normal=normal; self.path=self.folder/'advanced-v16-journal.json'
        self.forgotten=[]        # records of a keyboard that was reset, see _forget_gone
        self._mark=self.path.with_name('advanced-pair-unknown.json')     # beside the journal: 2.0.12 allows no new field in it
        self._off=self.path.with_name('advanced-off.json')               # the same: assignments that are switched off
        self._parking=False

    def _legacy(self):
        out = []
        for kind,c in [('pair',SocdController(self.driver,self.folder)),('dks',DksController(self.driver,self.folder)),('mt',ExtraController(self.driver,'mt',self.folder)),('toggle',ExtraController(self.driver,'toggle',self.folder))]:
            r=c._load()
            if r and r['state']!='cleared': out.append((kind,r))
        return out

    def _load(self):
        if not self.path.exists(): return None
        s=json.loads(self.path.read_text(encoding='utf-8'))
        fields={'schema','device','map','table','records','pending'}
        if set(s) not in (fields,fields|{'uncertain_slots'}) or type(s['schema']) is not int or s['schema']!=1 or s['device']!=DEVICE:
            raise ValueError('Invalid 1.6 journal')
        self._expected(s,s['records'])
        u=s.setdefault('uncertain_slots',[])
        if not isinstance(u,list) or any(type(i) is not int or not 0<=i<LIMIT for i in u) or len(set(u))!=len(u) or set(u)&{r['slot'] for r in s['records'] if r['kind'] in SLOT}:
            raise ValueError('Invalid uncertain slot ledger')
        if s['pending'] is not None:
            if set(s['pending']) not in ({'desired'},{'desired','slot_ack'}) or ('slot_ack' in s['pending'] and type(s['pending']['slot_ack']) is not bool): raise ValueError('Invalid pending operation')
            self._expected(s,s['pending']['desired'])
            _,y=self._diff(s['records'],s['pending']['desired'])
            if y and y['kind'] in SLOT and y['slot'] in u: raise ValueError('Pending references quarantined slot')
        return s

    @staticmethod
    def _expected(s,records):
        return materialize(bytes.fromhex(s['map']),bytes.fromhex(s['table']),records)

    @staticmethod
    def _diff(old,new):
        a={r['id']:r for r in old}; b={r['id']:r for r in new}
        changed=[i for i in a.keys()|b.keys() if a.get(i)!=b.get(i)]
        if len(changed)!=1: raise ValueError('Exactly one binding must change')
        i=changed[0]; x,y=a.get(i),b.get(i)
        if x and y:
            # Another physical key is fine: the map and the table are made anew from the records, and the keyboard holds one pair, a new one replaces it.
            if x['kind']!=y['kind']: raise ValueError('Edit must keep the mode')
            if x['kind'] in SLOT and (y['slot'] in {r['slot'] for r in old if r['kind'] in SLOT}):
                raise ValueError('Edit requires a spare unlinked slot')
        return x,y

    def status(self):
        s=self._load()
        legacy=[] if s else self._legacy()
        return {'records':copy.deepcopy(s['records']) if s else [],'pending':bool(s and s['pending']),
                'initialized':s is not None,'legacy':[{'kind':k,'state':r['state']} for k,r in legacy],
                'migration_allowed':bool(legacy) and all(r['state']=='acknowledged' for _,r in legacy),
                'limit':LIMIT,'journal':str(self.path),'uncertain_slots':s['uncertain_slots'] if s else [],
                'slot_usage':self._slot_usage(s), 'pending_detail':self._pending_detail(s),
                'pair_unknown':self.pair_unknown(s),'off':self.parked(s)}

    # ---- assignments that are switched off (owner, 26.12.2026). The keyboard does not have them, only this file does.
    # Their numbers are their own and have nothing to do with those of the journal.
    def _parked_file(self):
        try:
            d=json.loads(self._off.read_text(encoding='utf-8'))
            if d['schema']!=1 or d['device']!=DEVICE or len(d['records'])>PARKED or any(type(r['id']) is not int for r in d['records']) or len({r['id'] for r in d['records']})!=len(d['records']): raise ValueError('Invalid list')
            return [dict(id=r['id'],**check_parked(r)) for r in d['records']]
        except FileNotFoundError: return []
        except (ValueError,KeyError,TypeError):
            os.replace(self._off,self._off.with_suffix('.bad.json'))      # the next save would replace a damaged file for good
            return []

    def parked(self,s=None):
        """Those that are off. One that the journal has as well is on: the program was ended between the two files."""
        s=s or self._load(); on=portable(s['records']) if s else []
        return [r for r in self._parked_file() if portable([r])[0] not in on]

    def _park(self,records):
        if len(records)>PARKED: raise ValueError(f'No more than {PARKED} assignments can be switched off. Remove one first.')
        atomic(self._off,dict(schema=1,device=DEVICE,records=records))

    def _parked_one(self,number):
        off=self.parked(); r=next((r for r in off if r['id']==number and type(number) is int),None)
        if r is None: raise ValueError('Binding no longer exists')
        return off,r

    def park_all(self,records):
        """The whole list, from a profile."""
        self._park([dict(id=i,**check_parked(r)) for i,r in enumerate(records)])

    def park_edit(self,kind,options,number,confirmed):
        """Another content for one that is off. It stays off, the keyboard is not touched."""
        self._confirm(confirmed)
        off,old=self._parked_one(number)
        if not isinstance(options,dict) or {'id','kind','slot'}&set(options) or kind!=old['kind']: raise ValueError('Invalid binding request')
        new=dict(id=number,**check_parked(dict(kind=kind,**options)))
        self._park([new if r is old else r for r in off]); return self.status()

    def park_drop(self,number,confirmed):
        self._confirm(confirmed)
        off,old=self._parked_one(number)
        self._park([r for r in off if r is not old]); return self.status()

    def switch(self,number,on,confirmed):
        """Off: out of the keyboard, but not forgotten. On: into the keyboard again, as a new assignment."""
        self._confirm(confirmed)
        if type(on) is not bool: raise ValueError('Invalid switch')
        with self.driver.transaction():
            if on:
                off,r=self._parked_one(number); self._free_for(r)
                self.apply_binding(r['kind'],{k:v for k,v in r.items() if k not in ('id','kind')},None,True)
                self._park([x for x in off if x is not r]); return self.status()
            s=self._load(); r=next((x for x in (s or {}).get('records',()) if x['id']==number and type(number) is int),None)
            if r is None: raise ValueError('Binding no longer exists')
            off=self.parked(s); self._parking=True
            try:
                self._park([*off,dict(id=max((x['id'] for x in off),default=-1)+1,**check_parked(r))])
                self.remove_binding(number,True)
                return self.status()
            except BaseException:
                self._park(off)                 # it is on still, or will be after Recover
                raise
            finally: self._parking=False

    def _free_for(self,r):
        """Why an assignment cannot be switched on now, in words that say what to do."""
        s=self._load(); on=s['records'] if s else []; keys=set(indices(r))
        if any(keys&set(indices(x)) for x in on): raise ValueError('Another Advanced Key is on for this key. Switch that one off first.')
        if r['kind'] in PAIR and any(x['kind'] in PAIR for x in on): raise ValueError('Only one pair can be on. Switch the other pair off first.')
        m=self.driver._read_keymap_raw()
        if any(m[2*i:2*i+2]!=bytes([ELIGIBLE[i],0]) for i in keys): raise ValueError('This key is reassigned on the Remap screen. Give it its usual symbol first.')

    # A pair is not seen in the assignments or in the table, and the keyboard cannot be asked for it. After a reset it is
    # most likely gone, so its record says "unknown" until the keyboard has confirmed a new command for a pair.
    def pair_unknown(self,s=None):
        s=s or self._load()
        return bool(s) and any(r['kind'] in PAIR for r in s['records']) and self._mark.exists()

    def doubt_pair(self):
        """The keyboard was reset or updated. Local file only."""
        s=self._load()
        if s and any(r['kind'] in PAIR for r in s['records']) and not self._mark.exists():
            self._mark.write_text(json.dumps(dict(schema=1)),encoding='utf-8')

    def look(self,table):
        """A table that was read anyway. That of a reset keyboard makes the pair doubtful."""
        s=self._load()
        if s and not s['pending'] and s['records'] and is_reset(table) and self._expected(s,s['records'])[1]!=table: self.doubt_pair()

    @staticmethod
    def _slot_usage(s):
        used={r['slot'] for r in s['records'] if r['kind'] in SLOT} if s else set()
        blocked=set(s['uncertain_slots']) if s else set()
        reserved={r['slot'] for r in s['pending']['desired'] if r['kind'] in SLOT}-used if s and s['pending'] else set()
        return dict(linked=sorted(used),quarantined=sorted(blocked),reserved=sorted(reserved),
                    available=writable_slots(used|blocked|reserved),
                    protected=sorted({i-1 for i in used|blocked|reserved if 1<=i<=SAVED_SLOTS} - used - blocked - reserved),
                    outside=sorted(i for i in used if i>=SAVED_SLOTS))

    def _pending_detail(self,s):
        if not s or not s['pending']: return None
        x,y=self._diff(s['records'],s['pending']['desired'])
        return dict(previous=x,desired=y,slot_ack=s['pending'].get('slot_ack',False))

    def _live(self):
        self.driver._check_remap_version()
        return self.driver._read_keymap_raw(), self.driver._read_table()

    @property
    def _intent(self):
        return self.path.with_name('advanced-v16-table.json')

    def _settle(self,s,live):
        """The program stopped between a write of distances or assignments and the journal: take what is really in the keyboard."""
        if not s or not self._intent.exists(): return s
        try: d=json.loads(self._intent.read_text(encoding='utf-8')); field=d.get('field','table'); values=[d[k] for k in ('before','after')]
        except (ValueError,KeyError,TypeError,AttributeError): return s
        if field not in ('table','map') or s[field] not in values: return s
        for v in values:
            new={**s,field:v}
            if self._expected(new,new['records'])==live:
                if new!=s: self._save(new)
                self._intent.unlink()
                return new
        return s

    def _forget_gone(self,s,live):
        """A reset of the keyboard leaves records of bindings that are not in it any more, and they blocked every change.
        DKS, Mod Tap and Toggle Key are seen in the assignments and modes, so a table without any of them proves that
        they are gone. A pair is not seen there: its record stays, and is marked as unknown. Alone it needs a table of
        the maker as proof of a reset, any other difference is for the person to decide (resync_after_firmware)."""
        if not s or not s['records'] or s['pending']: return s
        if self._expected(s,s['records'])==live or {0xda,0x98}&set(live[0][::2]) or any(m not in NORMAL_MODES for m in live[1][1::4]): return s
        pair=[r for r in s['records'] if r['kind'] in PAIR]; seen=[r for r in s['records'] if r['kind'] not in PAIR]
        if not seen and not is_reset(live[1]): return s
        blocked=set(s['uncertain_slots'])|{r['slot'] for r in s['records'] if r['kind'] in SLOT}
        new=dict(schema=1,device=DEVICE,map=live[0].hex(),table=live[1].hex(),records=copy.deepcopy(pair),pending=None,uncertain_slots=sorted(blocked))
        self._expected(new,pair)
        if self._live()!=live: raise IOError('Hardware map or trigger table changed while reading; no write')
        self.doubt_pair()
        self._archive(self.path.read_bytes()); self._save(new)
        if self._intent.exists(): self._intent.unlink()
        self.forgotten=copy.deepcopy(seen)
        return new

    def _archive(self,content):
        archive=self.folder/('advanced-v16-pre-resync-'+uuid.uuid4().hex+'.json')
        with archive.open('xb') as f:
            f.write(content); f.flush(); os.fsync(f.fileno())
        return archive

    def forget_gone(self):
        """Before an operation that needs no bindings. Reads only, unless the journal has records."""
        with self.driver.transaction():
            s=self._load()
            if s and s['records'] and not s['pending']:
                live=self._live(); self._forget_gone(self._settle(s,live),live)

    def set_distances(self,keys,make,release):
        """Press and Release of ordinary keys while Advanced Keys are on. The stock command writes only the table
        of distances: slots, pair and assignments stay (firmware/R104/table131.py). Keys with their own
        distances (DKS, Mod Tap) and Toggle Key are left alone and reported."""
        def change(base,own):
            edit_table(base,keys,make,release)     # checks the request itself
            plain=[i for i in keys if i not in own]
            if not plain: raise BindingsDiffer('The selected keys have Mod Tap, DKS or Toggle Key. Change them on the Advanced Keys screen.')
            return edit_table(base,plain,make,release),[dict(index=i,kind=own[i]) for i in keys if i in own]
        return self._change_table(change)

    def table_back(self,wish):
        """The same for a whole table: `wish(table)` as it should be. Keys with RT Off must wait until there are no Advanced Keys."""
        # A write of distances that broke off leaves ordinary keys that the journal does not know. The person wants them written now anyway.
        def change(base,own):
            want,new=wish(base),bytearray(base)
            for i in range(81):
                if i not in own and want[4*i+1]==2: new[4*i:4*i+4]=want[4*i:4*i+4]
            return bytes(new),[dict(index=i,kind=own.get(i,'fixed')) for i in range(81) if want[4*i:4*i+4]!=bytes(new[4*i:4*i+4])]
        return self._change_table(change,adopt=True)

    def _adopt(self,s,live):
        """The journal with the distances of ordinary keys as they are in the keyboard, if nothing else is different."""
        records=s['records']; own={i for r in records if r['kind'] not in PAIR for i in indices(r)}
        expected,table=self._expected(s,records),bytearray(bytes.fromhex(s['table']))
        if expected[0]!=live[0]: return s
        for i in range(81):
            a,b=expected[1][4*i:4*i+4],live[1][4*i:4*i+4]
            if a==b: continue
            if i in own or a[1]!=2 or b[1]!=2: return s
            table[4*i:4*i+4]=b
        return {**s,'table':bytes(table).hex()}

    def map_back(self,saved):
        """Ordinary assignments as in `saved` while Advanced Keys are on. Their own keys stay as they are."""
        def change(base,own):
            new=bytearray(base)
            for i in range(81):
                a,b=base[2*i:2*i+2],saved[2*i:2*i+2]
                if a!=b and i not in own and can_remap(i,a,b): new[2*i:2*i+2]=b
            return bytes(new)
        return self._change_map(change,2)

    def remap(self,changes):
        """The same for keys that the person changes. A key of a pair or with an Advanced Key must keep its symbol."""
        def change(base,own):
            if any(c[0] in own for c in changes): raise BindingsDiffer('This key has an Advanced Key. Remove it on the Advanced Keys screen first.')
            return edit_keys(base,changes)
        return self._change_map(change,3)

    def undo_remap(self):
        def change(base,own):
            found=self.driver.last_remap(self.driver._read_keymap_raw())
            if found is None: raise BindingsDiffer('No matching remap backup. Nothing written.')
            new=bytearray(found[0])
            # What the keyboard had before, without the references of Advanced Keys: those are in the journal.
            for i in own: new[2*i:2*i+2]=base[2*i:2*i+2]
            return bytes(new)
        return self._change_map(change,2)

    def _change_map(self,change,schema):
        with self.driver.transaction():
            s,live=self._known(); records=s['records']
            new={**s,'map':change(bytes.fromhex(s['map']),{i for r in records for i in indices(r)}).hex()}; after=self._expected(new,records); backup=None
            if after!=live:
                backup=self.driver._map_backup(live[0],after[0],schema)
                self._intent.write_text(json.dumps(dict(field='map',before=s['map'],after=new['map'])),encoding='utf-8')
                self.driver._verified_keymap(live[0],after[0],backup)
                if self.driver._read_table()!=after[1]: raise IOError('Press and Release changed during the write; read the keyboard again')
                self._save(new); self._intent.unlink()
            return dict(backup=backup)

    def _known(self,adopt=False):
        """The journal and the keyboard, only if they agree."""
        s=self._load()
        if not s or not s['records'] or s['pending']: raise BindingsDiffer('Recover interrupted operation first')
        live=self._live(); s=self._settle(s,live)
        if adopt: s=self._adopt(s,live)
        if self._expected(s,s['records'])!=live:
            raise BindingsDiffer('Advanced Keys in the keyboard differ from the local journal. After a firmware reset, use Resync after firmware in Advanced Keys.')
        return s,live

    def _change_table(self,change,adopt=False):
        with self.driver.transaction():
            s,live=self._known(adopt); records=s['records']
            table,kept=change(bytes.fromhex(s['table']),{i:r['kind'] for r in records if r['kind'] not in PAIR for i in indices(r)}); table=table.hex()
            new={**s,'table':table}; after=self._expected(new,records); backup=None
            if after!=live:
                self._intent.write_text(json.dumps(dict(before=s['table'],after=table)),encoding='utf-8')
                backup=self.driver._write_verified(live[1],after[1])
                if self.driver._read_keymap_raw()!=after[0]: raise IOError('Key assignments changed during the write; read the keyboard again')
                self._save(new); self._intent.unlink()
            return dict(keys=decode_table(after[1]),backup=backup,kept=kept)

    def _start(self,live):
        s=self._forget_gone(self._settle(self._load(),live),live)
        if s and s['pending']: raise IOError('Recover interrupted operation first')
        if not s and self._legacy(): raise IOError('Migrate or remove older local bindings first')
        if not s or not s['records']:
            s=dict(schema=1,device=DEVICE,map=live[0].hex(),table=live[1].hex(),records=[],pending=None,uncertain_slots=s['uncertain_slots'] if s else [])
        if self._expected(s,s['records'])!=live: raise IOError('Hardware map or trigger table differs from journal; no write')
        if not self._parking and len(self._parked_file())!=len(self.parked(s)): self._park(self.parked(s))
        return s

    @staticmethod
    def _confirm(confirmed):
        if confirmed is not True: raise ValueError('Explicit confirmation required')

    def resync_after_firmware(self,confirmed):
        """Adopt a verified ordinary map/table; archive stale ownership locally only.

        Pair state and unlinked slot contents cannot be read; the operator must
        independently confirm no pair modes or macros are active. Never erase slots.
        """
        self._confirm(confirmed)
        with self.driver.transaction():
            old=self._load()
            if not old or not old['records'] or old['pending']:
                raise IOError('Requires existing bindings and no interrupted operation')
            live=self._live(); old=self._settle(old,live)
            if self._expected(old,old['records'])==live:
                raise IOError('Journal already matches live map/table; use normal removal')
            blocked=set(old['uncertain_slots']) | {r['slot'] for r in old['records'] if r['kind'] in SLOT}
            new=dict(schema=1,device=DEVICE,map=live[0].hex(),table=live[1].hex(),records=[],pending=None,uncertain_slots=sorted(blocked))
            # Reject any advanced references, macro references or non-normal trigger modes.
            self._expected(new,[])
            if self._live()!=live:
                raise IOError('Live state changed during resync; nothing archived or changed')
            original=self.path.read_bytes()
            if self._load()!=old:
                raise IOError('Local journal changed during resync')
            archive=self._archive(original)
            self._save(new)
            return self.status() | {'resync_archive':str(archive)}

    def migrate(self,confirmed):
        """No writes to hardware. Preserve old journals; do not run older versions afterwards."""
        self._confirm(confirmed)
        with self.driver.transaction():
            if self._load(): raise IOError('Already initialized')
            legacy=dict(self._legacy())
            if not legacy or any(r['state']!='acknowledged' for r in legacy.values()): raise IOError('Recover legacy operation first')
            raw,table=self._live(); base=raw; base_t=table; records=[]
            if 'pair' in legacy:
                r=legacy['pair']; base=bytes.fromhex(r['keymap']); records.append(dict(id=0,kind=r['mode'],pair=r['pair'],priority=r['priority'],alternative=r['alternative']))
            if 'dks' in legacy:
                r=legacy['dks']; base=bytes.fromhex(r['before']); records.append(dict(id=0,kind='dks',target=r['target'],slot=0,depths=[r['shallow'],r['deep'],r['deep'],r['shallow']],actions=r['actions']))
                if 'mt' in legacy and (legacy['mt']['slot']!=1 or legacy['mt']['map']!=r['after']): raise IOError('Legacy parent mismatch')
            if 'mt' in legacy:
                r=legacy['mt']
                if 'dks' not in legacy:
                    if r['slot']!=0: raise IOError('Legacy parent missing')
                    base=bytes.fromhex(r['map'])
                if tuple(table[4*r['target']+2:4*r['target']+4])!=(r['make'],r['release']): raise IOError('Legacy MT thresholds changed')
                records.append(dict(id=len(records),kind='mt',target=r['target'],slot=r['slot'],hold=r['hold'],tap=r['tap'],duration=r['duration']))
            if 'toggle' in legacy:
                r=legacy['toggle'];base=bytes.fromhex(r['map']);base_t=bytes.fromhex(r['before']);records.append(dict(id=len(records),kind='toggle',target=r['target']))
            s=dict(schema=1,device=DEVICE,map=base.hex(),table=base_t.hex(),records=records,pending=None,uncertain_slots=[])
            if self._expected(s,records)!=(raw,table): raise IOError('Legacy journal does not match live map/table')
            self._save(s);return self.status()

    def apply_binding(self,kind,options,edit_id,confirmed):
        self._confirm(confirmed)
        if kind not in (*PAIR,*SLOT,'toggle') or not isinstance(options,dict) or (edit_id is not None and type(edit_id) is not int): raise ValueError('Invalid binding request')
        allowed={'dks':{'target','depths','actions'},'mt':{'target','hold','tap','duration'},'toggle':{'target'},'socd':{'pair','priority','alternative'},'rs':{'pair','priority','alternative'}}[kind]
        if set(options)!=allowed: raise ValueError('Invalid binding options')
        if self.normal and kind=='dks':
            depths=options['depths']
            if not isinstance(depths,list) or len(depths)!=4 or depths[0]!=depths[3] or depths[1]!=depths[2]:
                raise ValueError('DKS needs equal depths 1/4 and 2/3')
        with self.driver.transaction():
            s=self._start(self._live()); old=s['records']; new=copy.deepcopy(old)
            existing=next((r for r in old if r['id']==edit_id),None)
            if edit_id is not None and not existing: raise ValueError('Binding no longer exists')
            r=dict(id=edit_id if existing else max([x['id'] for x in old],default=-1)+1,kind=kind,**copy.deepcopy(options))
            if existing and kind in PAIR and existing==r and self.pair_unknown(s):
                # The same pair again after a reset: nothing changes in the journal, but the keyboard needs the command.
                before=self._expected(s,old); self._again(r)
                if (self.driver._read_keymap_raw(),self.driver._read_table())!=before: raise IOError('Map/table changed during command; read the keyboard again')
                return self.status()
            if existing and self.normal and all(existing.get(k)==v for k,v in r.items()):
                self._expected(s,[({**r,'slot':existing['slot']} if kind in SLOT else r) if x['id']==edit_id else x for x in old])
                return self.status()  # identical edit: no slot allocation or writes
            if kind in SLOT:
                free=next(iter(self._slot_usage(s)["available"]),None)
                if free is None: raise IOError('No spare non-quarantined hardware slot for safe write; no erase command verified')
                r['slot']=free
            if existing: new=[r if x['id']==edit_id else x for x in new]
            else: new.append(r)
            self._expected(s,new); self._diff(old,new)
            return self._commit_managed(s,new)

    def remove_binding(self,binding_id,confirmed):
        self._confirm(confirmed)
        if type(binding_id) is not int: raise ValueError('Invalid binding ID')
        with self.driver.transaction():
            s=self._start(self._live())
            if any(r['id']==binding_id for r in self.forgotten): return self.status()      # the keyboard had lost it already
            new=[r for r in s['records'] if r['id']!=binding_id]
            self._diff(s['records'],new)
            return self._commit_managed(s,new)

    def _pair_command(self,r,clear=False):
        self._ack(pair_packet(0 if clear else r['priority'],False if clear else r['alternative'],clear=clear,pair=r['pair'],mode=r['kind']))
        if self._mark.exists(): self._mark.unlink()             # confirmed: its state is known again

    def _again(self,r):
        trace=self.driver.usb_trace; trace.managed_v30=self.normal
        try: self._pair_command(r)
        except BaseException:
            trace.proof=None
            raise
        finally: trace.managed_v30=False

    def _write_expected(self,current,desired,force_map=False):
        d=self.driver
        if current[0]!=desired[0] or force_map:
            d._verified_keymap(current[0],desired[0],str(self.path))
        if current[1]!=desired[1]: d._write_verified(current[1],desired[1])
        if (d._read_keymap_raw(),d._read_table())!=desired: raise IOError('Map/table verification failed; recovery retained')

    def _commit_managed(self,s,new):
        trace=self.driver.usb_trace
        trace.managed_v30=self.normal
        try: return self._commit(s,new)
        except BaseException:
            trace.proof=None
            raise
        finally: trace.managed_v30=False

    def _commit(self,s,new):
        old=s['records']; x,y=self._diff(old,new); before=self._expected(s,old); after=self._expected(s,new)
        if y and y['kind'] in SLOT and y['slot'] not in self._slot_usage(s)['available']:
            raise IOError('Slot overlaps protected data or exceeds saved range')
        s['pending']={'desired':new,'slot_ack':False};self._save(s)
        pair=bool((x and x['kind'] in PAIR) or (y and y['kind'] in PAIR))
        if y and y['kind'] in SLOT:
            self._ack_dks(slot_packet(y,before[1]))
            s['pending']['slot_ack']=True;self._save(s)
        if pair: self._pair_command(y or x,clear=y is None)
        if (self.driver._read_keymap_raw(),self.driver._read_table())!=before: raise IOError('Map/table changed during command; recovery retained')
        self._write_expected(before,after,force_map=pair and y is None)
        s['records']=new;s['pending']=None;self._save(s);return self.status()

    def recover(self,confirmed):
        self._confirm(confirmed)
        with self.driver.transaction():
            s=self._load()
            if not s or not s['pending']: raise IOError('No interrupted operation')
            old=s['records']; new=s['pending']['desired'];x,y=self._diff(old,new)
            before=self._expected(s,old);after=self._expected(s,new);live=self._live()
            # Only exact known map/table combinations. Partial writes need manual diagnosis.
            if any(live[i] not in (before[i],after[i]) for i in (0,1)): raise IOError('Unknown partial or external change; no recovery write')
            pair=bool((x and x['kind'] in PAIR) or (y and y['kind'] in PAIR))
            if pair:
                trace=self.driver.usb_trace;trace.managed_v30=self.normal
                try: self._pair_command(x or y,clear=x is None)
                except BaseException:
                    trace.proof=None
                    raise
                finally: trace.managed_v30=False
            if (self.driver._read_keymap_raw(),self.driver._read_table())!=live: raise IOError('Map/table changed during recovery')
            self._write_expected(live,before,force_map=pair)
            if y and y['kind'] in SLOT and not s['pending'].get('slot_ack',False):
                s['uncertain_slots']=sorted(set(s['uncertain_slots'])|{y['slot']})
            s['pending']=None;self._save(s);return self.status()
