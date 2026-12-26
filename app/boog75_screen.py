"""Colours of the main screen for the light "Screen colours" (the owner's wish of 25.12.2026).

Windows hands the picture to the graphics card (Desktop Duplication), the card makes it about 60 dots wide, and only
those dots come into this program. On the owner's 4K screen that takes 0.5 ms; reading the screen through GDI took
33 to 50 ms and up to 27 ms of a processor. The dots live in memory until the next ones: nothing is saved, logged or sent.

Up to ten areas of the screen may have keys of their own, for example the health bar of a game (the owner's wish of
25.12.2026). They are cut out of a larger copy that the card has made anyway, so a thin bar is not lost among 60 dots.
To choose them the window asks for one whole picture. That happens only when a button is pressed.

The screen is read only while the light asks for its colours: a few seconds after the last question everything is let go.
"""
import ctypes
import json
import logging
import math
import threading
import time
import uuid
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger('aether.screen')
KEYS = 81
WIDE, HIGH = 628, 267                   # the keyboard in the units of its layout
DOTS = 64                               # the small picture is at most this wide
AREAS = 10                              # areas of the screen with keys of their own
AREA_W, AREA_H = 1024, 256              # an area is at most so many dots: a thin bar across the whole screen still has some height
WINDOW_W = 1920                         # the picture on which the window chooses places is at most this wide
POINT = .0015                           # a place smaller than this both ways is one dot of that picture (frames are .002 and more)
FINE, THIN = 48, 3                      # about so many dots along its longer side, and at least so many across it
SQUARE = bytes(int(v * v / 255 + .5) for v in range(256))      # LEDs are linear, the screen is not


# ---- Windows ----------------------------------------------------------------
class Lost(OSError):
    """The picture is gone for a moment: another resolution, the lock screen, a question of Windows."""


_P, _PP, _U = ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint


class _Output(ctypes.Structure):
    _fields_ = [('name', ctypes.c_wchar * 32), ('rect', wintypes.RECT), ('attached', wintypes.BOOL), ('rotation', ctypes.c_int), ('monitor', _P)]


class _Texture(ctypes.Structure):
    _fields_ = [(n, _U) for n in ('width', 'height', 'levels', 'array', 'format', 'samples', 'quality', 'usage', 'bind', 'cpu', 'misc')]


class _Mapped(ctypes.Structure):
    _fields_ = [('data', _P), ('row', _U), ('depth', _U)]


class _Box(ctypes.Structure):
    _fields_ = [(n, _U) for n in ('left', 'top', 'front', 'right', 'bottom', 'back')]


class _Frame(ctypes.Structure):
    _fields_ = [('presented', ctypes.c_longlong), ('mouse', ctypes.c_longlong), ('frames', _U), ('rects', wintypes.BOOL), ('protected', wintypes.BOOL),
                ('x', ctypes.c_long), ('y', ctypes.c_long), ('visible', wintypes.BOOL), ('metadata', _U), ('pointer', _U)]


def _guid(text):
    return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)


def _call(this, number, types, *args, check=True, result=ctypes.c_long):
    """Method `number` of a COM object. An error becomes OSError unless `check` is off."""
    table = ctypes.cast(ctypes.cast(this, _PP)[0], _PP)
    r = ctypes.WINFUNCTYPE(result, _P, *types)(table[number])(this, *args)
    if check and result is ctypes.c_long and r < 0:
        raise Lost(f'method {number}: {r & 0xffffffff:#010x}')
    return r


def _release(this):
    if this:
        _call(this, 2, (), result=ctypes.c_ulong)


def _query(this, text):
    out = _P()
    _call(this, 0, (_P, _PP), _guid(text), ctypes.byref(out))
    return out


