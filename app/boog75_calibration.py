"""R139 CAL1. Only the final per-position spans leave memory, never a trace."""
import json
import os
import secrets
import tempfile
import time
from statistics import median

from apv1_codec import checksum

SKIP = {11, 13, 73, 74, 76, 77}
BASE = tuple(2*x-325 for x in (
    240,232,225,228,222,205,217,216,228,227,210,208,220,228,216,201,240,250,236,227,
    224,211,224,213,222,221,230,209,199,226,239,208,227,249,242,213,243,209,240,211,
    233,217,221,206,228,217,240,244,220,220,226,244,206,212,233,223,228,198,215,201,
    210,233,200,230,241,215,213,234,223,213,228,204,219,208,208,226,208,208,196,206,217))


def allowed(k, v):
    return (type(k) is int and 0 <= k < 81 and k not in SKIP and
            type(v) is int and 50 <= v <= 200 and abs(v - BASE[k]) <= 50)


class Measurement:
    def __init__(self, key):
        self.key = key
        self.stage = 'rest'
        self.window = []
        self.holds = []
        self.started = time.monotonic()

    def feed(self, sample):
        if sample < 81 or sample == 255:
            raise IOError('no fresh frame')
        if self.stage == 'hold':
            if sample == 82:
                self.window.clear()
                return
            if sample == 81:
                self.window.clear()
                return
            if sample == 254:
                self.stage = 'retry'
                return
            self.window = (self.window + [sample-43])[-4:]
            if len(self.window) == 4 and max(self.window)-min(self.window) <= 6:
                self.holds.append(median(self.window))
                self.stage = 'release'
                self.window.clear()
            return
        self.window = self.window + [0] if sample == 81 else []
        if len(self.window) < 3:
            return
        self.window.clear()
        if len(self.holds) < 2:
            self.stage = 'hold'
            return
        # Estimate full travel from bottom, not a new fit of the common curve.
        value = round(median(self.holds))
        if abs(self.holds[0]-self.holds[1]) > 8 or not allowed(self.key, value):
            self.stage = 'retry'
            return
        self.stage = 'done'
        return value


class Calibration:
    def __init__(self, points):
        self.points = points
        self.driver = points.driver
        self.path = points.path.with_name('calibration-r139.json')
        self.saved, self.pending, self.touched = {}, {}, set()
        self.active = self.token = self.seen = None
        self.auto = self.failed = False
        try:
            obj = json.loads(self.path.read_text(encoding='utf8'))
            values = obj['spans']
            if (obj['version'] != 139 or type(obj['auto']) is not bool or
                    not isinstance(values, list) or len(values) != 81 or
                    any(v is not None and not allowed(k, v) for k, v in enumerate(values))):
                raise ValueError()
            self.saved = {k:v for k,v in enumerate(values) if v is not None}
            self.auto = obj['auto']
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError):
            self.failed = True

    def store(self, values, auto):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf8') as f:
                json.dump(dict(version=139, auto=auto, spans=[values.get(k) for k in range(81)]), f)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        self.saved, self.auto = values, auto

    def ask(self, key, value=None):
        d = self.driver
        if self.token is None or self.token != d._connection_token():
            raise IOError()
        q = bytearray(64)
        q[1], q[4:8] = 0x36, b'APV1'
        q[8:11] = bytes((int(value is not None), key, value or 0))
        q[11:15] = secrets.token_bytes(4)
        q[12:14] = b'CA'
        q[63] = checksum(q)
        if d.dev.write(b'\0'+bytes(q)) != 65:
            raise IOError()
        end = time.monotonic()+.45
        while time.monotonic() < end:
            r = bytes(d.dev.read_soft(65, 80) or b'')
            if len(r) == 65 and not r[0]:
                r = r[1:]
            if len(r) != 64 or r[11:15] != q[11:15]:
                continue
            q[2] = 0xa1
            if value is None:
                q[10] = r[10]
            q[63] = checksum(q)
            if r != q or self.token != d._connection_token():
                raise IOError()
            return r[10]
        raise IOError()

    def status(self, stage):
        a = self.active
        return dict(stage=stage, key=a.key if a else None, count=len(a.holds) if a else 0,
                    saved=sorted(self.saved), pending=sorted(self.pending), auto=self.auto,
                    failed=self.failed, skip=sorted(SKIP))

    def run(self, action, key=None, auto=False):
        d = self.driver
        with self.points.gate, d.transaction():
            try:
                if action == 'cancel':
                    self.active = None
                    return self.status('ready')
                if not d.is_open():
                    self.active = self.token = None
                    return self.status('offline')
                token = d._connection_token()
                if action == 'open':
                    self.active = None
                    if token != self.token:
                        self.pending.clear()
                    self.token = token
                if token != self.token:
                    raise IOError()
                if action != 'sample':
                    if self.points._ask(0, 155) != 139 or self.ask(239) != 139:
                        self.token = None
                        return self.status('unsupported')
                if action == 'open':
                    return self.status('ready')
                d.ensure_write_unlocked()
                if action == 'start' and type(key) is int and 0 <= key < 81 and key not in SKIP:
                    self.active = Measurement(key)
                    return self.status('rest')
                if action == 'sample' and self.active:
                    a = self.active
                    if time.monotonic()-a.started > 45:
                        self.active = None
                        return self.status('timeout')
                    self.ask(237, a.key)
                    time.sleep(.022)
                    value = a.feed(self.ask(238))
                    if value is not None:
                        self.pending[a.key] = value
                    result = self.status(a.stage)
                    if a.stage in ('done','retry'):
                        self.active = None
                    return result
                if action not in ('save','reset','restore') or self.active or type(auto) is not bool:
                    raise ValueError()
                values = {} if action == 'reset' else {**self.saved, **self.pending}
                targets = ({k:BASE[k] for k in self.saved.keys() | self.pending.keys() | self.touched}
                           if action == 'reset' else values)
                if action == 'restore':
                    targets = self.saved
                else:
                    self.store(self.saved, False)
                for k,v in targets.items():
                    self.touched.add(k)
                    self.ask(156+k, v)
                    if self.ask(156+k) != v:
                        raise IOError()
                if action != 'restore':
                    self.store(values, bool(values) and auto)
                    self.pending.clear()
                    self.touched.clear()
                self.failed, self.seen = False, token
                return self.status('applied')
            except Exception:
                self.active = self.token = None
                self.failed = True
                return self.status('error')

    def poll(self, slept):
        with self.points.gate:
            if self.active and time.monotonic()-self.active.started > 45:
                self.active = None
            if not self.auto or not self.saved or self.failed or self.active or self.points.paused:
                return
            if slept or not self.driver.is_open():
                self.seen = None
            if self.driver.is_open() and self.seen != self.driver._connection_token():
                self.seen = self.driver._connection_token()
                if self.run('open')['stage'] == 'ready':
                    self.run('restore')
