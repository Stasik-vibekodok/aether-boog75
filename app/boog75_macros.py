"""Macros: one key of the BOOG75 plays a list of key presses, pauses and text. The PC plays it, so it works while Aether runs.

The keyboard has macros of its own, but how to write them into it is not known for sure, and a wrong guess goes to Flash.
Instead a macro gets one of the keys F14-F24 as its sign. Remap sets a key to that sign, KeyWatch hears it from this keyboard
only, and the player sends the steps with SendInput. Windows marks sent input as not coming from a device, so a macro cannot
start another one. No USB traffic. Steps are stored in one local file, and never written to the log.
"""
import ctypes as C
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import NamedTuple

import boog75_light
from boog75_codes import LOUDER, NAMES, OFF, SCAN, TARGETS
from boog75_full_profiles import atomic

log = logging.getLogger('aether.boog75.macros')
SIGNS = tuple(range(0x87, 0x7C, -1))        # F24 first: F13 is a key of the board, and F14 and up may be in use elsewhere
MODES = ('once', 'hold', 'toggle')          # one run; again and again while held; on and off by a press
STEPS, WAIT_MS, TEXT, NAME, RUN_MS = 300, 60_000, 500, 40, 600_000
GAP_MS = (10, 10_000)                       # pause between two rounds
TIMES = 1000                                # rounds of a macro that plays `once`
FORMAT, FILE_CHARS = 'aether-macros', 8_000_000
TAP_S, LETTER_S, SLICE_S = .025, .004, .01  # a game sees a key only if it stays down for a frame
MEDIA = {**{c: c for c in range(0xA6, 0xB6)}, 0xB8: 0xB6, 0xB9: 0xB7, 0x13: 0x13}      # codes without a scan code of their own -> Windows key
MOUSE = {0x01: (0x02, 0x04, 0), 0x02: (0x08, 0x10, 0), 0x04: (0x20, 0x40, 0), 0x05: (0x80, 0x100, 1), 0x06: (0x80, 0x100, 2)}   # down, up, which
WHEEL = {0x07: (0x800, 120), 0x0A: (0x800, -120), 0x0B: (0x1000, -120), 0x0C: (0x1000, 120)}
PLAYABLE = frozenset(c for c in TARGETS if c != OFF)
assert all(c in SCAN or c in MEDIA or c in MOUSE or c in WHEEL for c in PLAYABLE)