class Desktop:
    """The main screen, made small by the graphics card. Used by one thread only."""
    FACTORY, OUTPUT1 = '770aae78-f26f-4dba-a829-253c83d1b387', '00cddea8-939b-4b83-a340-a685226666cc'
    TEXTURE = '6f15aaf2-d208-4e89-9ab4-489535d34f9c'
    QUIET = 0x887A0027                  # DXGI_ERROR_WAIT_TIMEOUT: nothing on the screen has changed
    COPY = (_P, _U, _U, _U, _U, _P, _U, _P)

    def __init__(self):
        self._mine = []                 # everything to release, in the order it was made
        self._chain = self._view = self._small = None
        self._size = self._level = None
        try:
            self._open()
        except BaseException:
            self.close()
            raise

    def _keep(self, this):
        self._mine.append(this)
        return this

    def _open(self):
        # Without this a scaled screen is reported smaller than it is. It holds for this thread alone.
        aware = ctypes.WinDLL('user32').SetThreadDpiAwarenessContext
        aware.argtypes, aware.restype = [_P], _P
        aware(_P(-4))
        factory = _P()
        if ctypes.WinDLL('dxgi').CreateDXGIFactory1(_guid(self.FACTORY), ctypes.byref(factory)) < 0:
            raise Lost('no DXGI')
        self._keep(factory)
        adapter, output = self._main(factory)
        device, context = _P(), _P()
        r = ctypes.WinDLL('d3d11').D3D11CreateDevice(adapter, 0, None, 0x20, None, 0, 7, ctypes.byref(device), None, ctypes.byref(context))
        if r < 0:
            raise Lost(f'no device: {r & 0xffffffff:#010x}')
        self._device, self._context = self._keep(device), self._keep(context)
        self._pictures = _P()
        _call(self._keep(_query(output, self.OUTPUT1)), 22, (_P, _PP), device, ctypes.byref(self._pictures))
        self._keep(self._pictures)

    def _main(self, factory):
        """The card and the output of the main screen: its corner is the zero point of the desktop."""
        for a in range(16):
            adapter = _P()
            if _call(factory, 12, (_U, _PP), a, ctypes.byref(adapter), check=False) < 0:
                break
            self._keep(adapter)
            for o in range(16):
                output, about = _P(), _Output()
                if _call(adapter, 7, (_U, _PP), o, ctypes.byref(output), check=False) < 0:
                    break
                self._keep(output)
                _call(output, 7, (_P,), ctypes.byref(about))
                if about.attached and about.rect.left == 0 == about.rect.top:
                    return adapter, output
        raise Lost('no main screen')

    def _prepare(self, texture):
        """Room for the picture with all its smaller copies, and for the dots the processor may read:
        the small picture on top, below it a place for every area."""
        about = _Texture()
        _call(texture, 10, (_P,), ctypes.byref(about), result=None)
        size = about.width, about.height, about.format
        if self._size == size:
            return
        if self._size:
            raise Lost('another resolution')        # open anew, then everything is made for the new size
        level = 0
        while about.width >> level > DOTS:
            level += 1
        make = (_P, _P, _PP)
        self._chain, self._view, self._small = _P(), _P(), _P()
        _call(self._device, 5, make, ctypes.byref(_Texture(about.width, about.height, 0, 1, about.format, 1, 0, 0, 0x28, 0, 1)), None, ctypes.byref(self._chain))
        self._keep(self._chain)
        _call(self._device, 7, make, self._chain, None, ctypes.byref(self._view))
        self._keep(self._view)
        w, h = max(1, about.width >> level), max(1, about.height >> level)
        _call(self._device, 5, make, ctypes.byref(self._readable(AREA_W, h + AREAS * AREA_H, about.format)), None, ctypes.byref(self._small))
        self._keep(self._small)
        self._size, self._level, self.width, self.height = size, level, w, h

    @staticmethod
    def _readable(width, height, form):
        return _Texture(width, height, 1, 1, form, 1, 0, 3, 0, 0x20000, 0)

    def _cut(self, area):
        """Level of the smaller copy and the dots of it that lie inside `area` (shares of the screen)."""
        return cut(*self._size[:2], area)

    def grab(self, wait_ms, areas=(), again=False):
        """(small picture, [the picture of every area]), each as (width, height, rows of B, G, R, A), or None when nothing
        has changed. `again`: other areas are wanted, so look also if nothing has changed. Raises Lost when it has to be opened anew."""
        about, picture = _Frame(), _P()
        r = _call(self._pictures, 8, (_U, _P, _PP), wait_ms, ctypes.byref(about), ctypes.byref(picture), check=False)
        if r & 0xffffffff == self.QUIET:
            return self._read(areas) if again and self._chain else None
        if r < 0:
            raise Lost(f'no picture: {r & 0xffffffff:#010x}')
        texture = None
        try:
            if not about.presented:     # only the mouse has moved
                return self._read(areas) if again and self._chain else None
            texture = _query(picture, self.TEXTURE)
            self._prepare(texture)
            _call(self._context, 46, self.COPY, self._chain, 0, 0, 0, 0, texture, 0, None, result=None)
            _call(self._context, 54, (_P,), self._view, result=None)
            return self._read(areas)
        finally:
            _release(texture)
            _release(picture)
            _call(self._pictures, 14, (), check=False)

    def _read(self, areas):
        """All dots at once: the processor waits for the card only one time."""
        _call(self._context, 46, self.COPY, self._small, 0, 0, 0, 0, self._chain, self._level, None, result=None)
        parts = [(0, self.width, self.height)]
        for n, area in enumerate(areas[:AREAS]):
            level, left, top, right, bottom = self._cut(area)
            row = self.height + n * AREA_H
            _call(self._context, 46, self.COPY, self._small, 0, 0, row, 0, self._chain, level, ctypes.byref(_Box(left, top, 0, right, bottom, 1)), result=None)
            parts.append((row, right - left, bottom - top))
        with self._mapped(self._small) as m:
            first, *rest = [(w, h, [ctypes.string_at(m.data + (row + y) * m.row, 4 * w) for y in range(h)]) for row, w, h in parts]
        return first, rest

    @contextmanager
    def _mapped(self, texture):
        m = _Mapped()
        _call(self._context, 14, (_P, _U, _U, _U, _P), texture, 0, 1, 0, ctypes.byref(m))
        try:
            yield m
        finally:
            _call(self._context, 15, (_P, _U), texture, 0, result=None)

    def picture(self, width):
        """The whole screen for the window, not wider than `width`: (width, height, bytes in a row, B, G, R, X). None before the first picture."""
        if not self._chain:
            return None
        level = shrunk(self._size[0], width)
        w, h, copy = max(1, self._size[0] >> level), max(1, self._size[1] >> level), _P()
        _call(self._device, 5, (_P, _P, _PP), ctypes.byref(self._readable(w, h, self._size[2])), None, ctypes.byref(copy))
        try:
            _call(self._context, 46, self.COPY, copy, 0, 0, 0, 0, self._chain, level, None, result=None)
            with self._mapped(copy) as m:
                return w, h, m.row, ctypes.string_at(m.data, m.row * h)
        finally:
            _release(copy)

    def close(self):
        self._chain = None
        while self._mine:
            _release(self._mine.pop())


