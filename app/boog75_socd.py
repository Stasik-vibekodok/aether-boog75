"""Experimental hardware SOCD / Rappy Snappy on V30.
No advanced-slot read exists; acknowledgements are not state readback.
"""
import json
import os
import tempfile
import time
from pathlib import Path
from boog75_codes import FN
from drivers.boog75 import validate_keymap

PAIR=(46,48)
# Physical-index assignments from the user's ordinary-map capture (not a reset image).
BASE_CODES=bytes.fromhex('1b707172737475767778797a7b2a24c031323334353637383930bdbb082e0951574552545955494f50dbdd0d21144153444647484a4b4cba de0d22a05a584356424e4dbc bebfa126a25ba420a5f5252827')
# Nothing reassigned: the capture had F13 set to Print and backslash set to Enter. The same as the table inside firmware V30
# and as the owner's keyboard answered on 23.12.2026.
PLAIN_CODES=BASE_CODES[:13]+b'\x7c'+BASE_CODES[14:43]+b'\xdc'+BASE_CODES[44:]
# Check every physical target against the factory map, including F13 and backslash.
ELIGIBLE={i:c for i,c in enumerate(PLAIN_CODES) if i != FN}

def validate_pair(pair):
    if not isinstance(pair,(list,tuple)) or len(pair)!=2 or any(type(i) is not int or i not in ELIGIBLE for i in pair) or pair[0]==pair[1]:
        raise ValueError('Choose two distinct supported physical keys')
    return tuple(pair)


def packet(priority=0, alternative=True, *, clear=False, pair=PAIR, mode="socd"):
    if type(priority) is not int or not 0<=priority<=3 or type(alternative) is not bool or type(clear) is not bool:
        raise ValueError('Invalid SOCD options')
    pair=validate_pair(pair)
    if mode not in ('socd','rs') or (mode=='rs' and (priority!=0 or alternative)):
        raise ValueError('Invalid binding mode/options')
    p=bytearray(65)
    p[2]=0x34; p[4]=0x0a
    p[8]=(2 if clear else 1) if mode=="socd" else (1 if clear else 2)
    p[10]=0 if clear else priority | (0x80 if alternative else 0)
    p[11:13]=b'\xff\xff' if clear else bytes(pair)
    p[-1]=(0x55-sum(p[1:-1]))&255
    return bytes(p)


def _check_map(raw,pair=PAIR):
    raw=validate_keymap(raw)
    if 0xda in raw[::2]: raise IOError('Advanced slot references present; SOCD writes blocked.')
    if any(raw[2*i:2*i+2]!=bytes([ELIGIBLE[i],0]) for i in validate_pair(pair)): raise IOError('Selected keys must have original assignments.')
    return raw


class SocdController:
    def __init__(self, driver, folder=None):
        self.driver=driver
        self.folder=Path(folder) if folder is not None else Path.home()/'BOOG75-backups'
        self.path=self.folder/'socd-ad-journal.json'

    def _load(self):
        if not self.path.exists(): return None
        r=json.loads(self.path.read_text(encoding='utf-8'))
        if type(r['schema']) is not int or r['schema'] not in (1,2) or r['state'] not in ('pending','acknowledged','clearing','cleared') or r['device']!='36B5:2F8F V30/V11/V18':
            raise ValueError('Invalid SOCD journal; no writes allowed')
        if r['schema']==1: r.update(pair=list(PAIR),mode='socd')
        packet(r['priority'],r['alternative'],pair=r['pair'],mode=r['mode'])
        _check_map(bytes.fromhex(r['keymap']),r['pair'])
        return r

    def status(self):
        r=self._load()
        return dict(state=r['state'] if r else 'unknown',priority=r['priority'] if r else None,
                    alternative=r['alternative'] if r else None, pair=r['pair'] if r else None,
                    mode=r['mode'] if r else None, journal=str(self.path) if r else None)

    def _save(self,r):
        self.folder.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.folder,prefix='socd-',suffix='.tmp',delete=False,mode='w',encoding='utf-8') as f:
            name=f.name
            try:
                json.dump(r,f,indent=2); f.flush(); os.fsync(f.fileno())
            except BaseException:
                f.close(); os.unlink(name); raise
        try: os.replace(name,self.path)
        finally:
            if os.path.exists(name): os.unlink(name)

    def _ack(self,p):
        d=self.driver
        # Drain prior replies before the command. ACK has no request sequence
        # echoed in the trace, so this reduces but cannot prove correlation.
        for _ in range(64):
            if not d._read_soft(65,20): break
        else: raise IOError('HID input queue did not become idle; no SOCD command sent')
        d._send(p)
        end=time.monotonic()+3
        while time.monotonic()<end:
            r=bytes(d._read_soft(65,200) or [])
            if len(r)==65 and r[0]==0:r=r[1:]
            if len(r)==64 and r[:2]==b'\x00\x34':
                d.usb_trace.check_advanced(r,0x34)
                return
        raise IOError('SOCD acknowledgement timeout; hardware state unknown')

    def apply(self, priority, alternative, confirmed, pair=PAIR, mode="socd"):
        pair=validate_pair(pair)
        p=packet(priority,alternative,pair=pair,mode=mode)
        if confirmed is not True: raise ValueError('Confirm stock bindings are empty and other configurators closed')
        with self.driver.transaction():
            r=self._load()
            if r and r['state']!='cleared': raise IOError('Existing local SOCD operation; clear it first')
            self.driver._check_remap_version()
            raw=_check_map(self.driver._read_keymap_raw(),pair)
            r=dict(schema=2,pair=list(pair),mode=mode,device='36B5:2F8F V30/V11/V18',state='pending',priority=priority,alternative=alternative,keymap=raw.hex())
            self._save(r)
            self._ack(p)
            if self.driver._read_keymap_raw()!=raw: raise IOError('Keymap changed unexpectedly; journal retained')
            r['state']='acknowledged'; self._save(r)
            return self.status()

    def clear(self, confirmed):
        if confirmed is not True: raise ValueError('Confirm no external binding changes and acknowledge clear scope is unknown')
        with self.driver.transaction():
            r=self._load()
            if not r or r['state']=='cleared': raise IOError('No local SOCD operation to clear')
            self.driver._check_remap_version()
            raw=_check_map(self.driver._read_keymap_raw(),r['pair'])
            if raw!=bytes.fromhex(r['keymap']): raise IOError('Keymap differs from journal; nothing written')
            r['state']='clearing'; self._save(r)
            self._ack(packet(0,False,clear=True,pair=r['pair'],mode=r['mode']))
            # Stock deletion follows 0x34 with an unchanged 81-key map.
            self.driver._write_keymap(raw)
            if self.driver._read_keymap_raw()!=raw: raise IOError('Keymap verification failed; journal retained')
            r['state']='cleared'; self._save(r)
            return self.status()
