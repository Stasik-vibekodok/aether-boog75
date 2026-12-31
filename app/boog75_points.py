"""Own depth of the first press for every key. Needs firmware R125 or newer.

The keyboard keeps the 81 values in RAM and forgets them without power, so they are saved
here and sent again when the keyboard comes back. Nothing is written to its Flash.
0 means no own point, 1 (0.1 mm) needs R126 or newer, older firmware is silent to it. Without a point the first press then follows the Press distance of Rapid Trigger.
Wire format: apv1_codec.py. The firmware answers with the value it really stored.

R132 adds three settings, also only in RAM: the point 35 (0.15 mm), and for chosen keys Adaptive Rapid Trigger (three zones of depth with
their own Press and Release) and a dead zone at the bottom. The bits of a key and the nine common numbers: firmware/R104/patch132.py.
In the file 0.15 stays 0.1 in `values`, with the key in `half`, so that program 1.30.0 can still read it.

R138 lets every key choose between Continuous Rapid Trigger, which all have after power-on, and the ordinary one: firmware/R104/patch138.py. Keys with
the ordinary one are in `usual` of the file. This firmware also tells its number.
"""
import json
import logging
import os
import secrets
import tempfile
import threading
import time
from contextlib import nullcontext
from pathlib import Path

from apv1_codec import NAME, decode, encode, request, response, valid_point
from boog75_light import LightError, LightSession, default_folder, is_notice
from boog75_update import KeyboardAway

log = logging.getLogger('aether.boog75.points')
KEYS, FN = 81, 77
HALF, ADAPTIVE, BOTTOM, NUMBERS = 35, 0x40, 0x80, range(81, 90)
FINE = {'adaptive': {'on': False, 'keys': [], 'zones': [10, 30], 'distances': [[5, 5], [3, 3], [1, 1]]}, 'bottom': {'on': False, 'keys': [], 'depth': 3}}


def _unique_fields(pairs):
    doc = {}
    for key, value in pairs:
        if key in doc:
            raise ValueError('Duplicate first press field')
        doc[key] = value
    return doc


def _publish_new(src, dst):
    """Move within the same directory without replacing a competing writer."""
    if os.name == 'nt':
        os.rename(src, dst)  # Windows fails if dst already exists
    else:
        os.link(src, dst)
        os.unlink(src)


def _recover_replace(tmp, path, expected):
    """Claim the original, verify the file we actually moved, then publish exclusively."""
    conflict = 'First press file changed during recovery. Check the files and restart Aether.'
    if path.read_bytes() != expected:
        raise IOError(conflict)
    fd, held = tempfile.mkstemp(dir=path.parent, prefix='points-conflict-', suffix='.json')
    os.close(fd)
    held = Path(held)
    try:
        os.replace(path, held)
    except OSError:
        held.unlink(missing_ok=True)
        raise
    try:
        if held.read_bytes() != expected:
            raise IOError(conflict)
        _publish_new(tmp, path)
    except OSError:
        try:
            _publish_new(held, path)
        except OSError as e:
            # If both paths now contain data, keep both for the owner.
            raise IOError(f'{conflict} Preserved: {held.name}') from e
        raise
    # The verified original already has a durable archive.
    try:
        held.unlink()
    except OSError:
        log.warning('Extra copy of original first press file kept')


def good_fine(f):
    """A copy with the exact shape, or ValueError."""
    def number(v, lo, hi):
        if type(v) is not int or not lo <= v <= hi:
            raise ValueError('Invalid fine setting')
        return v

    def part(d):
        if type(d['on']) is not bool or type(d['keys']) is not list:
            raise ValueError('Invalid fine setting')
        keys = sorted(number(k, 0, KEYS - 1) for k in d['keys'])
        if len(set(keys)) != len(keys) or FN in keys:
            raise ValueError('Invalid fine setting')
        return {'on': d['on'], 'keys': keys}
    try:
        a, b = f['adaptive'], f['bottom']
        low, high = a['zones']
        rows = [[number(p, 1, 40), number(r, 1, 40)] for p, r in a['distances']]
        if len(rows) != 3 or low >= high:
            raise ValueError('Invalid fine setting')
        return {'adaptive': {**part(a), 'zones': [number(low, 1, 39), number(high, 2, 40)], 'distances': rows},
                'bottom': {**part(b), 'depth': number(b['depth'], 1, 20)}}
    except (KeyError, TypeError):
        raise ValueError('Invalid fine setting')