# ---- from the picture to the keys ---------------------------------------------
def shrunk(width, most=WINDOW_W):
    """Level of the largest copy of the picture that is not wider than `most`."""
    level = 0
    while width >> level > most:
        level += 1
    return level


def cut(width, height, area):
    """(level, left, top, right, bottom): the smaller copy of the picture to take `area` from, and its dots there.
    Only dots that lie inside as a whole, so that what is beside a thin bar does not colour it.
    One dot chosen in the window is that very dot of the window's picture."""
    if area[2] - area[0] < POINT and area[3] - area[1] < POINT:
        level = shrunk(width)
        w, h = max(1, width >> level), max(1, height >> level)
        x, y = min(w - 1, int((area[0] + area[2]) / 2 * w)), min(h - 1, int((area[1] + area[3]) / 2 * h))
        return level, x, y, x + 1, y + 1
    x0, y0, x1, y1 = area[0] * width, area[1] * height, area[2] * width, area[3] * height
    a, b, level = x1 - x0, y1 - y0, 0
    while width >> level + 1 and height >> level + 1 and (max(a, b) / 2 ** level > FINE and min(a, b) / 2 ** level >= 2 * THIN
                                                          or a / 2 ** level > AREA_W or b / 2 ** level > AREA_H):
        level += 1
    def side(low, high, whole):
        whole, n = max(1, whole >> level), 2 ** level
        first, last = math.ceil(low / n - .01), math.floor(high / n + .01)
        if last <= first:
            first = int((low + high) / 2 / n)
            last = first + 1
        first = min(max(first, 0), whole - 1)
        return first, min(max(last, first + 1), whole)
    (left, right), (top, bottom) = side(x0, x1, width), side(y0, y1, height)
    return level, left, top, min(right, left + AREA_W), min(bottom, top + AREA_H)


