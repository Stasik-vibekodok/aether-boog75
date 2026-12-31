"""BOOG75 vendor report diagnostics. No keyboard events or undocumented I/O.
ACK data[4:8] resembles a little-endian change counter; semantics unconfirmed.
"""
from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import time

WRITE_ACKS = (0x34, 0x60, 0x5a, 0x70, 0x18, 0x1c)

# A path embedded in an exception can contain spaces, quotes and more paths.
# Redact that entire string rather than guessing where the filename ends.
_LOCAL_PATH = re.compile(r'(?i)(?:[a-z]:[\\/]|\\\\|file:/|[\w.-]\\[^\s\\]|(?<![\w.])[\\/]\S)')
_IDENTITY = re.compile(r"""(?i)\b(?:user(?:[ ._-]?name)?|login|account|пользователь|логин)\b['"]?\s*[:=]""")
_PRIVATE = {'journal', 'path', 'usbtracepath', 'user', 'username', 'login', 'account', 'пользователь', 'логин'}


def _private_key(key):
    return isinstance(key, str) and (re.sub(r'[ ._-]', '', key.casefold()) in _PRIVATE
                                     or _LOCAL_PATH.search(key) or _IDENTITY.search(key))


def shareable(value):
    """Build a separate JSON tree. Never alter the live trace or recovery records."""
    if isinstance(value, dict):
        return {k: shareable(v) for k, v in value.items() if not _private_key(k)}
    if isinstance(value, (list, tuple)):
        return [shareable(v) for v in value]
    if isinstance(value, str) and _LOCAL_PATH.search(value):
        return '[local path removed]'
    if isinstance(value, str) and _IDENTITY.search(value):
        return '[identity removed]'
    return value


def normalize(raw):
    p = bytes(raw)
    return p[1:] if len(p) == 65 and p[0] == 0 else p


def ack_counter(raw, cmd):
    p = normalize(raw)
    if (len(p) != 64 or p[:4] != bytes([0, cmd, 0, 4])
            or sum(p) % 256 != 0x55 or any(p[8:-1])):
        raise IOError(f'Invalid 0x{cmd:02X} acknowledgement (header/status/length/checksum/padding): {p.hex(" ")}')
    return int.from_bytes(p[4:8], 'little')


def forward(old, new, limit=64):
    return 0 <= (new-old) % (1 << 32) <= limit


class UsbTrace:
    def __init__(self, limit=20000):
        self.frames = deque(maxlen=limit)
        self.seq = 0
        self.started = time.monotonic()
        self.proof = None
        self.managed_v30 = False
        self.proof_origin = None
        self.events = deque(maxlen=100)
        self.session = datetime.now(timezone.utc).isoformat()

    def record(self, direction, raw, **extra):
        p = normalize(raw)
        # Vendor commands only. Never record unknown reports or normal typing.
        # Of 0x36 only the own points: its other request carries the depth of all keys, and that is typing.
        if len(p) != 64 or p[0] != 0 or p[1] not in (2,0x18,0x19,0x1c,0x34,0x5a,0x5b,0x60,0x70,0x71) and not (p[1] == 0x36 and p[4:8] == b'APV1'):
            return
        if direction == 'TX' and p[1] == 0x60 and p[5] != 4:
            return
        self.seq += 1
        self.frames.append(dict(seq=self.seq, ms=round((time.monotonic()-self.started)*1000,1),
            direction=direction, reportId=0, hex=p.hex(' '), **extra))

    def counters(self, cmd, since, until=None):
        out=[]
        for f in self.frames:
            if f['seq']<=since or (until is not None and f['seq']>until) or f['direction']!='RX': continue
            p=bytes.fromhex(f['hex'])
            if p[1]!=cmd: continue
            try: out.append(ack_counter(p,cmd))
            except IOError: raise
        return out

    def check_advanced(self, raw, cmd):
        try: counter=ack_counter(raw,cmd)
        except IOError:
            self.proof=None
            raise
        # Byte 5 is not the status. The normal managed V30 path can
        # establish a fresh counter baseline after live preflight and consent.
        # The old paths keep the stricter check. After a jump of the counter the next managed write starts from a new baseline.
        p=normalize(raw)
        if self.proof is not None:
            if not forward(self.proof, counter):
                self.proof=None
                raise IOError('The counter in the answer of the keyboard jumped. The assignment is not switched on: recover the interrupted operation, then save again.')
            self.proof=counter
        elif self.managed_v30 and not any(p[6:8]):
            # First fresh, structurally valid ACK after a version-checked managed
            # operation. Hardware traces confirm 0x01/0x02 counter rollover.
            self.proof=counter
            self.proof_origin="V30 managed write"
        elif p[5]!=1 or any(p[6:8]):
            raise IOError(f'Unverified ACK data 0x{counter:08X}; header status 0x00. The assignment is not switched on: recover the interrupted operation, then save again.')
        return counter

    def event(self, name, error=None):
        self.events.append(dict(ms=round((time.monotonic()-self.started)*1000,1),operation=name,error=error))

    def export(self):
        return dict(schema=1,app='BOOG75 2.19.4',device='36B5:2F8F',session=self.session,
                    dropped=self.seq-len(self.frames),ack_counter_authorization=self.proof,
                    ack_origin=self.proof_origin if self.proof is not None else None,frames=list(self.frames),events=list(self.events),
                    slot_read_0x75={'enabled':False,'source_packets':slot_read_preview(),'note':'Source send disabled; offline only.'},
                    note='Vendor configuration traffic only. ACK payload semantics and slot contents remain unverified.')

    def save(self, folder, report=None):
        folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
        path=folder/'usb-v1171-last.json'
        fd,tmp=tempfile.mkstemp(prefix='usb-',suffix='.tmp',dir=folder)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(self.export() if report is None else report,f,indent=2);f.flush();os.fsync(f.fileno())
            os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        return str(path)


def slot_read_preview():
    """Exact disabled source construction, for offline study only. Never sent."""
    data=bytes(v for i in range(20) for v in (i,0,0))
    packets=[]
    for i in range(2):
        chunk=data[i*58:(i+1)*58]
        p=bytearray(64);p[:5]=bytes([0,0x75,0,len(chunk)+1,0x20+i]);p[5:5+len(chunk)]=chunk
        p[-1]=(0x55-sum(p[:-1]))&255
        packets.append(p.hex(' '))
    return packets
