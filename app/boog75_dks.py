"""Source-derived DKS V30. Hardware verification still required.
No undocumented read/erase or firmware update; clear unlinks slot zero.
"""
import json
import time
from boog75_codes import ADVANCED
from boog75_socd import SocdController, ELIGIBLE
from drivers.boog75 import PROTECTED_INDICES, validate_keymap

DEVICE='36B5:2F8F V30/V11/V18'
TARGETS=tuple(i for i in ELIGIBLE if i not in PROTECTED_INDICES)
OUTPUTS=tuple(sorted(ADVANCED))      # since 2.7.0 all that Remap offers, without the mouse
MASKS=((1,3,31,255),(8,24,248),(64,192),(512,))

def action_mask(spans):
    if not isinstance(spans,list) or len(spans)>4: raise ValueError('Invalid DKS action intervals')
    mask=0; last=-1
    for span in spans:
        if not isinstance(span,list) or len(span)!=2 or any(type(i) is not int for i in span): raise ValueError('Invalid DKS interval')
        a,b=span
        if not 0<=a<=b<=3 or a<=last: raise ValueError('Intervals must be ordered and non-overlapping')
        mask |= MASKS[a][b-a]; last=b
    return mask

def packet(shallow,deep,actions,extended=False):
    if type(shallow) is not int or type(deep) is not int or not 1<=shallow<deep<=36 or type(extended) is not bool or (deep!=36 and not extended):
        raise ValueError('Invalid DKS depths or extended mode not confirmed')
    if not isinstance(actions,list) or len(actions)!=4: raise ValueError('Four DKS action rows required')
    # This deliberately reproduces the stock V28/V29/V30 length byte 0x16,
    # even though the source fills offsets through body byte 27.
    p=bytearray(65); p[1:13]=bytes([0,0x60,0,0x16,0,4,0,3,shallow,deep,deep,shallow])
    used=set()
    for i,row in enumerate(actions):
        if not isinstance(row,dict) or set(row)!={'code','spans'}: raise ValueError('Invalid DKS action row')
        code=row['code']; mask=action_mask(row['spans'])
        if type(code) is not int or (code==0 and mask) or (code!=0 and (code not in OUTPUTS or not mask or code in used)):
            raise ValueError('Choose distinct supported output keys with at least one action')
        if code: used.add(code)
        p[13+i*4:17+i*4]=bytes([mask&255,mask>>8,code,0])
    if not used: raise ValueError('At least one DKS action is required')
    p[-1]=(0x55-sum(p[1:-1]))&255
    return bytes(p)

class DksController(SocdController):
    def __init__(self,driver,folder=None):
        super().__init__(driver,folder); self.path=self.folder/'dks-slot0-journal.json'

    def _load(self):
        if not self.path.exists(): return None
        r=json.loads(self.path.read_text(encoding='utf-8'))
        if type(r['schema']) is not int or r['schema']!=1 or r['device']!=DEVICE or r['state'] not in ('pending','acknowledged','clearing','cleared') or type(r['target']) is not int or r['target'] not in TARGETS:
            raise ValueError('Invalid DKS journal; no writes allowed')
        packet(r['shallow'],r['deep'],r['actions'],r['extended'])
        before=validate_keymap(bytes.fromhex(r['before']))
        if 0xda in before[::2] or before[2*r['target']:2*r['target']+2]!=bytes([ELIGIBLE[r['target']],0]): raise ValueError('Invalid DKS original map')
        if bytes.fromhex(r['after'])!=self._linked(before,r['target']): raise ValueError('Invalid DKS journal map')
        return r

    @staticmethod
    def _linked(raw,target):
        return raw[:2*target]+b'\xda\x00'+raw[2*target+2:]

    def status(self):
        r=self._load()
        return {k:v for k,v in r.items() if k not in ('before','after')} | {'journal':str(self.path)} if r else {'state':'unknown','journal':None}

    def _ack_dks(self,p):
        d=self.driver
        for _ in range(64):
            if not d._read_soft(65,20): break
        else: raise IOError('HID queue did not drain; DKS not sent')
        d._send(p)
        end=time.monotonic()+3
        while time.monotonic()<end:
            r=bytes(d._read_soft(65,200) or [])
            if len(r)==65 and r[0]==0:r=r[1:]
            if len(r)==64 and r[:2]==b'\x00\x60':
                d.usb_trace.check_advanced(r,0x60)
                return
        raise IOError('No recognized DKS acknowledgement; slot not linked. Use recovery.')

    def apply_dks(self,target,shallow,deep,actions,extended,confirmed):
        if confirmed is not True or type(target) is not int or target not in TARGETS: raise ValueError('Confirm empty stock bindings and choose a supported physical key')
        p=packet(shallow,deep,actions,extended)
        with self.driver.transaction():
            old=self._load()
            if old and old['state']!='cleared': raise IOError('Recover or remove the existing DKS first')
            if SocdController(self.driver,self.folder).status()['state'] not in ('unknown','cleared'): raise IOError('Remove the pair binding first')
            self.driver._check_remap_version()
            raw=self.driver._read_keymap_raw()
            if 0xda in raw[::2] or raw[2*target:2*target+2]!=bytes([ELIGIBLE[target],0]): raise IOError('External advanced binding or changed target; no write')
            changed=self._linked(raw,target)
            r=dict(schema=1,device=DEVICE,state='pending',target=target,shallow=shallow,deep=deep,actions=actions,extended=extended,before=raw.hex(),after=changed.hex())
            self._save(r)
            # Write slot before linking (stock also writes slot then map on confirm).
            self._ack_dks(p)
            if self.driver._read_keymap_raw()!=raw: raise IOError('Map changed externally; slot not linked')
            self.driver._write_keymap(changed)
            if self.driver._read_keymap_raw()!=changed: raise IOError('DKS map verification failed; recovery journal retained')
            r['state']='acknowledged';self._save(r)
            return self.status()

    def clear_dks(self,confirmed):
        if confirmed is not True: raise ValueError('Confirm restore of the original keymap')
        with self.driver.transaction():
            r=self._load()
            if not r or r['state']=='cleared': raise IOError('No DKS operation to recover')
            self.driver._check_remap_version()
            raw=self.driver._read_keymap_raw(); before=bytes.fromhex(r['before']); after=bytes.fromhex(r['after'])
            if raw not in (before,after): raise IOError('Map differs from both saved states; no write')
            r['state']='clearing';self._save(r)
            if raw!=before: self.driver._write_keymap(before)
            if self.driver._read_keymap_raw()!=before: raise IOError('Original map not verified; journal retained')
            r['state']='cleared';self._save(r)
            return self.status()


def independent_depth_packet(depths,actions):
    """Offline research only. Four distinct fields exist; firmware behavior unknown."""
    if not isinstance(depths,(list,tuple)) or len(depths)!=4 or any(type(d) is not int or not 1<=d<=36 for d in depths) or not (depths[0]<depths[1] and depths[3]<depths[2]):
        raise ValueError('Invalid independent DKS thresholds')
    p=bytearray(packet(depths[0],depths[1],actions,True));p[9:13]=bytes(depths);p[-1]=(0x55-sum(p[1:-1]))&255
    return bytes(p)