class Plan:
    """Which keys show which areas of the screen. `areas` as from check_areas() in boog75_light."""
    def __init__(self, areas):
        self.rest = areas['rest']           # the other keys show the whole screen, or stay dark
        self.boxes, self.keys, spots = [], [], places()
        for a in areas['list']:
            if a['box'] and a['keys']:
                mine = [spots[k] for k in a['keys']]
                x0, y0, x1, y1 = (f(s[i] for s in mine) for i, f in enumerate((min, min, max, max)))
                w, h = x1 - x0, y1 - y0
                # The area is stretched over its keys, so a bar becomes shorter key by key. Or all of them show its mean colour.
                self.boxes.append(tuple(a['box']))
                self.keys.append([(k, (0, 0, 1, 1) if a['one'] else ((s[0] - x0) / w, (s[1] - y0) / h, (s[2] - x0) / w, (s[3] - y0) / h)) for k, s in zip(a['keys'], mine)])


def places():
    """Left, top, right and bottom of every key as shares of the keyboard."""
    keys = json.loads((Path(__file__).resolve().parent / 'ui/layouts/boog75.json').read_text(encoding='utf-8'))['keys']
    out = [None] * KEYS
    for k in keys:
        x, y, w, h = (float(k[n]) for n in ('x', 'y', 'width', 'height'))
        out[int(k['index'])] = x / WIDE, y / HIGH, (x + w) / WIDE, (y + h) / HIGH
    return out