def good_steps(steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= STEPS:
        raise ValueError(f'A macro needs 1 to {STEPS} steps')
    out, total = [], 0
    for s in steps:
        what = s.get('do') if isinstance(s, dict) else None
        if what in ('tap', 'down', 'up') and set(s) == {'do', 'key'} and type(s['key']) is int and s['key'] in PLAYABLE:
            if s['key'] in WHEEL and what != 'tap':
                raise ValueError('The wheel can only be turned')
        elif what == 'wait' and set(s) == {'do', 'ms'} and type(s['ms']) is int and 1 <= s['ms'] <= WAIT_MS:
            total += s['ms']
        elif what == 'text' and set(s) == {'do', 'text'} and isinstance(s['text'], str) and 1 <= len(s['text']) <= TEXT and '\0' not in s['text']:
            s['text'].encode('utf-16-le')           # half of a character pair cannot be typed
        else:
            raise ValueError('Invalid macro step')
        out.append(dict(s))
    if total > RUN_MS:
        raise ValueError('The pauses of a macro may take ten minutes at most')
    return out


def good_macro(m):
    """name, mode, gap, steps and times, checked. `times` came with 2.2.0: without it a macro plays one round."""
    if not isinstance(m, dict) or set(m) - {'times'} != {'name', 'mode', 'gap', 'steps'}:
        raise ValueError('Invalid macro')
    name = m['name'].strip() if isinstance(m['name'], str) else ''
    if not 1 <= len(name) <= NAME or any(ord(c) < 32 for c in name):
        raise ValueError(f'The name of a macro must have 1 to {NAME} characters')
    if m['mode'] not in MODES or type(m['gap']) is not int or not GAP_MS[0] <= m['gap'] <= GAP_MS[1]:
        raise ValueError('Invalid macro mode')
    times = m.get('times', 1)
    if type(times) is not int or not 1 <= times <= TIMES:
        raise ValueError(f'A macro can play 1 to {TIMES} times')
    return dict(name=name, mode=m['mode'], gap=m['gap'], times=times if m['mode'] == 'once' else 1, steps=good_steps(m['steps']))


# ---- Windows -------------------------------------------------------------------
class _Mouse(C.Structure):
    _fields_ = [('dx', C.c_long), ('dy', C.c_long), ('data', C.c_ulong), ('flags', C.c_ulong), ('time', C.c_ulong), ('extra', C.c_size_t)]


class _Key(C.Structure):
    _fields_ = [('vk', C.c_ushort), ('scan', C.c_ushort), ('flags', C.c_ulong), ('time', C.c_ulong), ('extra', C.c_size_t)]


class _Either(C.Union):
    _fields_ = [('mouse', _Mouse), ('key', _Key)]


class _Input(C.Structure):
    _anonymous_ = ('u',)
    _fields_ = [('type', C.c_ulong), ('u', _Either)]


def as_input(code, down):
    """One press or release as Windows wants it. A key goes by its scan code: games look at that one, and the layout stays the person's."""
    x = _Input()
    if code in WHEEL:
        flags, amount = WHEEL[code]
        x.type, x.mouse.flags, x.mouse.data = 0, flags, amount & 0xFFFFFFFF
    elif code in MOUSE:
        on, off, which = MOUSE[code]
        x.type, x.mouse.flags, x.mouse.data = 0, on if down else off, which
    else:
        x.type = 1
        if code in SCAN:
            x.key.scan, x.key.flags = SCAN[code] & 0xFF, 8 | (1 if SCAN[code] > 0xFF else 0)
        else:
            x.key.vk, x.key.flags = MEDIA[code], 0 if code == 0x13 else 1
        x.key.flags |= 0 if down else 2
    return x


def as_text(text):
    out = []
    raw = text.encode('utf-16-le')
    for i in range(0, len(raw), 2):
        for flags in (4, 6):
            x = _Input(); x.type, x.key.scan, x.key.flags = 1, raw[i] | raw[i+1] << 8, flags
            out.append(x)
    return out


def _user32():
    u = C.WinDLL('user32', use_last_error=True)
    u.SendInput.argtypes = [C.c_uint, C.c_void_p, C.c_int]
    u.GetAsyncKeyState.argtypes, u.GetAsyncKeyState.restype = [C.c_int], C.c_short
    return u


class Windows:
    def __init__(self):
        self.user = _user32() if os.name == 'nt' else None

    def send(self, inputs):
        if self.user is not None:
            self.user.SendInput(len(inputs), C.byref((_Input * len(inputs))(*inputs)), C.sizeof(_Input))

    def held(self, code):
        """The sign as Windows sees it: a release can be missed, for example when the screen is locked."""
        return self.user is not None and bool(self.user.GetAsyncKeyState(code) & 0x8000)


class MacroPlan(NamedTuple):
    signs: dict
    additions: list
    previous: list

    @property
    def names(self):
        return [m['name'] for m in self.additions]


class Macros:
    def __init__(self, light, path=None, windows=None, clock=time.monotonic, sleep=time.sleep):
        self.light, self.clock, self.sleep = light, clock, sleep
        self.path = Path(path) if path else boog75_light.default_folder() / 'macros.json'
        self.windows = windows or Windows()
        self.on, self.list = True, []
        self.listening = False
        self.paused = False
        self._runs = {}                     # number of a macro -> (thread, stop)
        self._lock = threading.RLock()
        try:
            d = json.loads(self.path.read_text(encoding='utf-8'))
            self.on = d['on'] is not False
            for m in d['macros']:
                x = dict(id=m['id'], sign=m['sign'], **good_macro(dict({k: m[k] for k in ('name', 'mode', 'gap', 'steps')}, times=m.get('times', 1))))
                if type(x['id']) is int and x['sign'] in SIGNS and all(x['id'] != o['id'] and x['sign'] != o['sign'] for o in self.list):
                    self.list.append(x)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.warning('macros cannot be read: %s', type(e).__name__)
            self._keep_bad()

    def _keep_bad(self):
        # The next save would replace a damaged file for good.
        try:
            os.replace(self.path, self.path.with_suffix('.bad.json'))
        except OSError:
            pass

    def _save(self):
        atomic(self.path, dict(schema=1, on=self.on, macros=self.list))

    # -- from the window
    def status(self):
        with self._lock:
            return dict(on=self.on, listening=self.listening, macros=json.loads(json.dumps(self.list)), running=sorted(self._runs),
                        most=len(SIGNS), steps=STEPS, wait=WAIT_MS, text=TEXT, gap=list(GAP_MS), times=TIMES)

    def put(self, macro, number=None, taken=()):
        """A new macro, or another content for `number`. `taken` are signs that keys send for themselves."""
        macro = good_macro(macro)
        with self._lock:
            old = next((m for m in self.list if m['id'] == number), None)
            if number is not None and old is None:
                raise ValueError('This macro does not exist any more')
            before = list(self.list)
            if old is not None:
                self._end(number)
                self.list = [dict(m, **macro) if m is old else m for m in self.list]
            else:
                used = {m['sign'] for m in self.list}
                sign = next((s for s in SIGNS if s not in used and s not in taken), None)
                if sign is None:
                    raise ValueError(f'There is room for {len(SIGNS)} macros. Delete one first.')
                number = max((m['id'] for m in self.list), default=0) + 1
                self.list = [*self.list, dict(id=number, sign=sign, **macro)]
            self._store(before)
        self.listen()
        return number

    def stand_in(self, code, held=False, taken=()):
        """(sign, number if it is new) of a macro that only presses `code`. For DKS and Mod Tap, see LOST in boog75_codes."""
        held = held and code in LOUDER
        what = dict(mode='hold' if held else 'once', times=1, steps=[dict(do='tap', key=code)])
        with self._lock:
            old = next((m for m in self.list if all(m[k] == v for k, v in what.items())), None)
            if old is not None:
                return old['sign'], None
            number = self.put(dict(what, name=NAMES[code][0] + (', while held' if held else ''), gap=70), taken=taken)
            return next(m['sign'] for m in self.list if m['id'] == number), number

    def plan(self, saved, taken=()):
        """Resolve signs and the exact macros to add without changing the local list.
        All profiles share the macros: one with the same sign and name was changed later and stays as it is now. `taken` as in `put`."""
        def what(m): return {k: v for k, v in m.items() if k not in ('id', 'sign')}
        with self._lock:
            here, new = {}, []
            for m in saved:
                old = next((x for x in self.list if (x['sign'], x['name']) == (m['sign'], m['name'])), None) or next((x for x in self.list if what(x) == what(m)), None)
                if old is None:
                    new.append(m)
                else:
                    here[m['sign']] = old['sign']
            free = [s for s in SIGNS if s not in taken and all(s != x['sign'] for x in self.list)]
            if len(new) > len(free):
                raise ValueError(f'The profile has {len(new)} macros that are not here, and there is room for {len(free)}. Delete a macro first.')
            for m in sorted(new, key=lambda m: m['sign'] not in free):          # those that can keep their sign choose first
                here[m['sign']] = m['sign'] if m['sign'] in free else free[0]
                free.remove(here[m['sign']])
            return MacroPlan(here, [dict(m, sign=here[m['sign']]) for m in new], list(self.list))

    def bring(self, plan):
        """Install the reviewed additions before their signs are assigned to keys."""
        with self._lock:
            if self.list != plan.previous:
                raise IOError('Profile or keyboard changed; review again')
            if not plan.additions:
                return []
            first = max((m['id'] for m in self.list), default=0) + 1
            before = list(self.list)
            self.list = [*self.list, *(dict(id=first + i, **m) for i, m in enumerate(plan.additions))]
            self._store(before)
        self.listen()
        return list(range(first, first + len(plan.additions)))

    def drop(self, number):
        with self._lock:
            before = list(self.list)
            self._end(number)
            self.list = [m for m in self.list if m['id'] != number]
            self._store(before)
        self.listen()

    # -- a file of its own, for another PC or for keeping. The signs stay out of it: here other keys may use them.
    def export_text(self, number=None):
        """All macros, or the one with this number."""
        with self._lock:
            chosen = [m for m in self.list if number is None or m['id'] == number]
        if not chosen:
            raise ValueError('This macro does not exist any more' if number is not None else 'There are no macros to save')
        return json.dumps(dict(format=FORMAT, schema=1, macros=[{k: v for k, v in m.items() if k not in ('id', 'sign')} for m in chosen]), ensure_ascii=False, indent=1)

    def import_text(self, text, taken=()):
        """Adds the macros of such a file, all or none. Those that are here already, equal in everything, are left out."""
        try:
            if not isinstance(text, str) or len(text) > FILE_CHARS:
                raise ValueError
            d = json.loads(text)
            if d['format'] != FORMAT or d['schema'] != 1 or not isinstance(d['macros'], list) or not d['macros']:
                raise ValueError
            found = [good_macro(m) for m in d['macros']]
        except (ValueError, KeyError, TypeError, RecursionError):
            raise ValueError('This is not a file with macros of Aether, or it is damaged') from None
        with self._lock:
            have, new = [{k: v for k, v in m.items() if k not in ('id', 'sign')} for m in self.list], []
            for m in found:
                if m not in have and m not in new:
                    new.append(m)
            free = [s for s in SIGNS if s not in taken and all(s != m['sign'] for m in self.list)]
            if len(new) > len(free):
                raise ValueError(f'The file has {len(new)} new macros, and there is room for {len(free)}')
            before, first = list(self.list), max((m['id'] for m in self.list), default=0) + 1
            if new:
                self.list = [*self.list, *(dict(id=first + i, sign=free[i], **m) for i, m in enumerate(new))]
                self._store(before)
        self.listen()
        return dict(added=len(new), had=len(found) - len(new))

    def _store(self, before):
        try:
            self._save()
        except OSError:
            self.list = before
            raise

    def switch(self, on):
        if type(on) is not bool:
            raise ValueError('Invalid switch')
        with self._lock:
            self.on = on
            if not on:
                self.quiet()
            self._save()
        self.listen()

    def test(self, number):
        """As a press would do it, but `hold` and `toggle` play one round: to see it in the window."""
        with self._lock:
            if self.paused:
                raise ValueError('Reconnect before testing macros')
            m = next((m for m in self.list if m['id'] == number), None)
            if m is None:
                raise ValueError('This macro does not exist any more')
            if number not in self._runs:
                self._begin(dict(m, mode='once'))

    # -- listening
    def pause(self):
        with self._lock:
            self.paused = True
        self.stop()

    def resume(self):
        if self.paused:
            self.paused = False
            self.listen()

    def listen(self):
        on = not self.paused and self.on and bool(self.list)
        self.light.keys.on_code = self.event if on else None
        ok = self.light._listen(on, 'macros')
        if on and not ok:
            log.warning('macros: key events are unavailable')
        self.listening = on and ok

    def stop(self):
        self.light.keys.on_code = None
        self.light._listen(False, 'macros')
        self.listening = False
        runs = self.quiet()
        for t in runs:
            if t is not threading.current_thread():
                t.join(1)

    def quiet(self):
        """Every running macro ends and lets go of its keys."""
        with self._lock:
            runs = [t for t, stop in self._runs.values() if stop.set() or True]
        return runs

    def event(self, code, pressed):
        """From the thread that listens to keys."""
        with self._lock:
            m = next((m for m in self.list if m['sign'] == code), None) if self.on and not self.paused else None
            if m is None:
                return
            running = m['id'] in self._runs
            if pressed and not running:
                self._begin(m)
            elif running and (m['mode'] == 'toggle' or m['times'] > 1 if pressed else m['mode'] == 'hold'):     # a long row of rounds can be stopped by its key
                self._end(m['id'])

    def _end(self, number):
        if number in self._runs:
            self._runs[number][1].set()

    def _begin(self, m):
        stop = threading.Event()
        t = threading.Thread(target=self._play, args=(m, stop), name='boog75-macro', daemon=True)
        self._runs[m['id']] = t, stop
        t.start()

    # -- playing, one thread for each running macro
    def _wait(self, seconds, stop):
        """Exact to about a millisecond, and ends at once when the macro is stopped."""
        end = self.clock() + seconds
        while not stop.is_set():
            left = end - self.clock()
            if left <= 0:
                return
            self.sleep(min(left, SLICE_S))

    def _play(self, m, stop):
        down, left = [], m['times']

        def key(code, on):
            self.windows.send([as_input(code, on)])
            if on and code not in WHEEL and code not in down:
                down.append(code)
            elif not on and code in down:
                down.remove(code)
        try:
            while not stop.is_set():
                for s in m['steps']:
                    if stop.is_set():
                        break
                    if s['do'] == 'wait':
                        self._wait(s['ms'] / 1000, stop)
                    elif s['do'] == 'text':
                        for part in s['text'].replace('\r\n', '\n'):
                            if stop.is_set():
                                break
                            if part == '\n':
                                key(0x0D, True); self._wait(TAP_S, stop); key(0x0D, False)
                            else:
                                self.windows.send(as_text(part))
                            self._wait(LETTER_S, stop)
                    elif s['do'] == 'tap':
                        key(s['key'], True)
                        if s['key'] not in WHEEL:
                            self._wait(TAP_S, stop); key(s['key'], False)
                        self._wait(LETTER_S, stop)
                    else:
                        key(s['key'], s['do'] == 'down')
                left -= 1
                if m['mode'] == 'once' and left < 1 or m['mode'] == 'hold' and not self.windows.held(m['sign']):
                    break
                self._wait(m['gap'] / 1000, stop)
        except Exception as e:
            log.warning('a macro ended: %s', type(e).__name__)
        finally:
            for code in reversed(list(down)):       # nothing may stay pressed
                try:
                    key(code, False)
                except Exception:
                    pass
            with self._lock:
                if self._runs.get(m['id'], (None,))[0] is threading.current_thread():
                    del self._runs[m['id']]