class Silent(IOError):
    """No reply: this firmware has no own points, or the packet was lost."""


class _RestoreCancelled(Exception):
    """The background job no longer owns this connection or these settings."""


class Points:
    WAIT_S = .3
    CHUNK = 8               # keys between two chances for the light, whose lease is 0.5 s
    POLL_S = 3.0
    SLEPT_S = 15.0          # a longer gap between two polls means that the PC slept
    RETRY_S = 30.0
    TRIES = 3               # questions before silence is taken for older firmware

    def __init__(self, driver, gate, path=None, streaming=lambda: False, clock=time.monotonic):
        self.driver, self.gate, self.streaming, self.clock = driver, gate, streaming, clock
        self.path = Path(path) if path else default_folder() / 'points.json'
        self.saved, self.auto = [0] * KEYS, True        # own points 0..35, without bits
        self.fine, self.wide = good_fine(FINE), None    # settings of R132; wide: does this keyboard know them, None if not asked
        self.usual, self.choice = [], None  # keys with the ordinary Rapid Trigger; choice: does this keyboard know them (R138), None if not asked
        self.number = None                  # of the firmware, if it tells it
        self._asked = None                  # the connection for which `wide` and `choice` are true
        self.live = None                    # what the keyboard holds, bits included, None if not read
        self.state = 'unknown'              # unknown, absent (other firmware), ready
        self.seen = None                    # the connection for which `live` is true
        self._pending = False               # inspected this connection before its first restore
        self.revision = 0
        self._edits = 0                     # changes from the window, see _sync
        self.paused = False                 # the person disconnected the keyboard in the window
        self._quit, self._thread = threading.Event(), None
        self.damaged = False
        self.unsaved = self.incomplete = False
        self._damaged_bytes = None
        # A previous process could have stopped after a SET but before replacing the file.
        self._marker = self.path.with_suffix(self.path.suffix + '.pending')
        try:
            self._marker.stat()
        except FileNotFoundError:
            pass
        except OSError:
            self.damaged = True
            return
        else:
            self.incomplete, self.auto = True, False
        try:
            raw_file = self.path.read_bytes()
        except FileNotFoundError:
            return
        except OSError:
            self.damaged = True
            return
        try:
            d = json.loads(raw_file.decode('utf-8'), object_pairs_hook=_unique_fields)
            values, auto = d['values'], d['auto']
            if type(auto) is not bool or type(d.get('incomplete', False)) is not bool:
                raise ValueError('Invalid restore state')
            self.incomplete = self.incomplete or d.get('incomplete', False)
            if self.incomplete:
                auto = False
            if type(values) is not list or len(values) != KEYS or not all(map(valid_point, values)):
                raise ValueError('Invalid points')
            if values[FN]:
                self.damaged, auto = True, False
                values[FN] = 0  # retain other valid keys for explicit local recovery only
            half = d.get('half', [])
            if (type(half) is not list or len(half) > KEYS
                    or any(type(k) is not int or not 0 <= k < KEYS or values[k] != 1 for k in half)
                    or len(set(half)) != len(half)):
                raise ValueError('Invalid half steps')
            for k in half:
                values[k] = HALF
            fine = good_fine(d.get('fine', FINE))
            raw = d.get('usual', [])
            usual = sorted({k for k in raw if type(k) is int and 0 <= k < KEYS and k != FN}) if type(raw) is list else []
            # Keep the legacy display of recoverable keys, but require explicit opt-in to send them.
            if type(raw) is not list or len(usual) != len(raw):
                auto = False
                self.damaged = True
            self.saved, self.auto, self.fine, self.usual = values, auto, fine, usual
        except (ValueError, KeyError, TypeError, RecursionError):
            self.damaged = True
        if self.damaged:
            self._damaged_bytes = raw_file
            log.warning('Invalid points.json, automatic restore and edits blocked')

    def require_settings(self):
        if self.damaged:
            raise ValueError('First press settings need recovery')

    def recover_file(self, confirmed):
        """Explicit, local recovery only. Never overwrite a file changed since loading."""
        if confirmed is not True or not self.damaged:
            raise ValueError('Confirm recovery of the damaged file')
        if self._damaged_bytes is None or self.path.read_bytes() != self._damaged_bytes:
            raise IOError('Cannot verify points.json. Check the file and restart Aether.')
        with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix='points-bad-', suffix='.json', delete=False) as f:
            f.write(self._damaged_bytes)
            f.flush()
            os.fsync(f.fileno())
        # Leave automatic restore off until explicitly enabled.
        values = [decode(v)[0] for v in self.live] if self.live is not None else self.saved
        values = list(values)
        values[FN] = 0
        self._save(values, False, incomplete=False, original=self._damaged_bytes)
        self.damaged = False
        self._damaged_bytes = None
        self._edits += 1
        return Path(f.name).name

    def _save(self, values, auto, fine=None, usual=None, incomplete=None, original=None):
        if values[FN]:
            raise ValueError('Fn cannot have a first press point')
        fine, usual = fine or self.fine, self.usual if usual is None else usual
        incomplete = self.incomplete if incomplete is None else incomplete
        data = {'values': [1 if v == HALF else v for v in values], 'auto': auto}
        if incomplete:
            data['incomplete'] = True
        if HALF in values:
            data['half'] = [k for k, v in enumerate(values) if v == HALF]
        if fine != FINE:
            data['fine'] = fine
        if usual:
            data['usual'] = usual
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(data, f)
                f.flush()
                os.fsync(f.fileno())
            if original is None:
                os.replace(tmp, self.path)
            else:
                _recover_replace(tmp, self.path, original)
            self._marker.unlink(missing_ok=True)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        self.saved, self.auto, self.fine, self.usual = values, auto, fine, usual
        self.unsaved, self.incomplete = False, incomplete

    def _before_edit(self):
        """Reserve a durable pause before manual SETs, even for the very first edit."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._marker.open('wb') as f:
            f.write(b'First press operation pending\n')
            f.flush()
            os.fsync(f.fileno())
        self._edits += 1

    def _interrupted(self):
        # Retain the previous target for an explicit rollback only.
        self.live = self.seen = None
        self.auto = self._pending = False
        self.incomplete = True
        if self.path.exists():
            self._commit(self.saved, incomplete=True)
        else:
            # The marker alone blocks restoration after a failed initial command.
            self.revision += 1

    def _commit(self, values, fine=None, usual=None, *, incomplete=None):
        """The device has already answered. Keep the intended local file even if the disk fails."""
        self.saved = values
        if fine is not None:
            self.fine = fine
        if usual is not None:
            self.usual = usual
        if incomplete is not None:
            self.incomplete = incomplete
        self.revision += 1
        self.unsaved = True
        self.retry_save()

    def retry_save(self):
        if self.unsaved:
            try:
                self._save(self.saved, self.auto)
            except OSError:
                log.warning('First press settings not saved on this PC')

    # -- transport, driver.transaction() held
    def _ask(self, op, key, value=0):
        # Before it is known, the byte of a key may carry the bits of R132, e.g. after a new start of the program.
        wide = bool(self.wide) or key in NUMBERS or key == NAME or op == 0 and self.wide is None
        q = request(op, key, value, secrets.randbits(32), wide)
        frame = b'\0' + q
        self.driver.usb_trace.record('TX', frame)
        if self.driver.dev.write(frame) != 65:
            raise IOError('short HID write')
        end = self.clock() + self.WAIT_S
        while self.clock() < end:
            r = bytes(self.driver._read_soft(65, 100) or b'')
            if len(r) == 65 and r[0] == 0:
                r = r[1:]
            # Late replies to others and notices (Fn and a light key) are not ours.
            if len(r) == 64 and r[11:15] == q[11:15] and not is_notice(r):
                return response(r, q, wide)
        raise Silent('no reply about own points')

    def _get(self, key):
        try:
            return self._ask(0, key)
        except Silent:
            return self._ask(0, key)        # reading changes nothing, so it may be repeated once

    def _put(self, key, value):
        if key == FN:
            raise ValueError('Fn cannot have a first press point')
        try:
            return self._ask(1, key, value)
        except Silent:
            if self._get(key) != value:     # the reply was lost or the request was: look, then try once more
                self._ask(1, key, value)

    def _put_saved(self, key, value):
        """A saved 0.1 mm becomes 0.2 on R125, 0.15 becomes 0.1 before R132. The file keeps what was wished for the next firmware."""
        if not self.wide and value == HALF:
            value = 1
        try:
            self._put(key, value)
        except Silent:
            if value != 1:
                raise
            value = 2
            self._put(key, value)
        return value

    def _probe(self, look=False, guard=None):
        """Is it the R1xx family, does it know own points, and the settings of R132? Other firmware gets no unknown command.
        The number of R138 is asked only if somebody wants to know it: R137 and older are silent to it, and waiting takes time."""
        try:
            with self.gate, self.driver.transaction():
                if guard:
                    guard()
                if not self.streaming():    # a running effect has identified the keyboard already
                    s = LightSession(self.driver, clock=self.clock)
                    s.drain()
                    s.identify()
                token = self.driver._connection_token()
                if self._asked != token:
                    self.wide = self.choice = self.number = None
        except LightError as e:
            if e.kind == 'firmware':
                return False
            raise
        if self._answers(0, self.TRIES, guard) is None:
            return None  # silence is uncertain, unlike an incompatible identification
        if self.wide is None:
            self.wide = self._answers(NUMBERS[0], self.TRIES, guard) is not None
            self._asked = token
        if not self.wide:
            self.choice = False
        elif self.choice is None and (look or self.usual):
            self.number = self._answers(NAME, self.TRIES if self.usual else 2, guard)
            self.choice = self.number is not None and self.number >= 138
        return True

    def _answers(self, key, tries=TRIES, guard=None):
        """The answer, or None. Firmware that does not know the question is silent, and a lost reply looks the same. So silence is believed
        only after TRIES questions. Each is a turn of its own, the light goes on between them: waiting takes time from it."""
        for n in range(tries):
            if n:
                time.sleep(.02)
            with self.gate, self.driver.transaction():
                if guard:
                    guard()
                try:
                    return self._ask(0, key)
                except Silent:
                    pass
        return None

    def _each(self, keys, work, guard=None):
        """`work(key)` for all keys. Background work checks its guard under the gate and yields to lighting between batches."""
        keys, out = list(keys), []
        for i in range(0, len(keys), self.CHUNK):
            with self.gate if guard else nullcontext(), self.driver.transaction():
                if guard:
                    guard()
                out += [work(k) for k in keys[i:i + self.CHUNK]]
            if guard:
                time.sleep(.02)
        return out

    def _can_restore(self):
        return not self.damaged and self.auto and (any(self.saved) or bool(self.usual) or any(f['on'] and f['keys'] for f in self.fine.values()))

    def restore_target(self):
        """What a later poll can put back, independently of the current RAM."""
        if self.incomplete:
            return dict(incomplete=True)
        if not self.damaged and (any(self.saved) or self.usual or self.fine != FINE):
            return dict(values=self.saved, usual=self.usual, fine=self.fine)

    def _sync(self, guard=None, look=False, restore=True):
        """A read may populate the cache without consuming the next automatic restore."""
        token = self.driver._connection_token()
        supported = self._probe(look, guard)
        if not supported:
            with self.gate:
                if guard:
                    guard()
                # An unanswered first probe after reconnect must not consume the restore.
                # Defer once per new session or pending preview. Repeated silence stays idle.
                first = self.seen != token or (self.state == 'ready' and self._pending)
                self._pending = supported is None and first and self._can_restore()
                self.state, self.live, self.seen, self.number = 'absent', None, token, None
                self.revision += 1
            return
        live = self._each(range(KEYS), self._get, guard)
        if restore and self._can_restore() and not self.driver.rgb_write_fault:
            self._bring(live, guard)
        with self.gate:
            if guard:
                guard()
            # The first successful read after silence is still a preview, even on the same handle.
            self._pending = not restore and self._can_restore() and (
                self._pending or self.seen != token or self.state == 'absent')
            self.state, self.live, self.seen = 'ready', live, token
            self.revision += 1

    def _bring(self, live, guard=None, *, target=None):
        """Send what is saved to the keys that hold something else. `live` follows."""
        values, usual, fine = target if target is not None else (self.saved, self.usual, self.fine)
        if values[FN]:
            raise ValueError('Fn cannot have a first press point')
        if self.wide:
            self._send_numbers(fine, guard)
        want = [encode(v, self._bits(k, fine), bool(self.choice) and k in usual) for k, v in enumerate(values)]
        lost = [k for k in range(KEYS) if k != FN and live[k] != want[k]]
        for k, v in zip(lost, self._each(lost, lambda k: self._put_saved(k, want[k]), guard)):
            live[k] = v
        if lost:
            log.info('own points sent to %d keys', len(lost))

    def _bits(self, key, fine=None):
        f = fine or self.fine
        return 0 if not self.wide else sum(bit for name, bit in (('adaptive', ADAPTIVE), ('bottom', BOTTOM)) if f[name]['on'] and key in f[name]['keys'])

    def _send_numbers(self, fine, guard=None):
        """The common numbers go before the bits that make keys use them. Without such a key nothing is sent."""
        a, b = fine['adaptive'], fine['bottom']
        want = [*a['zones'], *(v for row in a['distances'] for v in row), b['depth']]
        if any(x['on'] and x['keys'] for x in (a, b)):
            def one(k):
                if self._get(k) != want[k - 81]:
                    self._put(k, want[k - 81])
            self._each(NUMBERS, one, guard)

    # -- window, gate held by the caller
    def _eligible(self):
        table, keymap = self.driver._read_table(), self.driver._read_keymap_raw()
        return [k for k in range(KEYS) if k != FN and table[4*k+1] == 2 and keymap[2*k] not in (0xDA, 0x98)]

    def _observed(self):
        """Use the acknowledged mode bits. Preserve choices without a wire representation."""
        fine, usual = good_fine(self.fine), list(self.usual)
        if self.state == 'ready' and self.live is not None:
            decoded = [decode(v) for v in self.live]
            if self.choice:
                usual = [k for k, (point, _, off) in enumerate(decoded)
                         if k != FN and (off or (point == HALF and k in self.usual))]
            if self.wide:
                for name, bit in (('bottom', BOTTOM), ('adaptive', ADAPTIVE)):
                    part = fine[name]
                    active = [k for k, (_, bits, off) in enumerate(decoded) if k != FN and
                              (bits & bit or (off and bit == ADAPTIVE and part['on'] and k in part['keys']))]
                    if active or (part['on'] and part['keys']):
                        part.update(on=bool(active), keys=active)
        return fine, usual

    def _result(self, eligible):
        fine, usual = self._observed()
        return dict(state=self.state, values=[decode(v)[0] for v in self.live or [0] * KEYS], eligible=eligible,
                    revision=self.revision, restore_pending=self._pending, unsaved=self.unsaved, incomplete=self.incomplete,
                    crt=dict(state='ready' if self.state == 'ready' and self.choice else 'absent' if self.state == 'absent' or self.choice is False else 'unknown', off=usual, number=self.number),
                    fine={**fine, 'state': 'ready' if self.state == 'ready' and self.wide else 'absent' if self.wide is False else 'unknown'},
                    auto=self.auto and not self.damaged, damaged=self.damaged, saved=sum(map(bool, self.saved)))

    def cached(self):
        """Status never probes the keyboard or recomputes eligibility."""
        if not self.paused and self.seen is not None and self.seen == self.driver._connection_token():
            result = self._result([])
            del result['eligible']
            return result

    def read(self):
        self.paused = False
        self.driver.connect()
        eligible = self._eligible()
        self.wide, self.choice = self.wide or None, self.choice or None      # the window looks again, a lost reply must not hide the settings
        self._sync(look=True, restore=False)
        return self._result(eligible)

    def set(self, indices, value):
        self.require_settings()
        if (type(indices) is not list or not indices or len(set(map(str, indices))) != len(indices)
                or any(type(k) is not int or not 0 <= k < KEYS for k in indices) or not (valid_point(value) or value == HALF and type(value) is int)):
            raise ValueError('Invalid own point or selection')
        self.paused = False
        self.driver.ensure_write_unlocked()
        self.driver.connect()
        eligible = self._eligible()
        if self._pending or self.live is None or self.state != 'ready' or self.seen != self.driver._connection_token():
            self._sync()
        if self.state != 'ready':
            raise IOError('This firmware has no own points. Firmware R125 or newer is needed.')
        if value == HALF and not self.wide:
            raise IOError('The first press at 0.15 mm needs firmware R134.')
        # Taking a point away is allowed for every key, also one that got DKS since.
        keys = [k for k in indices if k != FN and (value == 0 or k in eligible)]
        if not keys:
            raise ValueError('None of the selected keys can have an own point')
        def byte(k):                        # the other settings of the key stay
            point, bits, usual = decode(self.live[k])
            if usual and value == HALF:
                # Ordinary RT used bit 6 for the point. At the half step it carries Adaptive again.
                bits |= self._bits(k) & ADAPTIVE
            return encode(value, bits, usual or point == HALF and bool(self.choice) and k in self.usual)
        new = {k: byte(k) for k in keys}
        self._before_edit()
        try:
            self._each(keys, lambda k: self._put(k, new[k]))
        except Silent:
            self._interrupted()
            if value == 1:
                raise IOError('The keyboard did not take 0.1 mm. Firmware R126 or newer is needed for it, with R125 use 0.2 mm.')
            raise
        except Exception:
            self._interrupted()
            raise
        for k in keys:
            self.live[k] = new[k]
        # Without automatic sending the keyboard may hold less than the file. The file follows the keyboard.
        # Only where an older firmware got the nearest value it can do, the wish stays in the file.
        near = {HALF: (1, 2), 1: (2,)}
        confirmed = [s if k not in keys and (self.incomplete or decode(v)[0] in near.get(s, ())) else decode(v)[0]
                     for k, (s, v) in enumerate(zip(self.saved, self.live))]
        confirmed[FN] = 0
        self._commit(confirmed)
        return {**self._result(eligible), 'done': len(keys), 'skipped': [k for k in indices if k not in keys]}

    def set_fine(self, fine):
        """Adaptive Rapid Trigger and the dead zone at the bottom. Needs R132."""
        self.require_settings()
        fine = good_fine(fine)
        self.paused = False
        self.driver.ensure_write_unlocked()
        self.driver.connect()
        eligible = self._eligible()
        if self._pending or self.live is None or self.state != 'ready' or self.seen != self.driver._connection_token():
            self._sync()
        if self.state != 'ready' or not self.wide:
            raise IOError('This setting needs firmware R134.')
        self._before_edit()
        now = [decode(v) for v in self.live]
        want = [encode(p, self._bits(k, fine), u) for k, (p, _, u) in enumerate(now)]
        # A key that stops using a setting leaves first, the common numbers change next, new keys come last.
        less = [encode(p, self._bits(k, fine) & b, u) for k, (p, b, u) in enumerate(now)]
        less[FN] = want[FN] = self.live[FN]
        try:
            self._each([k for k in range(KEYS) if less[k] != self.live[k]], lambda k: self._put(k, less[k]))
            self._send_numbers(fine)
            self._each([k for k in range(KEYS) if want[k] != less[k]], lambda k: self._put(k, want[k]))
        except Exception:
            self._interrupted()
            raise
        self.live = want
        self._commit(self.saved, fine)
        return self._result(eligible)

    def set_continuous(self, indices, on):
        """Continuous Rapid Trigger, as every key has it after power-on, or the ordinary one, which works only below the first press point. Needs R138."""
        self.require_settings()
        if (type(indices) is not list or not indices or len(set(map(str, indices))) != len(indices)
                or any(type(k) is not int or not 0 <= k < KEYS for k in indices) or type(on) is not bool):
            raise ValueError('Invalid choice or selection')
        self.paused = False
        self.driver.ensure_write_unlocked()
        self.driver.connect()
        eligible = self._eligible()
        if self._pending or self.live is None or self.state != 'ready' or self.choice is None or self.seen != self.driver._connection_token():
            self._sync(look=True)
        if self.state != 'ready' or not self.choice:
            raise IOError('Continuous Rapid Trigger can be switched only with firmware R138.')
        keys = [k for k in indices if k in eligible or on and k in self.usual]
        if not keys:
            raise ValueError('None of the selected keys has Rapid Trigger')
        self._before_edit()
        usual = sorted(set(self.usual) - set(keys) if on else set(self.usual) | set(keys))
        want = {}
        for k in keys:
            point, bits, _ = decode(self.live[k])
            want[k] = encode(point, bits & BOTTOM | self._bits(k) & ADAPTIVE, not on)
        try:
            self._send_numbers(self.fine, False)        # a key may come back to Adaptive Rapid Trigger
            self._each([k for k in keys if want[k] != self.live[k]], lambda k: self._put(k, want[k]))
        except Exception:
            self._interrupted()
            raise
        for k in keys:
            self.live[k] = want[k]
        self._commit(self.saved, usual=usual)
        return {**self._result(eligible), 'done': len(keys), 'skipped': [k for k in indices if k not in keys]}

    def put(self, values, usual, fine):
        """All settings at once, from a profile. As after power-on they go to every key, so one with an Advanced Key gets its point back when that is switched off."""
        self.require_settings()
        fine = good_fine(fine)
        if len(values) != KEYS or values[FN] or not all(valid_point(v) or type(v) is int and v == HALF for v in values) or any(type(k) is not int or not 0 <= k < KEYS or k == FN for k in usual):
            raise ValueError('Invalid own point or selection')
        self.paused = False
        self.driver.ensure_write_unlocked()
        self.driver.connect()
        eligible = self._eligible()
        if self.live is None or self.state != 'ready' or self.choice is None or self.seen != self.driver._connection_token():
            self._sync(look=True, restore=False)
        if self.state != 'ready':
            raise IOError('This firmware has no own points. Firmware R125 or newer is needed.')
        self._before_edit()
        values, usual = list(values), sorted(set(usual))
        self._pending = False
        try:
            self._bring(self.live, target=(values, usual, fine))
        except Exception:
            # Some keys may have accepted the change. Neither plan may run unattended.
            self._interrupted()
            raise
        self._commit(values, fine, usual, incomplete=False)
        return self._result(eligible)

    def set_auto(self, on):
        self.require_settings()
        if type(on) is not bool:
            raise ValueError('Invalid choice')
        changed = on != self.auto
        self._save(self.saved, on, incomplete=False if on else self.incomplete)
        self.revision += 1
        self._pending = False
        if changed:
            self._edits += 1
        if on:
            self.seen = None                # send now what was not sent before
        return self.auto

    # -- after power-on
    def poll(self, slept=False):
        """Send saved points once per appearance of the keyboard. True if there was something to do."""
        if self.paused or not self._can_restore() or self.driver.rgb_write_fault:
            return False
        if slept or not self.driver.present():
            self.seen = self.wide = self.choice = None
            if not slept:
                return False
        with self.gate, self.driver.transaction():
            if self.paused or not self._can_restore() or self.driver.rgb_write_fault:
                return False
            if not self._pending and self.seen is not None and self.seen == self.driver._connection_token():
                if self.streaming():
                    return False                # its frames notice a dead handle
                try:
                    self.driver.dev.read_soft(65, 1)    # sends nothing, but fails if the cable was out for a moment
                    return False
                except Exception:
                    self.driver.disconnect()
            if not self.driver.is_open():
                self.driver.connect()
            token, edits = self.driver._connection_token(), self._edits

        def check():
            # Called under the gate before each shared batch, including the common Fine numbers.
            if (edits != self._edits or self.paused or not self.auto or self.driver.rgb_write_fault
                    or not self.driver.is_open() or token != self.driver._connection_token()):
                raise _RestoreCancelled

        try:
            self._sync(guard=check)
        except _RestoreCancelled:
            pass
        return True

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='boog75-points', daemon=True)
            self._thread.start()

    def stop(self):
        self._quit.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(3)

    def _run(self):
        last, pause = time.monotonic(), .5
        while not self._quit.wait(pause):
            now = time.monotonic()
            slept, last, pause = now - last > pause + self.SLEPT_S, now, self.POLL_S
            try:
                self.poll(slept)
                if hasattr(self, 'calibration_poll'):
                    self.calibration_poll(slept)
            except Exception as e:
                # The handle may belong to a keyboard that was unplugged. The next poll opens a new one.
                if not isinstance(e, KeyboardAway):     # the driver has logged that one
                    log.warning('own points: %s', e)
                self.seen = None
                pause = self.RETRY_S if isinstance(e, ValueError) else self.POLL_S * 2
                with self.gate, self.driver.transaction():
                    try:
                        if not self.streaming():
                            self.driver.disconnect()
                    except Exception:
                        pass