def bars(width, height, rows, black=10):
    """(rows above and below, columns left and right) of the black frame around a film, None if all is black.
    It is a frame only if both sides have it: a dark sky alone is not."""
    light = [max(r[0::4]) > black or max(r[1::4]) > black or max(r[2::4]) > black for r in rows]
    if not any(light):
        return None
    high = min(light.index(True), light[::-1].index(True), height // 4)
    column = [any(r[4 * x + c] > black for r in rows for c in range(3)) for x in (*range(width // 4), *range(width - 1, width - 1 - width // 4, -1))]
    left, right = column[:width // 4], column[width // 4:]
    return high, min(left.index(True) if True in left else width // 4, right.index(True) if True in right else width // 4)


def averages(width, height, rows, spots, frame=(0, 0)):
    """LED colour of every key: the mean light of its part of the picture inside the frame. 243 numbers 0..255."""
    top, side = frame
    w, h, out = width - 2 * side, height - 2 * top, []
    rows = [r.translate(SQUARE) for r in rows]
    for x0, y0, x1, y1 in spots:
        a, b = side + int(x0 * w), side + max(int(x0 * w) + 1, math.ceil(x1 * w))
        part = rows[top + int(y0 * h):top + max(int(y0 * h) + 1, math.ceil(y1 * h))]
        count = (min(b, width) - a) * len(part)
        out.extend(sum(sum(r[4 * a + c:4 * b:4]) for r in part) / count for c in (2, 1, 0))
    return out


def vivid(colours, share):
    """Stronger colours: a mean of many dots is always paler than the dots. 0 leaves them as they are."""
    k, out = 1 + 2 * share, []
    for i in range(0, len(colours), 3):
        r, g, b = colours[i:i + 3]
        grey = .3 * r + .59 * g + .11 * b
        out.append([min(255, max(0, grey + (v - grey) * k)) for v in (r, g, b)])
    return out


def lifted(level, share):
    """How many times brighter to the eye a scene of brightness `level` (0..1) is shown. A dim one 1 + `share` times,
    from TOP on as it is, and never so that a brighter scene comes out darker than a dimmer one."""
    TOP = .8
    low = min(.4, .9 * TOP / (1 + share))
    if level >= TOP or level <= low:
        return 1 if level >= TOP else 1 + share
    return (low * (1 + share) + (TOP - low * (1 + share)) * (level - low) / (TOP - low)) / level


# ---- the source of the light ---------------------------------------------------
class Screen:
    """Keeps the newest colours. `source` opens the screen, None means that there is none, as in tests."""
    EVERY_S = .06                       # a little faster than the 75 ms of the light
    REST_S = 3.0                        # not asked for so long: let the screen go
    AGAIN_S = (.3, 1, 2, 5)             # tries after the picture was lost
    FRAME_S = 2.0                       # a black frame counts after it stayed so long
    PICTURE_S = 6.0                     # so long the window waits for a whole picture

    def __init__(self, source=None, clock=time.monotonic):
        self.source, self.clock = source, clock
        self.state = 'off'              # off, starting, ok, or none: Windows does not give the picture
        self._lock = threading.Lock()
        self._thread, self._quit = None, threading.Event()
        self._asked = self._drawn = -math.inf
        self._plan = None               # areas of the screen with keys of their own
        self._want = None               # the window waits for a whole picture
        self._seen = None               # the newest colours, then the brightness of the whole screen
        self._now = None                # on the way to them, only for colours()
        self._spots = None
        self._frame, self._next, self._since = (0, 0), (0, 0), -math.inf
        self.resting = False            # the light is asleep, so the screen is not read

    def colours(self, tune, plan=None):
        """81 LED colours for the next frame of the light. Dark until the first picture has come."""
        now, self._plan = self.clock(), plan
        if self.source and not self.resting:
            self._ask(now)
        seen = self._seen
        if seen is None:
            self._now = None
            return [(0, 0, 0)] * KEYS
        if self._now is None or not tune['smooth']:
            self._now = list(seen)
        else:
            step = 1 - math.exp(-max(0, now - self._drawn) / (tune['smooth'] / 100))
            self._now = [a + (b - a) * step for a, b in zip(self._now, seen)]
        self._drawn = now
        *light, level = self._now
        out, up = vivid(light, tune['vivid'] / 100), lifted(level, tune['lift'] / 100) ** 2        # LEDs are linear, the eye is not
        if up > 1:                      # the same for all three colours, else they turn pale
            out = [[v * k for v in c] for c in out for k in (min(up, 255 / max(*c, 1)),)]
        return out

    def picture(self, delay, width=WINDOW_W):
        """The whole main screen after `delay` seconds, see Desktop.picture. None if Windows does not give it."""
        if self.source is None or self._quit.wait(delay):
            return None
        want = self._want = dict(width=width, done=threading.Event(), got=None)
        end = time.monotonic() + self.PICTURE_S
        while not self._quit.is_set() and time.monotonic() < end:
            self._ask(self.clock())
            if want['done'].wait(.1):
                break
        return want['got']

    def close(self):
        self._quit.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(2)

    def _ask(self, now):
        with self._lock:
            self._asked = now
            if self._thread is None and not self._quit.is_set():
                self.state = 'starting'
                self._thread = threading.Thread(target=self._run, name='boog75-screen', daemon=True)
                self._thread.start()

    def _idle(self):
        return self._quit.is_set() or self.clock() - self._asked > self.REST_S

    def _run(self):
        desk, fails, plan = None, 0, None
        while True:
            try:
                if self._idle():
                    if desk:
                        desk.close()
                        desk = None
                    with self._lock:        # a question that came just now is not lost
                        if self._idle():
                            self._thread, self.state, self._seen = None, 'off', None
                            return
                    continue
                if desk is None:
                    desk = self.source()
                wanted = self._plan
                got = desk.grab(100, wanted.boxes if wanted else (), again=wanted is not plan)
                if got:
                    self.take(*got, wanted)
                    fails, plan = 0, wanted
                    if self.state != 'ok':
                        log.info('screen colours: %d x %d dots', *got[0][:2])
                        self.state = 'ok'
                want = self._want
                if want:
                    want['got'] = desk.picture(want['width'])
                    if want['got']:
                        self._want = None
                        want['done'].set()
                self._quit.wait(self.EVERY_S)
            except Exception as e:
                if desk:
                    desk.close()
                    desk = None
                wait = self.AGAIN_S[min(fails, len(self.AGAIN_S) - 1)]
                fails += 1
                if fails == 3:              # a short break is ordinary: another resolution, the lock screen
                    self.state = 'none'
                    log.warning('no colours of the screen: %s', e)
                self._quit.wait(wait)

    def take(self, small, parts=(), plan=None):
        """A new small picture, and those of the areas in `plan`."""
        if self._spots is None:
            self._spots = places()
        now, frame = self.clock(), bars(*small)
        if frame is not None:
            if frame != self._next:
                self._next, self._since = frame, now
            elif now - self._since >= self.FRAME_S:
                self._frame = frame
        seen = averages(*small, self._spots, self._frame)
        level = sum(math.sqrt(max(seen[i:i + 3]) / 255) for i in range(0, 3 * KEYS, 3)) / KEYS
        if plan and plan.boxes:
            if not plan.rest:
                seen = [0.0] * (3 * KEYS)
            for part, keys in zip(parts, plan.keys):
                own = averages(*part, [spot for _, spot in keys])
                for n, (k, _) in enumerate(keys):
                    seen[3 * k:3 * k + 3] = own[3 * n:3 * n + 3]
        self._seen = [*seen, level]
