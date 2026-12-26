"""V30 source-derived Mod Tap and Toggle Key; conservative journaled writes.
DKS + MT is experimental, strictly LIFO. No unknown slot reads/erase.
"""
from boog75_dks import DksController, DEVICE, TARGETS, OUTPUTS
from boog75_socd import SocdController, ELIGIBLE
from drivers.boog75 import validate, validate_keymap, decode_table

IDLE=('unknown','cleared')

def mt_packet(slot, make, release, duration, hold, tap):
    if any(type(x) is not int for x in (slot,make,release,duration,hold,tap)) or slot not in (0,1) or not (1<=make<=40 and 1<=release<=40 and 10<=duration<=1000) or hold not in OUTPUTS or tap not in OUTPUTS or hold==tap:
        raise ValueError('Invalid Mod Tap options')
    p=bytearray(65)
    p[1:17]=bytes([0,0x60,0,0x16,0x10,4,slot,0,make,release,duration&255,duration>>8,hold,0,tap,0])
    p[-1]=(0x55-sum(p[1:-1]))&255
    return bytes(p)

def linked(raw,target,slot):
    return raw[:2*target]+bytes([0xda,slot])+raw[2*target+2:]

def ordinary(raw,target):
    if type(target) is not int or target not in TARGETS or raw[2*target:2*target+2]!=bytes([ELIGIBLE[target],0]):
        raise ValueError('Choose an ordinary, unmodified physical key')
    if 0x98 in raw[::2]: raise IOError('Macro references present; no experimental writes')

def idle(controller): return controller.status()['state'] in IDLE

class ExtraController(DksController):
    def __init__(self,driver,kind,folder=None):
        super().__init__(driver,folder)
        if kind not in ('mt','toggle'): raise ValueError('Unknown advanced mode')
        self.kind=kind; self.path=self.folder/(kind+'-v15-journal.json')

    def _load(self):
        import json
        if not self.path.exists(): return None
        r=json.loads(self.path.read_text(encoding='utf-8'))
        if type(r['schema']) is not int or r['schema']!=1 or r['device']!=DEVICE or r['kind']!=self.kind or r['state'] not in ('pending','acknowledged','clearing','cleared'):
            raise ValueError('Invalid advanced journal')
        target=r['target']; raw=validate_keymap(bytes.fromhex(r['map'])); ordinary(raw,target)
        if self.kind=='mt':
            mt_packet(r['slot'],r['make'],r['release'],r['duration'],r['hold'],r['tap'])
            refs=[raw[i+1] for i in range(0,len(raw),2) if raw[i]==0xda]
            if refs!=([0] if r['slot']==1 else []): raise ValueError('Invalid saved slot references')
            if bytes.fromhex(r['after'])!=linked(raw,target,r['slot']): raise ValueError('Invalid Mod Tap map')
        else:
            before=validate(bytes.fromhex(r['before'])); after=validate(bytes.fromhex(r['after']))
            if 0xda in raw[::2] or before[4*target+1]!=2 or after!=before[:4*target+1]+b'\x04'+before[4*target+2:]: raise ValueError('Invalid Toggle Key backup')
        return r

    def status(self):
        r=self._load()
        return {k:v for k,v in r.items() if k not in ('before','after','map')} | {'journal':str(self.path)} if r else {'state':'unknown','journal':None}

    def _preflight(self,target,confirmed):
        if confirmed is not True or type(target) is not int or target not in TARGETS: raise ValueError('Confirm and choose an ordinary physical key')
        if not idle(self): raise IOError('Remove or recover existing operation first')
        if not idle(SocdController(self.driver,self.folder)): raise IOError('Remove pair binding first')
        other='toggle' if self.kind=='mt' else 'mt'
        if not idle(ExtraController(self.driver,other,self.folder)): raise IOError('Remove other advanced operation first')
        self.driver._check_remap_version()
        raw=self.driver._read_keymap_raw(); ordinary(raw,target)
        dks=DksController(self.driver,self.folder)._load()
        if dks and dks['state']!='cleared':
            if self.kind!='mt' or dks['state']!='acknowledged' or raw!=bytes.fromhex(dks['after']) or target==dks['target']:
                raise IOError('Existing DKS is not compatible with this operation')
            slot=1
        else:
            if 0xda in raw[::2]: raise IOError('Unknown advanced slot reference; no write')
            slot=0
        table=self.driver._read_table()
        if any(m!=2 for m in table[1::4]): raise IOError('Unknown or non-normal trigger mode; no write')
        return raw,table,slot

    def apply_mt(self,target,hold,tap,duration,confirmed):
        if self.kind!='mt': raise ValueError('Wrong controller')
        mt_packet(0,10,3,duration,hold,tap) # validate before any HID access
        d=self.driver
        with d.transaction():
            raw,table,slot=self._preflight(target,confirmed)
            make,release=table[4*target+2:4*target+4]
            p=mt_packet(slot,make,release,duration,hold,tap)
            after=linked(raw,target,slot)
            r=dict(schema=1,device=DEVICE,kind='mt',state='pending',target=target,slot=slot,make=make,release=release,hold=hold,tap=tap,duration=duration,map=raw.hex(),after=after.hex())
            self._save(r)
            self._ack_dks(p)
            if d._read_keymap_raw()!=raw or d._read_table()!=table: raise IOError('External settings changed; slot not linked')
            d._write_keymap(after)
            if d._read_keymap_raw()!=after: raise IOError('Mod Tap map verification failed; recovery journal retained')
            r['state']='acknowledged'; self._save(r); return self.status()

    def apply_toggle(self,target,confirmed):
        if self.kind!='toggle': raise ValueError('Wrong controller')
        d=self.driver
        with d.transaction():
            raw,table,_=self._preflight(target,confirmed)
            after=table[:4*target+1]+b'\x04'+table[4*target+2:]
            r=dict(schema=1,device=DEVICE,kind='toggle',state='pending',target=target,map=raw.hex(),before=table.hex(),after=after.hex())
            self._save(r)
            d._write_verified(table,after)
            if d._read_table()!=after: raise IOError('Toggle table verification failed')
            r['state']='acknowledged';self._save(r);return self.status()

    def clear_extra(self,confirmed):
        if confirmed is not True: raise ValueError('Confirm restore; release the physical key first')
        d=self.driver
        with d.transaction():
            r=self._load()
            if not r or r['state']=='cleared': raise IOError('No operation to recover')
            d._check_remap_version()
            raw=d._read_keymap_raw(); saved=bytes.fromhex(r['map']); after=bytes.fromhex(r['after'])
            if self.kind=='mt':
                if raw not in (saved,after): raise IOError('Map changed outside journal; no write')
                if r['slot']==1:
                    parent=DksController(d,self.folder)._load()
                    if not parent or parent['state']!='acknowledged' or bytes.fromhex(parent['after'])!=saved: raise IOError('Parent DKS journal mismatch; no write')
                r['state']='clearing';self._save(r)
                if raw!=saved: d._write_keymap(saved)
                if d._read_keymap_raw()!=saved: raise IOError('Map restoration not verified')
            else:
                before=bytes.fromhex(r['before']); current=d._read_table()
                if raw!=saved or current not in (before,after): raise IOError('Map or trigger table changed outside journal; no write')
                r['state']='clearing';self._save(r)
                d._write_verified(current,before)
                if d._read_table()!=before: raise IOError('Trigger restoration not verified')
            r['state']='cleared';self._save(r);return self.status()
