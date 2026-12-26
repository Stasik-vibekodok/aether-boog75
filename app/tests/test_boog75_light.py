"""Streamed effects: renderer, wire format, session and service. No HID."""
import hashlib, math, os, threading, time, zlib
from types import SimpleNamespace
import pytest
import test_boog75_preview                      # inert hid stub
from test_boog75_preview import ORIGINAL
from test_boog75_v4 import VERSION
import boog75_light as L
from boog75_web import Boog75Api
from drivers.boog75 import Boog75Driver

# More random runs: FUZZ=100:8 takes seeds 100..107.
SEEDS = range(*(lambda a, n: (a, a + n))(*map(int, os.environ.get('FUZZ', '0:4').split(':'))))
WAVE = bytes([1, 2, 9, 1, 0] + [255]*4 + [0]*3 + [255] + [0]*3 + [255]*3 + [0, 255, 0, 255, 0, 255, 255])
def titles(lang):
    """The names of the effects as the window shows them."""
    import re
    text = (L.Path(L.__file__).parent / 'ui/runtime_src/src/components/boog75-light.jsx').read_text(encoding='utf-8')
    def block(name): start = text.index(f'const {name}='); return text[start:text.index(';\n', start)]
    found = re.findall(r"(\w+):\['((?:[^'\\]|\\.)*)','((?:[^'\\]|\\.)*)'\]", ''.join(block(b) for b in ('names', 'reactive', 'stock', 'added')))
    return {k: en if lang == 'en' else ru for k, en, ru in found if k in L.SCENES}


SHARED = bytes(v for c in L.BASE_CODES for v in (c, 0))     # a map with backslash set to Enter: Windows cannot tell the two apart


class R104:
    """Protocol-level stand-in following rgb.c: lease, parts, CRC, refusals."""
    dead_events = 0
    def __init__(self):
        self.opened, self.here = True, True
        self.rx, self.log = [], []
        self.settings, self.r104, self.eligible = bytearray(WAVE), True, True
        self.frame = self.part = None
        self.buf, self.seq, self.mute = bytearray(243), 0, 0
        self.busy = 0                                     # so many frames meet the LEDs being filled after Fn and a light key
        self.table = bytearray(ORIGINAL)
        self.closes = 0
        self.depth, self.depth_mode = [254]*81, 'ok'
    def is_open(self): return self.opened
    def present(self): return self.here
    def close(self): self.opened = False; self.rx = []
    def open(self):
        if not self.here: raise IOError('not found')
        self.opened = True; return {'path': b'x'}
    def fn(self): self.frame = None                       # stock code cancels the lease
    def _seal(self, r): r[63] = 0; r[63] = (0x55-sum(r)) & 255; return bytes(r)
    def write(self, p):
        if not self.here: raise IOError('gone')
        assert len(p) == 65 and p[0] == 0 and sum(p[1:]) % 256 == 0x55
        q = bytes(p[1:]); self.log.append(q); r = bytearray(q)
        if self.mute: self.mute -= 1; return 65
        if q[1] == 2 and q[12] == 0xA4:
            r[3:12] = bytes((8, 0x30, 0, 0x44, 0, 0, 0x11, 8, 1))
            if self.r104:
                for i in range(16, 20): r[i] ^= 255
        elif q[1] == 2: r = bytearray(VERSION[-64:])
        elif q[1] == 0x19: r[3] = 26; r[4:30] = self.settings
        elif q[1] == 0x18: self.settings[:] = q[4:30]
        elif q[1] == 0x71:
            o, n = (q[4]-0x60)*58, q[3]-1; r[5:5+n] = self.table[o:o+n]
        elif q[1] == 0x36:
            assert q[4:11] == b'DW46\0\x51\0'
            if self.depth_mode == 'silent': return 65
            if self.depth_mode == 'busy': r[2] = 0xA2
            else:
                v = [d if d <= 40 else d-213 for d in self.depth]
                r[2] = 0xA1; r[3:7] = q[11:15]; r[62] = v[80]
                r[7:62] = sum((v[2*i] + 43*v[2*i+1]) << 11*i for i in range(40)).to_bytes(55, 'little')
        elif q[1] == 0x60 and q[4] == 0xA7:
            if self._rgb(q): r[2] = 0x31
            else: r = bytearray(64); r[1], r[2] = 0x60, 6
        else: raise AssertionError(q.hex())
        self.rx.append(self._seal(r)); return 65
    def _rgb(self, q):
        i, kind = q[6], q[7]
        fit = self.eligible and self.settings[0] == 1 and self.settings[1] == 2
        if not fit: self.frame = self.part = None         # rgb.c drops the picture at its next turn
        if kind == 0x42: return self.frame is None and self.part is None
        if not fit: return False
        crc, seq = int.from_bytes(q[8:12], 'little'), int.from_bytes(q[12:14], 'little')
        if kind == 0x23 and i >= 5:
            if self.frame is None or seq != self.seq or crc != L.RELEASE_TAG: return False
            if i == 5: self.frame = None; self.closes += 1
            return True
        if kind == 0x25 and self.frame is None: return False
        if i and self.part != i: return False
        if kind == 0x25:
            for j in range(14, 62, 4): self.buf[3*q[j]:3*q[j]+3] = q[j+1:j+4]
            last = q[62] == 1
        else:
            n = 47 if i == 4 else 49; self.buf[49*i:49*i+n] = q[14:14+n]; last = i == 4
        self.part = None if last else i+1
        if last:
            if zlib.crc32(self.buf) != crc: return False
            if self.busy: self.busy -= 1; return False   # and the changes stay in the buffer, as in rgb.c
            self.frame, self.seq = bytes(self.buf), seq
        return True
    def read_soft(self, n, t): return self.rx.pop(0) if self.rx else b''


class Clock:
    now = 100.
    def __call__(self): self.now += .0002; return self.now


@pytest.fixture
def rig(tmp_path):
    dev = R104(); d = Boog75Driver(None, dev)
    d.connect = lambda: dev.open()
    clock = Clock()
    s = L.LightService(d, threading.RLock(), L.Prefs(tmp_path/'e.json'), clock=clock)
    s.start_thread = lambda: None
    s.keys, s._end_watch = SimpleNamespace(start=lambda: True, stop=lambda: None, quiet=lambda: None, held=lambda: []), lambda: None      # real keys are never taken in tests
    return SimpleNamespace(dev=dev, d=d, s=s, clock=clock, f=lambda n: L.render('contour', n, 60))


def test_effects_match_r114_page_exactly():
    h = hashlib.sha256()
    for scene in L.PERIOD:
        for level in L.LEVELS:
            for n in range(L.PERIOD[scene]): h.update(L.render(scene, n, level))
    # Digest produced by running frame103() from Aether-BOOG75-R114.html in Node.
    assert h.hexdigest() == '5291914c929ee97b4f4c6fb2164c5246ef8b15b21084835180608ad2e7f15ab4'


def test_encoder_full_delta_and_limits():
    a, b = bytes(243), bytearray(243)
    assert [q[6:8] for q in L.encode(None, a, 1)] == [bytes((i, 0x23)) for i in range(5)]
    for keys in (1, 12, 13, 48):
        b[:] = bytes(243)
        for i in range(keys): b[3*i] = 9
        out = L.encode(a, bytes(b), 7)
        assert len(out) == (keys+11)//12 and [q[62] for q in out] == [0]*(len(out)-1)+[1]
    b[3*48] = 9
    assert len(L.encode(a, bytes(b), 7)) == 5
    for q in L.encode(None, bytes(b), 65535): L.validate_light(q)


def test_allowlist_blocks_everything_persistent():
    from drivers.boog75 import rgb_packet, packets, keymap_packets
    from boog75_extra import mt_packet
    for p in (rgb_packet(0x18, WAVE), next(packets(0x70, ORIGINAL)), next(keymap_packets(bytes(162))),
              mt_packet(0, 10, 3, 200, 65, 66)):
        with pytest.raises(ValueError): L.validate_light(p[1:])
    for q in (L.probe(), L.identity_query(), L.settings_query(), L.control(5, 1), L.control(6, 1)):
        assert L.validate_light(q) == q


def test_stream_shows_frames_and_returns_light(rig):
    rig.s.set(enabled=True)
    for n in range(100):
        assert rig.s._tick(rig.f(n % 32)) and rig.dev.frame == rig.f(n % 32)
    assert rig.s._tick(rig.f(99 % 32))                     # unchanged: keepalive
    assert rig.dev.log[-1][6:8] == b'\x06\x23'
    assert rig.s.status()['state'] == 'running' and rig.s.brightness == 9
    rig.s.set(enabled=False)
    assert rig.dev.frame is None and rig.dev.closes == 1 and rig.s.state == 'off'
    assert not any(q[1] in (0x18, 0x70, 0x5a, 0x34) for q in rig.dev.log)


def test_window_gets_the_frame_of_the_keyboard(rig):
    assert rig.s.shown() is None
    rig.s.set(enabled=True, scene='comet'); rig.s._place(('comet',)); assert rig.s._tick(rig.f(0))
    number, frame, names = rig.s.shown(); assert frame == rig.dev.frame == rig.f(0) and names == ('comet',)
    sent = len(rig.dev.log); assert rig.s.shown(number, wait=.01)[0] == number and len(rig.dev.log) == sent      # nothing new, nothing sent
    # A waiting window gets the next frame at once, also while a long settings operation holds the gate.
    got = []; t = threading.Thread(target=lambda: got.append(rig.s.shown(number, wait=5))); t.start()
    assert rig.s._tick(rig.f(1)); t.join(2); assert got and got[0][:2] == (number + 1, rig.dev.frame) and rig.dev.frame == rig.f(1)
    rig.dev.fn(); assert not rig.s._tick(rig.f(2)) and rig.s.shown() is None                 # the keyboard shows its own light
    rig.clock.now += 1.1; assert rig.s._tick(rig.f(3)) and rig.s.shown()[1] == rig.dev.frame
    rig.d.read_rgb(); assert rig.s.shown() is None
    rig.clock.now += 1.1; assert rig.s._tick(rig.f(4)); rig.s.set(enabled=False); assert rig.s.shown() is None


def test_settings_command_takes_keyboard_then_effect_resumes(rig):
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))
    start = len(rig.dev.log)
    assert rig.d.read_rgb()['effect'] == 2
    kinds = [(q[1], q[6], q[7]) for q in rig.dev.log[start:]]
    assert kinds[0] == (0x60, 5, 0x23) and kinds[1] == (0x60, 255, 0x42) and kinds[2][0] == 0x19
    assert rig.s.state == 'settings' and not rig.s._tick(rig.f(1))
    rig.clock.now += 1.1
    assert rig.s._tick(rig.f(1)) and rig.dev.frame == rig.f(1)


def test_settings_write_is_blocked_when_release_is_unconfirmed(rig):
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))
    rig.dev.mute = 1000; rig.clock.__class__ = type('Fast', (Clock,), {'__call__': lambda s: setattr(s, 'now', s.now+.3) or s.now})
    with pytest.raises(IOError, match='not written'):
        rig.d._send(next(__import__('drivers.boog75', fromlist=['packets']).packets(0x70, ORIGINAL)))
    assert not any(q[1] == 0x70 for q in rig.dev.log)


def test_fn_gives_one_return_and_growing_pauses(rig):
    rig.s.set(enabled=True); waits = []
    for k in range(5):
        assert rig.s._tick(rig.f(0))
        rig.dev.fn(); before = rig.clock.now
        assert not rig.s._tick(rig.f(1)) and rig.s.state == 'yielded'
        sent = len(rig.dev.log); assert not rig.s._tick(rig.f(2)) and len(rig.dev.log) == sent
        waits.append(round(rig.s._not_before-before)); rig.clock.now = rig.s._not_before+.01
    assert waits == [1, 2, 4, 8, 8] and rig.s.interruptions == 5
    assert rig.s._tick(rig.f(0)); rig.clock.now += 11; assert rig.s._tick(rig.f(1))
    rig.dev.fn(); rig.s._tick(rig.f(2)); assert round(rig.s._not_before-rig.clock.now) == 1


def test_unplug_and_replug(rig):
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))
    rig.dev.here = False
    assert not rig.s._tick(rig.f(1)) and rig.s.state == 'offline'
    for _ in range(20):
        rig.clock.now += 10; assert not rig.s._tick(rig.f(1)) and rig.s.state == 'offline'
    rig.dev.here = True; rig.dev.frame = rig.dev.part = None; rig.clock.now += 10
    assert rig.s._tick(rig.f(0)) and rig.s.state == 'running'


def test_lost_reply_is_not_resent_and_repeated_faults_halt(rig):
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))
    rig.dev.mute = 1; sent = len(rig.dev.log)
    rig.clock.__class__ = type('Fast', (Clock,), {'__call__': lambda s: setattr(s, 'now', s.now+.05) or s.now})
    assert not rig.s._tick(rig.f(1)) and rig.s.state == 'reconnecting'
    assert len(rig.dev.log) == sent+1 and not rig.dev.opened
    rig.dev.mute = 10**6
    for _ in range(6): rig.clock.now += 40; rig.s._tick(rig.f(0))
    assert rig.s.state == 'halted' and rig.s.detail == 'link'
    rig.dev.mute = 0; rig.dev.frame = None; rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))


def test_damaged_reply_is_described_and_retried_once_soon(rig, caplog):
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))
    real = rig.dev.read_soft
    def torn(n, t):
        r = bytearray(real(n, t))
        if r: r[20] ^= 1
        return bytes(r)
    rig.dev.read_soft = torn; sent = len(rig.dev.log); before = rig.clock.now
    assert not rig.s._tick(rig.f(1)) and rig.s.state == 'reconnecting' and len(rig.dev.log) == sent+1
    assert 'invalid reply: length 64' in caplog.text and 'differs at [2, 20, 63]' in caplog.text
    assert round(rig.s._not_before - before) == 1
    # The firmware drops the old picture by itself; the new session starts from scratch.
    rig.dev.read_soft = real; rig.dev.frame = rig.dev.part = None; rig.clock.now = rig.s._not_before + .01
    assert rig.s._tick(rig.f(1)) and rig.s.state == 'running'


def notice(code, value): return bytes((4, code, 1, value)) + bytes(60)


def dimmed(frame, level): return bytes(int(v * level / 9 + .5) for v in frame)


def test_fn_down_and_up_dim_our_light(rig, caplog):
    """25.12.2026, his words: Fn and Down let the white of the maker through; it must simply put our light out."""
    f = lambda n: rig.f(n % 32); caplog.set_level('INFO', 'aether.light'); rig.s.set(enabled=True); assert rig.s._tick(f(0)) and rig.dev.frame == f(0)
    n = 0
    for level in (8, 7, 6, 5, 4, 3, 2, 1, 0, 1, 2, 5, 9):
        n += 1; rig.dev.settings[2] = level; rig.dev.rx = [notice(0x96, level)]
        rig.dev.busy = n % 4                    # the frame that meets the LEDs being filled is declined, up to three times
        assert rig.s._tick(f(n)) and rig.s.state == 'running' and rig.dev.busy == 0 and rig.dev.frame
        n += 1; assert rig.s._tick(f(n)) and rig.dev.frame == dimmed(f(n), level) and rig.s.brightness == level and rig.s._shown[1] == f(n)
        assert any(rig.dev.frame) == bool(level)
        n += 1; assert rig.s._tick(f(n - 1)) and rig.dev.frame == dimmed(f(n - 1), level)               # nothing new: only "keep it"
    assert rig.s.interruptions == rig.s._faults == rig.dev.closes == 0 and 'refused' not in caplog.text


def test_light_starts_dark_when_fn_left_it_at_zero(rig):
    rig.dev.settings[2] = 0; rig.s.set(enabled=True); assert rig.s._tick(rig.f(0)) and rig.s.state == 'running' and rig.s.brightness == 0 and not any(rig.dev.frame)
    for n in range(1, L.VERIFY_EVERY + 2): assert rig.s._tick(rig.f(n % 32)) and not any(rig.dev.frame)
    rig.dev.settings[2] = 3; rig.dev.rx = [notice(0x96, 3)]; rig.s._tick(rig.f(1)); assert rig.s._tick(rig.f(2)) and rig.dev.frame == dimmed(rig.f(2), 3)


@pytest.mark.parametrize('why', ['lease', 'mode', 'off', 'long'])
def test_light_is_given_back_when_fn_really_takes_it(rig, why):
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0)); rig.dev.rx = [notice(0x96, 8)] if why != 'lease' else []
    if why == 'lease': rig.dev.busy = 1                          # no word about a key: once is enough, as before
    if why == 'mode': rig.dev.settings[1] = 3
    if why == 'off': rig.dev.settings[0] = 0
    if why == 'long': rig.dev.busy = 99
    sent = len(rig.dev.log); assert not rig.s._tick(rig.f(1)) and rig.s.session is None and rig.s.state != 'running' and len(rig.dev.log) - sent < 40
    if why in ('mode', 'off'): assert (rig.s.state, rig.s.detail) == ('waiting', 'mode' if why == 'mode' else 'lights_off')


def test_fn_brightness_notice_does_not_stop_the_effect(rig):
    # 22.12.2026, real keyboard: 04 96 01 NN arrived instead of a reply and the light was given up.
    rig.dev.rx = [notice(0x96, 8)]                         # before the start
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))
    was = 9
    for n, waiting in enumerate(([(0x96, 8)], [(0x96, 7), (0x96, 6), (0x96, 5)], [(0x94, 2), (0x95, 6), (0x97, 0)]), 1):
        rig.dev.rx = [notice(*w) for w in waiting]; sent = len(rig.dev.log)
        level = rig.s.session.brightness
        assert rig.s._tick(rig.f(n)) and rig.dev.frame == dimmed(rig.f(n), level)
        assert len(rig.dev.log) == sent + len(L.encode(dimmed(rig.f(n-1), was), dimmed(rig.f(n), level), 1))      # nothing sent twice
        assert rig.s._shown[1] == rig.f(n); was = rig.s.session.brightness                                       # the window shows the picture as it was made
    # Also while the stock settings are checked, and in front of the release.
    rig.s.frames = L.VERIFY_EVERY
    rig.dev.settings[2] = 4; rig.dev.rx = [notice(0x96, 4)]
    assert rig.s._tick(rig.f(4)) and rig.s.brightness == 4 and rig.s.state == 'running'
    rig.dev.rx = [notice(0x96, 3)]; assert rig.d.read_rgb()['effect'] == 2 and rig.dev.closes == 1
    rig.clock.now += 1.1; assert rig.s._tick(rig.f(5)) and rig.s.interruptions == rig.s._faults == 0


@pytest.mark.parametrize('report', [notice(0x93, 1), notice(0x98, 1), notice(0x9E, 0), notice(0x96, 8)[:63], b'\5' + notice(0x96, 8)[1:],
                                    notice(0x96, 8)[:2] + b'\0' + notice(0x96, 8)[3:], notice(0x96, 8)[:63] + b'\1'])
def test_other_unexpected_reports_are_still_errors(rig, report):
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))
    rig.dev.rx = [report]; sent = len(rig.dev.log)
    assert not rig.s._tick(rig.f(1)) and rig.s.state == 'reconnecting' and len(rig.dev.log) == sent + 1


def test_reply_lost_behind_a_notice_ends_as_timeout(rig, caplog):
    rig.s.set(enabled=True); assert rig.s._tick(rig.f(0))
    rig.dev.mute = 1; rig.dev.rx = [notice(0x96, 8)]; sent = len(rig.dev.log); before = rig.clock.now
    rig.clock.__class__ = type('Fast', (Clock,), {'__call__': lambda s: setattr(s, 'now', s.now+.05) or s.now})
    assert not rig.s._tick(rig.f(1)) and rig.s.state == 'reconnecting' and 'link: timeout' in caplog.text
    assert len(rig.dev.log) == sent + 1 and rig.clock.now - before < 1.5
    rig.dev.frame = rig.dev.part = None; rig.clock.now = rig.s._not_before + .1
    assert rig.s._tick(rig.f(1)) and rig.s.state == 'running'


def test_settings_reads_skip_the_notice(rig):
    real = rig.dev.write
    def write(p): rig.dev.rx.append(notice(0x96, 8)); return real(p)
    rig.dev.open(); expected = rig.d.read_rgb(), rig.d.snapshot(); rig.dev.write = write
    assert (rig.d.read_rgb(), rig.d.snapshot()) == expected


def test_pace_is_logged_once_per_session(rig, caplog):
    caplog.set_level('INFO', 'aether.light'); rig.s.set(enabled=True)
    for n in range(2 * rig.s.PACE_FRAMES + 5): assert rig.s._tick(rig.f(n % 32))
    assert caplog.text.count('pace: 400 frames') == 1


@pytest.mark.parametrize('change,state,detail', [
    (dict(r104=False), 'halted', 'firmware'),
    (dict(settings=bytearray(b'\1\1')+WAVE[2:]), 'waiting', 'mode'),
    (dict(settings=bytearray(b'\0\2')+WAVE[2:]), 'waiting', 'lights_off')])
def test_unsuitable_keyboard_gets_no_frames(rig, change, state, detail):
    vars(rig.dev).update(change); rig.s.set(enabled=True)
    assert not rig.s._tick(rig.f(0)) and (rig.s.state, rig.s.detail) == (state, detail)
    assert not any(q[1] == 0x60 for q in rig.dev.log)


def test_write_lock_blocks_effects(rig):
    rig.d._lock_writes('x'); rig.s.set(enabled=True)
    assert not rig.s._tick(rig.f(0)) and rig.s.detail == 'locked' and not rig.dev.log


def test_prefs_roundtrip_and_bad_file(tmp_path):
    p = L.Prefs(tmp_path/'a/e.json'); p.update(scene='tide', level=35, enabled=True)
    assert L.Prefs(p.path).data == dict(enabled=True, scene='tide', extra=[], level=35, lang='ru', sleep=0, speed=4, tune=L.default_tune(),
                                        paint=L.default_paint(), pace=2, mask=L.MASK, gains={}, areas=L.SCREEN, orbits=[47], based=L.FROM_BASE, donors={}, caps=L.CAPS)
    for bad in (dict(level=33), dict(level=True), dict(scene='x'), dict(enabled=1), dict(other=1), dict(speed=0), dict(speed=7), dict(speed=True), dict(speed=4.0), dict(pace=0), dict(pace=5), dict(pace=True)):
        with pytest.raises(ValueError): p.update(**bad)
    for text in ('{', '[]', '{"level":999,"scene":["x"]}'):
        p.path.write_text(text); assert L.Prefs(p.path).data == L.Prefs.DEFAULT
    # A file written by 1.19.0 has no speed. Everything else in it is kept. Its "My colours" was a running rainbow, so now it is "Wave".
    p.path.write_text('{"enabled": true, "scene": "layers", "level": 35, "lang": "en", "sleep": 5}')
    assert L.Prefs(p.path).data == dict(enabled=True, scene='flow', extra=[], level=35, lang='en', sleep=5, speed=4, tune=L.default_tune(),
                                        paint=L.default_paint(), pace=2, mask=L.MASK, gains={}, areas=L.SCREEN, orbits=[47], based=L.FROM_BASE, donors={}, caps=L.CAPS)


def test_real_thread_with_api_and_parallel_reads(tmp_path, monkeypatch):
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path)
    monkeypatch.setattr('drivers.boog75.Path.home', lambda: tmp_path)
    monkeypatch.setattr(L.LightService, 'SETTLE_S', .05)
    dev = R104(); d = Boog75Driver(None, dev); d.connect = lambda: dev.open()
    a = Boog75Api(d)
    assert a.light_set({'enabled': True, 'scene': 'comet'})['ok']
    def until(ok):
        end = time.time()+5
        while not ok():
            assert time.time() < end, a.light_status(); time.sleep(.01)
    for _ in range(6):
        until(lambda: a.light_status()['light']['state'] == 'running')
        assert len(a.read()['keys']) == 81
    until(lambda: dev.frame is not None)
    assert a.light_status()['light']['interruptions'] == 0
    assert a.light_set({'scene': 'orbit', 'level': 100})['light']['scene'] == 'orbit'
    assert not a.light_set({'lang': 'ru'})['ok'] and not a.light_set({'level': 3})['ok']
    assert len(a.light_preview('contour', 60)['frames']) == 32
    a._shutdown()
    assert dev.frame is None and not dev.opened and not a._light._thread.is_alive()
    assert L.Prefs(tmp_path/'effects.json').data['enabled'] is True      # resumes next start


def test_disconnect_button_stops_effects(tmp_path, monkeypatch):
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path)
    dev = R104(); d = Boog75Driver(None, dev); d.connect = lambda: dev.open()
    a = Boog75Api(d); a._light.start_thread = lambda: None
    a.light_set({'enabled': True}); assert a._light._tick(L.render('contour', 0, 60))
    assert a.disconnect()['ok'] and dev.frame is None and not a._light.prefs.data['enabled']
    on = lambda: a._light.prefs.data['enabled']; d.read_make_break = lambda: []; a._distances.start = lambda: None
    a.disconnect(); assert not on() and a.read()['ok'] and on() and a._light._tick(L.render('contour', 0, 60)) and dev.frame       # “Connect / Read” brings them back
    a.light_set({'enabled': False}); a.disconnect(); assert a.read()['ok'] and not on()            # but not when the person switched them off
    a.light_set({'enabled': True}); a.disconnect(); a.light_set({'enabled': False}); a.read(); assert not on()
    a.light_set({'enabled': True}); a.disconnect(); a._shutdown(); assert L.Prefs(tmp_path/'effects.json').data['enabled'] is True      # nor after a restart


def test_tray_menu_and_close_behaviour(rig, monkeypatch):
    monkeypatch.setenv('PYSTRAY_BACKEND', 'dummy')
    pystray = pytest.importorskip('pystray')
    import boog75_tray as T
    calls = []
    t = T.Tray(rig.s, lambda: calls.append('exit'))
    t.window = SimpleNamespace(**{n: (lambda n=n: calls.append(n)) for n in ('show', 'hide', 'restore', 'destroy')})
    items = [i for i in t.menu(pystray).items if i is not pystray.Menu.SEPARATOR]
    autostart = ['Запускать вместе с Windows'] if T.os.name == 'nt' else []
    # The light is changed in the window only (the owner, 25.12.2026).
    assert [i.text for i in items] == ['Открыть Aether', *autostart, 'Выход'] and not any(i.submenu for i in items)
    assert t.on_closing() is True                      # no icon yet: closing quits
    t.available = True
    assert t.on_closing() is False and calls == ['hide']
    assert t.show(); assert calls == ['hide', 'show']
    t.on_minimized(); t.show(); assert calls[-1] == 'restore'
    rig.s.prefs.update(lang='en'); assert items[0].text == 'Open Aether' and items[-1].text == 'Exit' and t.state_text() == 'Effects are off'
    assert set(T.TEXT['ru']) == set(T.TEXT['en']) and set(T.STATE['ru']) == set(T.STATE['en'])
    t.exit(); t.exit(); assert calls.count('exit') == 1 and calls[-1] == 'destroy' and t.on_closing() is True


def test_start_with_windows_is_the_same_in_the_window_and_in_the_tray(monkeypatch):
    # The menu of the icon is made ready beforehand: without a refresh it showed the old mark, and a click did the opposite (26.12.2026).
    import boog75_tray as T
    from boog75_web import Boog75Api
    now, drawn = [False], []
    def put(on): now[0] = on; return T.get_autostart()
    monkeypatch.setattr(T, 'get_autostart', lambda: dict(supported=True, enabled=now[0])); monkeypatch.setattr(T, 'set_autostart', put)
    api = Boog75Api.__new__(Boog75Api); service = SimpleNamespace(prefs=SimpleNamespace(data={'lang': 'en'}), on_change=None)
    service.status = lambda: dict(lang='en', asleep=False, state='off'); service._notify = lambda: service.on_change and service.on_change(); api._light = service
    t = T.Tray(service, lambda: None); t.icon = SimpleNamespace(title='', update_menu=lambda: drawn.append(now[0])); service.on_change = t.refresh
    r = api.light_autostart(True); assert r['ok'] and r['light']['autostart']['enabled'] is True and drawn == [True]
    t._toggle_autostart(); assert drawn == [True, False] and api.light_status()['light']['autostart']['enabled'] is False
    api.light_autostart(False); assert drawn[-1] is False and t.icon.title.endswith('Effects are off')


def raw_key(make, flags=0, device=7, kind=1):
    import struct
    return struct.pack('<IIQQHHHHII', kind, 40, device, 0, make, flags, 0, 0, 0, 0)


def test_key_events_only_from_this_keyboard_and_once_per_press():
    import boog75_keys as K
    got = []; w = K.KeyWatch(got.append); w._name = lambda h: {7: '\\\\?\\HID#VID_36B5&PID_2F8F&MI_00#8'}.get(h, '\\\\?\\HID#VID_046D&PID_C33F')
    # Every key except Fn has its own code.
    assert sorted(w.index.values()) == [i for i in range(81) if i != 77]
    for event in (raw_key(0x11), raw_key(0x11), raw_key(0x11, 1), raw_key(0x11)): w.feed(K.parse(event))
    assert got == [32, 32]                                             # W, the repeat is dropped
    w.feed(K.parse(raw_key(0x48, 2))); assert got[-1] == 71            # Up is an extended key
    for event in (raw_key(0x1E, device=8), raw_key(0x1E, kind=0), raw_key(0x1D, 4), raw_key(0xFF), raw_key(0x48), raw_key(0x2A, 2), b'', raw_key(0x1E)[:39]):
        w.feed(K.parse(event))
    assert got[3:] == [K.OTHER + 0x68]                                 # not extended it is 8 of the number pad, which has no key here


def test_releases_are_reported_once():
    import boog75_keys as K
    got = []; w = K.KeyWatch(lambda k: got.append((k, 1)), on_release=lambda k: got.append((k, 0))); w._name = lambda h: 'VID_36B5&PID_2F8F'
    for event in (raw_key(0x11, 1), raw_key(0x11), raw_key(0x11), raw_key(0x11, 1), raw_key(0x11, 1), raw_key(0x7E), raw_key(0x7E, 1)): w.feed(K.parse(event))
    assert got == [(32, 1), (32, 0)]


def test_quiet_time_counts_only_this_keyboard():
    import boog75_keys as K
    now = [10.]; w = K.KeyWatch(lambda i: None, clock=lambda: now[0]); w._name = lambda h: 'VID_36B5&PID_2F8F' if h == 7 else 'other'
    assert w.quiet() is None; w.ok = True                              # not listening yet
    now[0] = 30.; assert w.quiet() == 20; w.feed(K.parse(raw_key(0x11, device=8))); assert w.quiet() == 20
    w.feed(K.parse(raw_key(0x11))); now[0] = 80.; assert w.quiet() == 0        # held in a game
    now[0] = 100.; assert w.quiet() == 70                              # release lost behind the lock screen
    w.feed(K.parse(raw_key(0x11, 1))); now[0] = 103.; assert w.quiet() == 3
    w.feed(K.parse(raw_key(0x7E))); assert w.quiet() == 0              # a key without a light counts too


def test_light_sleeps_while_only_the_mouse_is_used(rig, monkeypatch, caplog):
    caplog.set_level('INFO'); monkeypatch.setattr(L, 'idle_seconds', lambda: 0.)       # the mouse never rests
    quiet = [0.]; rig.s.keys = SimpleNamespace(quiet=lambda: quiet[0])
    rig.s.set(enabled=True, sleep=.25); assert L.Prefs(rig.s.prefs.path).data['sleep'] == .25; rig.clock.now += 99      # long after the change in the window
    def last(seconds): quiet[0] = seconds; return [rig.s._picture('contour', 0)[0] for _ in range(30)][-1]
    assert any(last(15.9)) and not any(last(16.)) and any(last(0.))       # 16 s since 2.0.13: the keyboard counts its 14 s up to 15.3
    assert [r.message for r in caplog.records if r.message.startswith('light ')] == ['light asleep', 'light awake']
    quiet[0] = None; assert rig.s.idle() == 0. and any(last(None))     # no key events: Windows decides
    for bad in (True, .5, '1', 2):
        with pytest.raises(ValueError): rig.s.set(sleep=bad)


def test_listener_starts_and_stops_on_windows():
    import boog75_keys as K
    got = []; w = K.KeyWatch(got.append, device='NO SUCH DEVICE')      # real keys are never taken in tests
    for _ in range(2):
        assert w.start() == (K.os.name == 'nt'); t = w._thread
        w.stop(); assert w._thread is None and not w.ok and (t is None or not t.is_alive())
    assert not got


@pytest.mark.parametrize('scene', L.REACTIVE)
def test_reactive_scene_follows_presses_within_the_usb_limit(rig, scene):
    usual = L.default_paint()[scene]; rig.s.set(enabled=True, scene=scene, level=100, paint={scene: usual if scene in L.FIXED else dict(usual, own=False)})
    def step(n=0):
        f, _ = rig.s._picture(scene, n); sent = len(rig.dev.log); rig.s.frames = 1
        assert rig.s._tick(f) and rig.dev.frame == f and len(rig.dev.log) - sent <= 5; return f
    def lit(f, key): return max(f[3*key:3*key+3])
    assert rig.s._tick(rig.s._picture(scene, 0)[0])                                    # start, with its checks
    rest = step(); assert (max(rest) <= 31) and (scene in ('reveal', 'trail')) == any(rest)
    rig.s._pressed(32); f = step(); assert lit(f, 32) >= 240 and lit(f, 80) <= 31      # W at once, far corner not
    if scene == 'heatmap': rig.s._mix.painters[scene].warm = [min(v, .01) for v in rig.s._mix.painters[scene].warm]          # it cools for half a minute
    later = [step() for _ in range(18)]
    assert any(lit(g, 80) > 40 for g in later) == (scene in ('ripple', 'splash')) and later[-1] == rest
    for n in range(60): rig.s._pressed(n); step(n)                                     # very fast typing
    if scene == 'heatmap': rig.s._mix.painters[scene].warm = [0.] * 81
    else: assert len(rig.s._mix.painters[scene].waves) <= L.Reactive.LIMIT
    for _ in range(18): step()
    rig.s._pressed(5); rig.clock.now += 1; assert step() == rest and not rig.s._presses      # pressed during a pause


def test_wide_keys_shine_along_their_whole_length():
    art = L.LayerArt()
    def lit(scene, key, steps):
        r = L.Reactive(scene, art); r.press(key); shown = []
        for n in range(steps): f = r.frame(n, 100); shown.append({i: max(f[3*i:3*i+3]) for i in range(81)})
        return shown
    space, letter = lit('flash', 75, 2), lit('flash', 64, 2)
    # The owner, 1.21.0: "the space bar only lights B".
    assert {i for i, v in space[0].items() if v} == {61, 62, 63, 64, 65, 66, 67, 74, 75, 76}
    assert set(range(48, 55)) <= {i for i, v in space[1].items() if v}                   # then the row above
    assert space[0][64] > 2 * letter[0][63] > 0 and space[1][50] < space[1][64]
    # An ordinary key looks as before: only the keys around it, no second ring.
    assert {i for i, v in letter[0].items() if v} == {i for i, v in letter[1].items() if v} == {50, 51, 63, 64, 65, 75}
    def glow(shown): return sorted(shown.values())[-2]                                    # brightest neighbour
    for key in (28, 57, 59): assert glow(letter[0]) < glow(lit('flash', key, 1)[0]) < glow(space[0])
    # The owner, 1.21.1: backslash must reach as far as the other big keys.
    slash = lit('flash', 43, 2); assert {i for i, v in slash[0].items() if v} == {28, 29, 42, 43, 44, 57, 58}
    assert {27, 41} <= {i for i, v in slash[1].items() if v} and glow(slash[0]) == glow(lit('flash', 57, 1)[0])
    # The ring leaves the space bar as one front: X and M are reached together.
    first = lit('ripple', 75, 1)[0]; assert first[62] == first[65] > 0
    near = lit('reveal', 75, 1)[0]; assert min(near[i] for i in range(62, 67)) > 120


def test_light_starts_at_the_remapped_key(rig):
    rig.s.set(level=100)
    # Before the first reading of the map every key stands for itself, backslash and Enter too.
    assert all(L.sources(i) == [i] for i in range(81))
    def press(key):
        rig.s._mix = L.Mix(); rig.s._pressed(key); f, _ = rig.s._picture('flash', 0)
        return {i for i in range(81) if max(f[3*i:3*i+3]) >= 250}, {tuple(w[2]) for w in rig.s._mix.painters['flash'].waves}
    assert press(57)[0] == {57} and press(43)[0] == {43}
    # Backslash set to Enter: Windows reports Enter for both, so both keys shine.
    assert [i for i in range(81) if L.PLAIN_CODES[i] != L.BASE_CODES[i]] == [13, 43] and (L.PLAIN_CODES[13], L.PLAIN_CODES[43]) == (0x7c, 0xdc)       # F13 and backslash, as in firmware V30
    two = bytearray(v for c in L.PLAIN_CODES for v in (c, 0)); two[2*40] = 0x7c; assert L.sources(13, bytes(two)) == [13, 40]      # P set to F13 too
    raw = bytearray(SHARED); rig.d.keymap_seen = SHARED
    assert L.sources(57, SHARED) == [43, 57] and L.sources(43, SHARED) == [43] and all(L.sources(i, SHARED) == [i] for i in range(81) if i != 57)
    lit, colours = press(57); assert lit == {43, 57} and len(colours) == 1
    raw[2*57] = 0xDC; rig.d.keymap_seen = bytes(raw)                    # swapped: now each press is certain
    assert press(57)[0] == {43} and press(43)[0] == {57}
    raw[2*32:2*32+2] = b'\xda\0'; rig.d.keymap_seen = bytes(raw); assert press(32)[0] == {32}    # DKS on W
    # The driver keeps every map it reads. Nothing is asked for the sake of light.
    rig.d._read_command = lambda cmd, payload, length, seq: bytes([seq]) + bytes(raw)[(seq-0x30)*58:(seq-0x30)*58+length-1]
    rig.d.keymap_seen = None; rig.d.read_keymap(); assert rig.d.keymap_seen == bytes(raw)
    # Asleep, the wave starts at both possible keys.
    rig.d.keymap_seen = SHARED; idle = [300.]; rig.s.idle = lambda: idle[0]; rig.s.set(scene='solid', sleep=5); rig.clock.now += 999
    for _ in range(30): rig.s._picture('solid', 0)
    idle[0] = 0.; rig.s._pressed(57); rig.s._picture('solid', 0); g = rig.s._glow.keys; assert g[43] == g[57] == max(g) > 0 == g[0]


def asks(rig): return sum(q[1] == 0x36 for q in rig.dev.log)


def test_depth_request_and_reply():
    import random
    rng = random.Random(1); dev = R104(); s = L.LightSession(SimpleNamespace(dev=dev))
    for _ in range(200):
        dev.depth = [rng.choice((254, 255, rng.randint(0, 40))) for _ in range(81)]; assert s.depth() == dev.depth
    q = dev.log[-1]; assert L.validate_light(q) == q
    for i, v in ((3, 1), (7, 0x47), (9, 0x52), (20, 1)):
        bad = bytearray(q); bad[i] = v
        with pytest.raises(ValueError): L.validate_light(L.seal(bad))
    dev.depth_mode = 'busy'; assert s.depth() is None
    r = bytearray(L.depth_query(5)); r[2] = 0xA1; r[3:7] = (6).to_bytes(4, 'little')
    with pytest.raises(L.LightError): L.depths(5, L.seal(r))                 # a reply to another request
    r[3:7] = (5).to_bytes(4, 'little'); r[62] = 43
    with pytest.raises(L.LightError): L.depths(5, L.seal(r))


def test_pressure_light_grows_and_shrinks_with_depth(rig):
    rig.s.set(enabled=True, scene='pressure', level=100, paint=own('pressure', '#ffffff'))
    def step(**keys):
        rig.dev.depth = [254]*81
        for k, v in keys.items(): rig.dev.depth[int(k[1:])] = v
        rig.s._feel('pressure'); f, _ = rig.s._picture('pressure', 0); rig.s.frames = 1; assert rig.s._tick(f); return f[::3]
    step(); assert not asks(rig)                                             # no question before the session is there
    rest = step(); assert asks(rig) == 1 and set(rest) == {31}
    assert step(k47=1) == rest                                               # noise at the top of the travel
    seen = [step(k47=v) for v in (4, 10, 20, 30, 40)]
    lit = [sum(v > 31 for v in f) for f in seen]; assert lit == sorted(lit) and lit[0] < 8 and lit[-1] > 25
    at = [f[47] for f in seen]; assert at == sorted(at) and len(set(at)) == 5 and at[-1] == 255
    assert all(x <= y for a, b in zip(seen, seen[1:]) for x, y in zip(a, b))
    half = [step(k47=20) for _ in range(5)][-1]; assert half == seen[2]       # follows the finger back up
    step(k47=40); gone = [step() for _ in range(5)]; assert 180 < gone[0][47] < 255 and gone[-1] == rest
    f = step(k43=34, k77=34); assert f[43] == f[77] == 255 and f[0] == 31     # backslash alone and Fn have their own light
    for _ in range(6): step()
    rig.dev.depth_mode = 'busy'; assert step(k5=40) == rest; rig.dev.depth_mode = 'ok'; assert step(k5=40)[5] == 255
    for _ in range(6): step()
    # A tap between two samples is known from Windows only: a full flash at once, then a quick fade.
    rig.s._pressed(32); rig.s._released(32); shown = [step()[32] for _ in range(4)]
    assert shown[0] == 255 and shown == sorted(shown, reverse=True) and shown[2] < 70 and shown[3] == 31
    # A slow press that Windows reports early follows the finger, without a jump.
    rig.s._pressed(47); assert step(k47=4)[47] == seen[0][47] and step(k47=10)[47] == seen[1][47]
    rig.clock.now += .3; rig.s._released(47); assert step(k47=4)[47] < seen[1][47]
    for _ in range(6): step()
    rig.d.keymap_seen = SHARED; rig.s._pressed(57); f = step(k57=20); rig.s._released(57); g = step(); assert f[57] > 120 and f[43] < f[57] and g[57] == 255 > g[43]     # the sample decides: Enter, not backslash
    for _ in range(6): step()
    sent = asks(rig); rig.s._feel('solid'); rig.s._feel('reveal'); assert asks(rig) == sent      # other effects never ask


def test_pressure_wakes_the_light_from_the_real_key(rig):
    rig.s.set(enabled=True, scene='pressure', level=100, sleep=.25); idle = [0.]; rig.s.idle = lambda: idle[0]; rig.clock.now += 99
    def step(**keys):
        rig.dev.depth = [254]*81
        for k, v in keys.items(): rig.dev.depth[int(k[1:])] = v
        rig.s._feel('pressure'); f, _ = rig.s._picture('pressure', 0); rig.s.frames = 1; assert rig.s._tick(f); return f
    step(); idle[0] = 99.
    for _ in range(30): f = step(k5=3)                                       # a finger resting on a key does not keep it awake
    assert not any(f) and rig.s.status()['asleep']
    for _ in range(3): step(k77=40)                                          # Fn, which Windows never sees
    assert rig.s._glow.keys[77] > rig.s._glow.keys[70] > 0 and not rig.s.status()['asleep']
    for _ in range(30): f = step()
    assert min(rig.s._glow.keys) == 1
    rig.clock.now += 20
    for _ in range(30): step()
    assert rig.s.status()['asleep']


def tapping(rate, new=True, seconds=6, down=.012, hold=.04, up=.02, late=.0):
    """Taps at a steady rate, sampled like the keyboard. Returns the light of the key per frame."""
    p, key, out, told = L.Pressure(), 32, [], 0
    taps = [.2 + n / rate for n in range(int(rate * seconds))]; events = []
    for t in taps: events += [(t + down / 2, True, [key]), (t + down + hold + up / 2, False, [key])]
    for n in range(int((seconds + .5) / L.FRAME_S)):
        now, depth = n * L.FRAME_S + late, 254
        for t in taps:
            x = now - t
            if 0 < x < down + hold + up: depth = round(38 * min(1, x / down, (down + hold + up - x) / up)) or 254
        row = [254] * 81; row[key] = depth; batch = [e for e in events[told:] if e[0] <= now]; told += len(batch)
        p.feel(row, batch if new else ()); out.append(p.levels[key])
    return out


def flashes(shown):
    """Separate flashes the eye can count: bright after nearly dark."""
    count, dark = 0, True
    for v in shown:
        if dark and v > .85: count, dark = count + 1, False
        elif v < .3: dark = True
    return count


def test_every_fast_tap_is_a_separate_flash():
    for rate in (2, 3, 4, 5, 6):
        for late in (0, .02, .04, .06): assert abs(flashes(tapping(rate, late=late)) - 6 * rate) <= 1, (rate, late)
    # Faster than the frames can show (one flash needs two of them) it keeps blinking, never steady.
    for rate in (8, 10, 12, 14):
        for late in (0, .02, .04, .06): assert flashes(tapping(rate, late=late)) >= 6 * 4.5, (rate, late)
    # Holding still shows a steady light.
    held = tapping(.5, seconds=2, hold=1.5); assert min(held[5:20]) == 1


def test_missed_depth_reply_does_not_interrupt_the_light(rig, caplog):
    """Real keyboard, 22.12.2026: twice in two minutes there was no reply, and the light was lost for 2 s."""
    rig.s.set(enabled=True, scene='pressure', level=100); f, _ = rig.s._picture('pressure', 0); assert rig.s._tick(f)
    rig.dev.depth[47] = 30; rig.s._feel('pressure'); good = rig.s._depths
    rig.dev.depth_mode = 'silent'; before = rig.clock.now; rig.s._feel('pressure')
    assert rig.clock.now - before < .06 and rig.s._depths == good and rig.s.state == 'running' and rig.s._tick(f)
    # The reply may still come, in front of the next one or of a picture reply.
    late = bytearray(rig.dev.log[-2] if rig.dev.log[-2][1] == 0x36 else L.depth_query(1)); late[2] = 0xA1; late[3:7] = b'abcd'; late = L.seal(late)
    rig.dev.depth_mode = 'ok'; rig.dev.depth[47] = 12; rig.dev.rx = [late]; rig.s._feel('pressure'); assert rig.s._depths[47] == 12
    rig.dev.rx = [late]; assert rig.s._tick(rig.f(3)) and rig.s.interruptions == rig.s._faults == 0 and 'link' not in caplog.text


def test_effect_goes_on_without_depth(rig, caplog):
    rig.s.set(enabled=True, scene='pressure', level=100); f, _ = rig.s._picture('pressure', 0); assert rig.s._tick(f)
    rig.dev.depth_mode = 'silent'
    for k in range(rig.s.DEPTH_MISSES): assert rig.s.status()['depth']; rig.s._feel('pressure'); assert rig.s._tick(f)
    assert not rig.s.status()['depth'] and caplog.text.count('key depth is unavailable') == 1
    sent = asks(rig); rig.s._feel('pressure'); assert asks(rig) == sent == rig.s.DEPTH_MISSES and rig.s.state == 'running'
    rig.s._pressed(32); g, _ = rig.s._picture('pressure', 0); assert max(g[96:99]) > 200                 # on the press, not on the release
    rig.dev.depth_mode = 'ok'; rig.s.set(scene='pressure'); rig.s._feel('pressure'); assert rig.s.status()['depth'] and rig.s._depths == [254]*81
    # A damaged reply is still a link error.
    real = rig.dev.read_soft; rig.dev.read_soft = lambda n, t: bytes(64); rig.s._feel('pressure'); assert rig.s.state == 'reconnecting'
    rig.dev.read_soft = real; rig.dev.rx = []; rig.dev.frame = rig.dev.part = None; rig.clock.now = rig.s._not_before + .1; assert rig.s._tick(f)
    # Settings take the keyboard as before, and nothing is asked meanwhile.
    rig.d.read_rgb(); sent = asks(rig); rig.s._feel('pressure'); assert asks(rig) == sent and rig.s._depths is None


def test_pressure_picture_in_the_window():
    for paint in ({}, own('pressure', '#ffffff')):
        for speed, p in L.SPECTRUM.items():
            art = L.LayerArt(speed, paint); demo = L.depth_demo('pressure', art, 60)
            assert len(demo) == (80 if paint else p) and len(set(demo)) > 20
    demo = L.depth_demo('trigger', art, 100); seen = [f[96:99] for f in demo[:25]]
    turns = [a for a, b in zip(seen, [b''] + seen) if a != b and max(a) == 255]; assert turns == [b'\0\xff\0', b'\xff\0\0'] * 3 and not any(demo[-1])
    for scene in ('heat', 'surge'):
        demo = L.depth_demo(scene, art, 60); assert len(demo) == 80 and len(set(demo)) > 20 and sum(demo[-1]) <= 1.2 * sum(demo[0])


def depth_step(rig, scene):
    def step(**keys):
        rig.dev.depth = [254]*81
        for k, v in keys.items(): rig.dev.depth[int(k[1:])] = v
        rig.s._feel(scene); f, period = rig.s._picture(scene, 0); rig.s.frames = 1; sent = len(rig.dev.log)
        assert period == 1 and rig.s._tick(f) and rig.dev.frame == f
        assert sum(q[1] == 0x60 for q in rig.dev.log[sent:]) <= 5 or sent < 20       # one full frame at most
        return [tuple(f[i:i+3]) for i in range(0, 243, 3)]
    return step


def test_colour_follows_depth_from_blue_to_red(rig):
    rig.s.set(enabled=True, scene='heat', level=100); step = depth_step(rig, 'heat')
    step(); sent = asks(rig); rest = step(); assert asks(rig) == sent + 1       # one question per frame
    assert len(set(rest)) == 1 and rest[0][2] > 25 and rest[0][0] == 0
    seen = [step(k47=v)[47] for v in (6, 12, 18, 24, 30, 34, 40)]
    heat = [L.RAINBOW.index(min(L.RAINBOW, key=lambda c: sum(abs(v*v/255 - w * 255 / max(s)) for v, w in zip(c, s)))) for s in seen]
    assert heat == sorted(heat, reverse=True) and heat[0] > 24 and heat[-1] == 0 and seen[-1] == (255, 0, 0)
    f = step(k47=40); order = sorted(range(81), key=L.distances(47).__getitem__); assert f[order[1]] != f[47] and f[order[1]][1] > 0 and f[order[-1]] == rest[0]
    for _ in range(6): f = step()
    assert f == rest and rig.dev.log[-1][6:8] == b'\x06\x23'                     # at rest only the keepalive goes out
    rig.s._pressed(32); rig.s._released(32); assert step()[32] == (255, 0, 0)    # a tap between two samples


def test_wave_is_as_strong_as_the_press(rig):
    rig.s.set(enabled=True, scene='surge', level=100); step = depth_step(rig, 'surge')
    dark = [(0, 0, 0)] * 81; step(); assert step() == dark
    def press(*depths):
        lit, peak = set(), 0
        for d in (*depths, *[254] * 25):
            f = step(k32=d); lit |= {i for i in range(81) if max(f[i]) >= 10}       # visible
        assert f == dark and not rig.s._mix.painters['surge'].waves
        return len(lit)
    size = [press(d // 2, d, d) for d in (8, 14, 22, 30, 40)]
    assert size == sorted(size) and len(set(size)) >= 4 and size[0] < 25 and size[-1] == 81
    assert press(3, 4, 5, 4, 3) <= 1                                            # a finger resting on the key: no wave
    p = rig.s._mix.painters['surge']
    def waves(*depths):
        before = [p.sent[32]]; n = 0
        for d in depths:
            step(k32=d)
            if p.sent[32] != before[-1]: n += 1; before.append(p.sent[32])
        for _ in range(20): step()
        return n
    assert waves(5, 10, 20, 30, 40, 40, 40, 40, 30, 20, 10) == 1                # one press, one wave, held or not
    assert waves(20, 20, 20, 40, 40) == 2                                       # pushed deeper later
    assert waves(40, 40, 25, 25, 40, 40) == 2                                   # half released and pressed again
    f = step(k77=40); assert any(f[77]) and not any(f[0])                        # Fn, which Windows never sees


def test_rapid_trigger_shows_what_the_keyboard_decided(rig):
    rig.s.set(enabled=True, scene='trigger', level=100); step = depth_step(rig, 'trigger')
    dark, green, red = (0, 0, 0), (0, 255, 0), (255, 0, 0); on, off = rig.s._pressed, rig.s._released
    assert step() == [dark] * 81; sent = asks(rig); step(); assert asks(rig) == sent + 1
    assert step(k32=9)[32] == dark                                              # not on yet: depth alone lights nothing
    on(32); f = step(k32=30); assert f[32] == green and f.count(dark) == 80
    for _ in range(20): assert step(k32=30)[32] == green                        # held
    for _ in range(2):                                                          # Rapid Trigger without letting go
        off(32); assert step(k32=26)[32] == red
        for _ in range(20): assert step(k32=26)[32] == red
        on(32); assert step(k32=30)[32] == green
    off(32); f = [step()[32] for _ in range(9)]; assert f[0] == red and f == sorted(f, reverse=True) and f[-1] == dark
    on(32); off(32); assert [step()[32] for _ in range(2)] == [green, red]       # a tap inside one frame
    for _ in range(9): step()
    on(32); step(k32=30); off(32); on(32); assert [step(k32=30)[32] for _ in range(3)] == [red, green, green]
    for _ in range(5): off(32); on(32)
    off(32); assert step(k32=20)[32] == red == step(k32=20)[32]                 # too fast to show: the last state at once
    # A release that never came, or came during a pause for settings.
    on(32); step(k32=30); step(k32=30); assert [step()[32] for _ in range(3)][-1] == dark
    on(32); step(k32=30); off(32); rig.clock.now += 5; assert step(k32=20)[32] == red
    for _ in range(9): step()
    # Enter and backslash type the same: depth tells them apart, also when both are held.
    rig.d.keymap_seen = SHARED; on(57); f = step(k43=20); assert f[43] == green and f[57] == dark
    rig.s._mix.painters['trigger'].feel([30 if k in (43, 57) else 254 for k in range(81)], [(0, True, [43, 57])]); assert rig.s._mix.painters['trigger'].on[57] and rig.s._mix.painters['trigger'].on[43]
    rig.s._mix.painters['trigger'].feel([{43: 30, 57: 12}.get(k, 254) for k in range(81)], [(0, False, [43, 57])]); assert rig.s._mix.painters['trigger'].on[57] is False and rig.s._mix.painters['trigger'].on[43]
    # Without depth: on and off still work, red just fades.
    p = L.Trigger(); p.feel(None, [(0, True, [32])])
    for _ in range(50): p.feel(None)
    assert p.on[32]; p.feel(None, [(0, False, [32])]); assert p.on[32] is False
    for _ in range(9): p.feel(None)
    assert p.on[32] is None


def test_press_colour_is_random_or_chosen(rig):
    for scene in ('flash', 'ripple', 'surge'):
        rig.s.set(enabled=True, scene=scene, level=100, paint=own(scene, '#ff8000', on=False)); seen = set()
        def shown(key):
            rig.s._depths = None; rig.s._pressed(key); f, _ = rig.s._picture(scene, 0)
            for _ in range(30): rig.s._picture(scene, 0)
            return tuple(f[3*key:3*key+3])
        assert len({shown(k) for k in (0, 20, 40, 60)}) == 4                    # every press another colour
        rig.s.set(paint=own(scene, '#ff8000')); assert rig.s.status()['paint'] == [dict(scene=scene, fixed=False, own=True, colours=['#ff8000'])]
        seen = {shown(k) for k in (0, 20, 40, 60)}
        assert len(seen) == 1; r, g, b = seen.pop(); assert r > 140 and abs(g / r - .25) < .03 and b == 0        # as on screen: half is a quarter for LEDs
        demo = (L.depth_demo if scene in L.DEPTH else L.reactive_demo)(scene, L.LayerArt(paint=own(scene, '#00ff00')), 100)
        assert any(map(any, demo)) and not any(any(f[0::3]) or any(f[2::3]) for f in demo)


def own(scene, *colours, on=True): return {scene: dict(own=on, colours=list(colours))}


def test_own_colours_are_checked_kept_and_taken_over(tmp_path):
    p = L.Prefs(tmp_path / 'e.json'); p.update(paint=own('comet', '#FF8000')); p.update(paint=own('wave', '#ff0000', '#000000', on=False))
    d = L.Prefs(p.path).data['paint']; assert d == {**L.default_paint(), **own('comet', '#ff8000'), **own('wave', '#ff0000', '#000000', on=False)}      # only the named ones change
    for bad in ({}, None, [], {'x': d['comet']}, {'comet': None}, own('comet'), own('comet', 'red'), own('comet', '#fff'), own('comet', None), own('comet', '#ff0000', '#ff0000'),
                own('wave', '#ff0000'), own('solid', '#ff0000', on=False), {'comet': dict(own=1, colours=['#ff0000'])}, {'comet': dict(colours=['#ff0000'])}):
        with pytest.raises(ValueError): p.update(paint=bad)
    assert L.Prefs(p.path).data['paint'] == d and set(d) == set(L.PAINT) == set(L.SCENES) - {'ambient'}      # the screen has its own colours
    # Until 1.29.0 one colour served all effects that had a choice.
    for random in (True, False):
        p.path.write_text(__import__('json').dumps(dict(scene='flash', random=random, tint='#FF8000'))); d = L.Prefs(p.path).data['paint']
        assert all(d[k] == dict(own=not random, colours=['#ff8000']) for k in ('flash', 'ripple', 'surge')) and all(d[k] == dict(own=True, colours=['#ff8000']) for k in L.stock.COLOURED)
        assert all(d[k] == v for k, v in L.default_paint().items() if k not in ('flash', 'ripple', 'surge', *L.stock.COLOURED))
    for tint in (5, 'x', None, []): p.path.write_text(__import__('json').dumps(dict(tint=tint))); assert L.Prefs(p.path).data == L.Prefs.DEFAULT


@pytest.mark.parametrize('scene', L.PAINT)
def test_every_effect_has_own_colours(rig, scene):
    """Two pure colours: nothing else is seen, both appear, and the light reaches full brightness."""
    two = len(L.PAINT[scene]) == 2; paint = own(scene, *['#0000ff', '#ff0000'][:1 + two])
    rig.s.set(enabled=True, scene=scene, level=100, sleep=0, **(dict(tune=dict(fireworks=dict(random=False))) if scene == 'fireworks' else {})); art = rig.s._own_art()
    second = dict(heatmap=150, heat=100, aurora=200, lava=85, water=85, matrix=200, embers=85).get(scene, 238)                    # one of the two is meant to be dimmer
    def seen(**more):
        rig.s.set(**more); rig.s._mix = L.Mix(); rig.s._presses.clear(); rig.s._place((scene,)); out = []
        for n in range(min(240, L.turn(scene, rig.s._own_art())) + (80 if scene == 'mixing' else 40)):       # the second lamp needs a second press
            t = n % 40
            rig.dev.depth = [254] * 81
            if scene in L.DEPTH and t < 20: rig.dev.depth[47] = min(40, 4 * t) or 254
            if t == 8 or scene == 'heatmap' and t % 4 == 0: rig.s._pressed(47)
            if t == 20: rig.s._released(47)
            rig.s._feel(scene); f, _ = rig.s._picture(scene, n); rig.s.frames = 1; sent = len(rig.dev.log); assert rig.s._tick(f)
            assert n == 0 or sum(q[1] == 0x60 for q in rig.dev.log[sent:]) <= 5
            out.append(f)
        return out
    usual = seen(paint={scene: dict(own=scene in L.FIXED, colours=L.default_paint()[scene]['colours'])}); mine = seen(paint=paint)
    top = [max(max(f[c::3]) for f in mine) for c in range(3)]
    assert top[1] == 0 and top[2] >= (238 if scene in ('aurora', 'lava') else second) and (top[0] >= (second if scene in ('aurora', 'lava') else 238) if two else top[0] == 0) and usual != mine, top      # heat at rest is dim
    if scene not in L.FIXED: assert seen(paint=own(scene, *paint[scene]['colours'], on=False)) == usual      # and back
    a = L.LayerArt(paint=paint, tune=dict(fireworks=dict(random=False)))
    assert (len(L.mix_demo([scene], a, 60)) >= 40) and all(not any(f[1::3]) for f in L.mix_demo([scene], a, 60))
    dark = L.LayerArt(paint=own(scene, *['#000000'] * len(L.PAINT[scene])))
    for names in ([scene], [k for k in L.ORDER if k == scene or k == 'heat']): assert all(len(f) == 243 for f in L.mix_demo(names, dark, 10))      # black is allowed


def test_own_colours_with_speed_and_mix(rig):
    step = mixed(rig, 'solid', 'comet', paint={**own('solid', '#0000ff'), **own('comet', '#800000')})
    for _ in range(7): f, at = step()
    assert any(c[0] == 64 and c[2] <= 1 for c in f) and (0, 0, 255) in f               # a dark comet still covers the board below its head
    assert [p['scene'] for p in rig.s.status()['paint']] == ['solid', 'comet']
    # One own colour instead of the rainbow, and back.
    rig.s.set(scene='reveal', paint=own('reveal', '#0000ff')); assert rig.s._period('reveal') == 1 and not rig.s.status()['rainbow']
    rig.s.set(paint=own('reveal', '#0000ff', on=False)); assert rig.s._period('reveal') == L.SPECTRUM[4] and rig.s.status()['rainbow']
    # A key held while the colours change shows the new ones at once.
    step = mixed(rig, 'trigger', 'heat'); rig.s._pressed(47); f, _ = step(k47=40); assert f[47] == (0, 255, 0)
    rig.s.set(paint={**own('trigger', '#0000ff', '#ffffff'), **own('heat', '#000000', '#ff0000')}); f, _ = step(k47=40); assert f[47] == (0, 0, 255) and f[48][0] > 100 and f[0] == (0, 0, 0)
    rig.s._released(47); assert step(k47=20)[0][47] == (255, 255, 255)


def test_depth_screen_without_an_effect(rig):
    rig.dev.depth[47], rig.dev.depth[3] = 23, 255
    got = rig.s.watch_depth(); assert got[47] == 23 and got[3] == got[0] == 0 and rig.dev.frame is None
    n = asks(rig); rig.s.watch_depth(); assert asks(rig) == n                   # not faster than one per frame
    rig.dev.depth[47] = 40; rig.clock.now += .08; assert rig.s.watch_depth()[47] == 40 and asks(rig) == n + 1
    assert {q[1] for q in rig.dev.log} == {2, 0x36}                             # identity and depth, nothing else
    rig.dev.depth_mode = 'silent'; rig.clock.now += .08; assert rig.s.watch_depth()[47] == 40       # one missed reply keeps the sample
    kinds = []                                                                  # an old number is never shown as the present one
    for _ in range(rig.s.DEPTH_MISSES):
        rig.clock.now += .08
        try: assert rig.s.watch_depth()[47] == 40; kinds.append('')
        except L.LightError as e: kinds.append(e.kind)
    assert kinds[:3] == [''] * 3 and kinds[-1] == 'depth' and set(kinds[7:-2]) == {'stale'}, kinds
    rig.dev.depth_mode = 'ok'; rig.clock.now += .08; assert rig.s.watch_depth()[47] == 40
    rig.dev.here = False; rig.clock.now += .08
    with pytest.raises(OSError): rig.s.watch_depth()
    n = len(rig.dev.log)
    with pytest.raises(OSError): rig.s.watch_depth()                            # the reason stays, the port is left alone
    assert len(rig.dev.log) == n
    rig.dev.here = True; rig.clock.now += 1.2; assert rig.s.watch_depth()[47] == 40
    # Another firmware is told apart before any depth request.
    rig.d.disconnect(); rig.dev.r104 = False; n = asks(rig); rig.clock.now += 1.2
    with pytest.raises(L.LightError) as e: rig.s.watch_depth()
    assert e.value.kind == 'firmware' and asks(rig) == n


def test_depth_screen_while_the_effect_is_refused(rig, caplog):
    """Owner, 22.12.2026: the light was refused all the time and a held Enter showed 0 for a moment."""
    caplog.set_level('INFO'); rig.s.set(enabled=True, scene='trigger', level=100); rig.dev.depth[57] = 28
    f, _ = rig.s._picture('trigger', 0); rig.s._begin = lambda frame: (_ for _ in ()).throw(L.Refused('first frame'))
    for _ in range(60):
        rig.clock.now += .03; assert rig.s.watch_depth()[57] == 28
        rig.s._feel('trigger'); rig.s._tick(f); assert rig.s.watch_depth()[57] == 28
    assert rig.s.state == 'yielded' and caplog.text.count('refused: first frame') == 1       # the reason, once
    rig.clock.now += 2; rig.s._feel('trigger'); assert rig.s._depths is None                  # the screen was closed


def test_depth_screen_survives_a_damaged_reply(rig, caplog):
    caplog.set_level('INFO'); rig.dev.depth[57] = 28; assert rig.s.watch_depth()[57] == 28
    real = rig.dev.read_soft
    def bad(n, t): rig.dev.rx = []; return bytes(64)
    for _ in range(rig.s.DEPTH_BAD - 1):
        rig.dev.read_soft = bad; rig.clock.now += .08; assert rig.s.watch_depth()[57] == 28
    rig.dev.read_soft = real; n = asks(rig); rig.clock.now += .08; assert rig.s.watch_depth()[57] == 28
    assert rig.dev.opened and asks(rig) == n + 1 and 'invalid reply' in caplog.text
    # Again and again: the link is doubtful, it is opened anew, and the log says why.
    rig.dev.read_soft = bad
    with pytest.raises(OSError):
        for _ in range(rig.s.DEPTH_BAD): rig.clock.now += .08; rig.s.watch_depth()
    assert not rig.dev.opened and 'depth screen: link' in caplog.text
    rig.dev.read_soft = real; rig.clock.now += 1.2; assert rig.s.watch_depth()[57] == 28


def test_depth_screen_next_to_an_effect(rig):
    rig.s.set(enabled=True, scene='tide', level=100); f, _ = rig.s._picture('tide', 0); assert rig.s._tick(f)
    rig.dev.depth[47] = 23; rig.s._feel('tide'); assert not asks(rig)
    rig.s.watch_depth(); assert not asks(rig)                                   # the effect thread asks, not the window
    rig.s._feel('tide'); assert asks(rig) == 1 and rig.s.watch_depth()[47] == 23 and rig.s._tick(f) and rig.dev.frame == f
    rig.clock.now += 1.2; rig.s._feel('tide'); assert asks(rig) == 1            # the screen was closed


def test_depth_screen_shows_what_the_keyboard_decided(rig):
    """Owner, 22.12.2026: 0.1 mm set, the key acts at 2 mm. The screen must tell the two apart."""
    s = rig.s
    def read(**depth):
        for k, v in depth.items(): rig.dev.depth[int(k[1:])] = v
        rig.clock.now += .08; s.watch_depth(); return s.watch_acts()
    v = read(); assert v == dict(on=[], last=None, keys=True)
    assert read(k32=12)['on'] == []                                             # moves, has not acted
    read(k32=18); s._pressed(32); v = read(k32=21)
    assert v['on'] == [32] and v['last'] == dict(key=32, n=1, low=18, high=21)
    s._released(32); v = read(k32=10); assert v['on'] == [] and v['last']['n'] == 1       # the last press stays readable
    read(k32=254); s._pressed(32); s._released(32); v = read()                  # a tap between two readings
    assert v['last'] == dict(key=32, n=2, low=None, high=None)
    s._pressed(32); s._released(32); v = read(k32=9); assert v['last']['high'] is None       # it was on the way up already
    read(k32=254); read(); rig.d.keymap_seen = SHARED; s._pressed(57); v = read(k43=3); assert v['last']['key'] == 43 and v['on'] == [43]      # both type Enter: depth tells which
    read(k43=254); read(); assert read()['on'] == []                            # its release was missed
    # The press comes while the request is on its way: the next reading is the one after it.
    real = s._reader.depth
    def slow(): s._pressed(47); return real()
    s._reader.depth = slow; v = read(k47=5); assert v['last']['n'] == 4
    s._reader.depth = real; v = read(k47=8); assert v['last'] == dict(key=47, n=5, low=0, high=8)
    rig.clock.now += 1.2; assert read()['last'] is None                         # opened again: nothing old


def test_depth_screen_shows_presses_next_to_an_effect(rig):
    rig.s.set(enabled=True, scene='tide', level=100); f, _ = rig.s._picture('tide', 0); assert rig.s._tick(f)
    rig.s.watch_depth(); rig.s._feel('tide'); n = asks(rig); rig.s._pressed(47); rig.dev.depth[47] = 2; rig.clock.now += .07; rig.s._feel('tide')
    rig.s.watch_depth(); assert asks(rig) == n + 1 and rig.s.watch_acts()['last'] == dict(key=47, n=1, low=0, high=2)


@pytest.mark.parametrize('light', [True, False])
def test_a_press_is_looked_at_at_once(rig, light):
    """Owner, 26.12.2026: "too fast to tell the depth". A reading right after the press, and one of the next two is left out for it."""
    s, dev = rig.s, rig.dev; s.set(enabled=light, scene='tide', level=100); f, _ = s._picture('tide', 0); assert not light or s._tick(f)
    def turn(depth):                                                            # one frame, or one question of the window
        dev.depth[47] = depth; rig.clock.now += .08; s.watch_depth(); s._feel('tide') if light else None; return asks(rig)
    def last(): return {k: v for k, v in s.watch_acts()['last'].items() if k != 'n'}
    turn(254); n = turn(254); assert not s._hit.is_set(); s._pressed(47); assert s._hit.is_set()
    dev.depth[47] = 3; s._look_now(); assert asks(rig) == n + 1 and last() == dict(key=47, low=0, high=3) and not s._hit.is_set()
    s._look_now(); assert asks(rig) == n + 1                                    # one ahead at most
    assert turn(40) == n + 2 and s.watch_depth()[47] == 40                      # the next one is made, it finds how deep the key went
    assert turn(40) == n + 2 and s.watch_depth()[47] == 40 and turn(40) == n + 3        # the second is left out, then as usual
    # Rapid Trigger again on the way down from a depth it had before: only the end is known.
    s._released(47); turn(20); s._pressed(47); dev.depth[47] = 18; s._look_now(); assert last() == dict(key=47, low=None, high=18)
    turn(18); turn(18)
    # Let go before the answer: nothing is claimed.
    s._released(47); turn(254); s._pressed(47); s._released(47); dev.depth[47] = 9; s._look_now(); assert last() == dict(key=47, low=None, high=None)
    turn(254); turn(254)
    # However fast the presses come: never more readings than frames, but for one.
    import random; r = random.Random(3); start = asks(rig)
    for k in range(1, 200):
        for _ in range(r.choice((0, 0, 1, 2, 3))): s._pressed(r.randrange(81)); s._look_now()
        assert turn(254) <= start + k + 1
    # The screen is closed: a press asks nothing.
    rig.clock.now += 2; n = asks(rig); s._hit.clear(); s._pressed(47); assert not s._hit.is_set() and asks(rig) == n


def test_the_watcher_of_the_screen_reads_at_a_press(rig):
    s = rig.s; del s._end_watch; s.keys = SimpleNamespace(start=lambda: True, stop=lambda: None, quiet=lambda: None); s.WATCH_S = 5; s.watch_depth(); n = asks(rig); rig.dev.depth[47] = 2; s._pressed(47); end = time.time() + 3
    while not s.watch_acts()['last'] and time.time() < end: time.sleep(.005)
    assert s.watch_acts()['last'] == dict(key=47, n=1, low=0, high=2) and asks(rig) == n + 1; rig.clock.now += 9; s._ender and s._ender.join(3)


def test_the_time_of_a_press_is_exact():
    s = object.__new__(L.LightService)
    for clock, exact in ((time.monotonic, time.perf_counter), (rig, rig)):
        L.LightService.__init__(s, SimpleNamespace(), threading.RLock(), prefs=SimpleNamespace(), clock=clock); assert s.exact is exact      # monotonic() goes in steps of 15.6 ms here


def test_keys_are_heard_only_while_someone_needs_them(rig):
    s = rig.s; log = []; s.keys = SimpleNamespace(start=lambda: log.append('start') or True, stop=lambda: log.append('stop'), quiet=lambda: None)
    del s._end_watch; s.clock = time.monotonic; s.WATCH_S = .3
    s.watch_depth(); assert log == ['start']; s._pressed(47)
    s._listen(True); assert not s._presses and s._wanted == {'effect', 'screen'}        # not a press for the effect
    s._listen(False); assert 'stop' not in log                                  # the screen still listens
    s._ender.join(3); assert s._ender is None and log[-1] == 'stop' and not s._wanted
    s.keys.start = lambda: False; s.watch_depth(); assert s.watch_acts()['keys'] is False and s._keys_ok
    s.shutdown(); assert not s._wanted
    s.watch_depth(); assert not s._wanted                                       # nothing starts after the end


def test_every_tap_starts_exactly_one_wave():
    for rate in (1, 2, 3, 4, 5, 6):
        for hold in (.02, .04, .07, .1, .14, .3):
            if hold + .032 > .7 / rate: continue
            for late in (0, .02, .04, .06):
                for lag in (0, .012):                                           # Windows may tell a little later
                    p, told, count = L.Surge(), 0, 0
                    taps = [.2 + n / rate for n in range(5 * rate)]; events = []
                    for t in taps: events += [(t + .006 + lag, True, [32]), (t + .012 + hold + .01 + lag, False, [32])]
                    for n in range(int(6 / L.FRAME_S)):
                        now, depth = n * L.FRAME_S + late, 254
                        for t in taps:
                            x = now - t
                            if 0 < x < .032 + hold: depth = round(38 * min(1, x / .012, (.032 + hold - x) / .02)) or 254
                        row = [254] * 81; row[32] = depth; batch = [e for e in events[told:] if e[0] <= now]; told += len(batch)
                        p.feel(row, batch); count += p.sent[32] == p.n; p.picture(None, 0, 100)
                    assert count == len(taps), (rate, hold, late, lag, count)
    p = L.Surge(); p.feel(None, [(0., True, [43, 57])]); assert p.sent[43] == p.sent[57] == 1      # without depth: on the press
    p.feel(None, [(.05, False, [43, 57])]); assert p.sent[43] == 1


def tapped(scene, rate, hold=.07, taps=9, paint=None, depth=True, key=47, lag=0, tune=None):
    """Colour of the light beside the key and of the key itself for every tap, as the keyboard and Windows tell them."""
    m, art, told, out = L.Mix(), L.LayerArt(paint=paint, tune=tune), 0, [[] for _ in range(taps)]
    at = [.2 + n / rate for n in range(taps)]
    events = sorted([(t + .006 + lag, True, [key]) for t in at] + [(t + .022 + hold + lag, False, [key]) for t in at])
    for n in range(int((at[-1] + .4) / L.FRAME_S)):
        now, row = n * L.FRAME_S, [254] * 81; batch = [e for e in events[told:] if e[0] <= now]; told += len(batch)
        for t in at:
            if 0 < now - t < .032 + hold: row[key] = round(38 * min(1, (now - t) / .012, (.032 + hold - now + t) / .02)) or 254
        f = cells(m.draw((scene,), art, {scene: 0}, 100, row if depth else None, batch)[0])
        begun = sum(e[1] for e in events[:told])
        if begun: out[begun - 1].append(f[key])
    return m.painters[scene], out


def test_quick_taps_on_one_key_take_turns_of_colour():
    """"I press a key many times and only orange comes" (Rainbow splash). Wave by strength and Colour mixing did the same on quick taps."""
    def hue(c): top = max(c); return tuple(round(4 * v / top) for v in c)
    for rate in (1.5, 3, 4, 5, 6):
        for depth in (True, False):
            for lag in (0, .012):
                for scene in ('splash', 'surge', 'mixing'):
                    p, film = tapped(scene, rate, depth=depth, lag=lag)
                    assert p.count == 9, (scene, rate, depth, lag, p.count)                  # one press, one step of colour
                    seen = [hue(max(f, key=max)) for f in film]
                    assert all(a != b for a, b in zip(seen, seen[1:])) and len(set(seen)) >= (3 if scene == 'mixing' else 5), (scene, rate, depth, lag, seen)
    # No white where two rings of the rainbow meet: the newer one lies above.
    for rate in (4, 6, 8): assert all(min(c) < .45 * max(c) for f in tapped('splash', rate)[1] for c in f if max(c) > 60), rate
    # An own colour stays, two own colours take turns.
    for scene in ('splash', 'surge'): assert {hue(c) for f in tapped(scene, 6, paint=own(scene, '#ff0000'))[1] for c in f if max(c) > 40} == {(4, 0, 0)}
    seen = [hue(max(f, key=max)) for f in tapped('mixing', 6, paint=own('mixing', '#ff0000', '#0000ff'))[1]]; assert seen == [(4, 0, 0), (0, 0, 4)] * 4 + [(4, 0, 0)]


def test_one_press_keeps_its_colour():
    for painter in (L.Surge, L.Mixing):
        for told in (0, 2, 5, None):                                        # when Windows tells, None for Fn that it never tells about
            p = painter(); art = tuned_art()
            for n, d in enumerate((2, 5, 9, 14, 20, 26, 33, 38, 38, 37, 38, 36, 38, 38, 30, 20, 9, 254)):
                p.feel([d if k == 47 else 254 for k in range(81)], [(n * .075, True, [47])] if n == told else [(n * .075, False, [47])] if n == 14 and told is not None else []); p.picture(art, 0, 100)
            assert p.count == 1, (painter, told, p.count)                   # a slow press with a trembling finger
            for d in (12, 30, 38, 38): p.feel([d if k == 47 else 254 for k in range(81)]); p.picture(art, 0, 100)
            assert p.count == 2, (painter, told, p.count)
            for d in (24, 38, 38): p.feel([d if k == 47 else 254 for k in range(81)]); p.picture(art, 0, 100)      # half released and pressed again
            assert p.count == 3, (painter, told, p.count)
        # Rapid Trigger: too small a movement for the depth, but Windows tells.
        p = painter(); at = 0
        for pressed in (True, False, True, False, True):
            p.feel([38 if k == 47 else 254 for k in range(81)], [(at, pressed, [47])]); p.picture(tuned_art(), 0, 100); at += .3
        assert p.count == 3, (painter, p.count)
        # Another key does not change this one.
        p = painter()
        for n in range(6): p.feel([38 if k == 47 or k == 50 and n % 2 else 254 for k in range(81)]); p.picture(tuned_art(), 0, 100)
        assert (p.lamp if painter is L.Mixing else p.colours)[47] == (0 if painter is L.Mixing else L.press_colour(0))


def test_the_colour_may_be_changed_while_a_ring_runs():
    m, usual, mine = L.Mix(), tuned_art(), L.LayerArt(paint=own('splash', '#00ff00'))
    for n, art in enumerate((usual, usual, mine, mine, usual, usual)): assert any(m.draw(('splash',), art, {'splash': 0}, 100, None, [(n, True, [47])] if n in (0, 3) else [])[0])


def test_reveal_shows_own_colours_and_follows_speed(rig):
    rig.s.set(scene='reveal', level=100, speed=6); art = rig.s._own_art()
    rig.s._pressed(47); f, period = rig.s._picture('reveal', 3)
    assert period == 40 and f[141:144] == art.frame(3, 100)[141:144]
    for speed, p in L.SPECTRUM.items():
        rig.s.set(speed=speed); assert rig.s._period('reveal') == p == rig.s._picture('reveal', p-1)[1]
    for scene in L.REACTIVE:
        demo = L.reactive_demo(scene, art, 60); assert len(demo) == (40 if scene == 'reveal' else 64) and len(set(demo)) > 20


def test_keys_are_watched_only_while_needed(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path); caplog.set_level('DEBUG')
    dev = R104(); d = Boog75Driver(None, dev); d.connect = lambda: dev.open(); a = Boog75Api(d); s = a._light
    on = []; s.keys = SimpleNamespace(start=lambda: on.append(1) or works[0], stop=lambda: on.clear(), quiet=lambda: 0.); works = [True]
    def until(ok):
        end = time.time()+5
        while not ok(): assert time.time() < end, a.light_status(); time.sleep(.01)
    a.light_set({'enabled': True, 'scene': 'comet'}); until(lambda: dev.frame); assert not on
    a.light_set({'scene': 'flash'}); until(lambda: on); until(lambda: dev.frame and not any(dev.frame))
    s._pressed(32); until(lambda: any(dev.frame[96:99])); assert a.light_status()['light']['keys']
    works[0] = False; until(lambda: not a.light_status()['light']['keys'])
    a.light_set({'scene': 'tide'}); until(lambda: not on); assert a.light_status()['light']['keys']
    a.light_set({'scene': 'ripple'}); until(lambda: on); a.light_set({'enabled': False}); until(lambda: not on)
    # Sleep needs the time of the last press, whatever the effect.
    a.light_set({'enabled': True, 'scene': 'tide'}); time.sleep(.2); assert not on
    a.light_set({'sleep': 5}); until(lambda: on); a.light_set({'sleep': 0}); until(lambda: not on)
    a.light_set({'scene': 'flash'}); until(lambda: on); a._shutdown(); assert not on
    assert 'press' not in caplog.text.lower()                          # keys never reach the log


def oklab(screen):
    """Visible colour of an LED, for comparing how large a step looks."""
    r, g, b = ((v / 255) ** 2 for v in screen)
    l, m, s = (x ** (1/3) for x in (.4122214708*r + .5363325363*g + .0514459929*b, .2119034982*r + .6806995451*g + .1073969566*b,
                                    .0883024619*r + .2817188376*g + .6299787005*b))
    return (.2104542553*l + .7936177850*m - .0040720468*s, 1.9779984951*l - 2.4285922050*m + .4505937099*s,
            .0259040371*l + .7827717662*m - .8086757660*s)


def test_rainbow_speed_changes_colour_step_not_usb_traffic(rig):
    assert round(L.SPECTRUM[L.SPEED] * L.FRAME_S, 1) == 6 and round(L.SPECTRUM[1] * L.FRAME_S, 1) == 16.2
    for speed, period in L.SPECTRUM.items():
        art = L.LayerArt(speed); shown = [art.screen(n) for n in range(period)]
        # The colour moves on every frame, and the turn closes with an ordinary step.
        assert all(shown[n] != shown[(n+1) % period] for n in range(period))
        jumps = [100 * math.dist(oklab(x), oklab(y)) for n in range(period) for x, y in zip(shown[n], shown[(n+1) % period])]
        # 8 and 12 looked jerky to the owner. The colours are the same at every speed.
        assert max(jumps) < 6.5
        # As bright as the LEDs go: one channel stays near full power everywhere.
        assert min(max(c) for f in shown for c in f) >= 245
        rig.s.set(enabled=True, scene='reveal', level=60, speed=speed, tune=dict(reveal=dict(base=100))); assert rig.s._tick(rig.s._picture('reveal', 0)[0])
        sent = len(rig.dev.log)
        for n in range(1, 41):
            f, p = rig.s._picture('reveal', n); assert p == period and rig.s._tick(f) and rig.dev.frame == f
        assert sum(q[1] == 0x60 for q in rig.dev.log[sent:]) <= 40*5   # never more than one full frame per step


def test_rainbow_keeps_its_colour_when_speed_changes(rig):
    for old in L.SPECTRUM.values():
        for new in L.SPECTRUM.values():
            for n in range(old):
                m = rig.s._same_colour(n, old, new)
                assert 0 <= m < new and (m == n if old == new else abs(m/new - n/old) <= 1/new)
    rig.s.set(scene='reveal', speed=6); assert rig.s._period('reveal') == 40 == rig.s._picture('reveal', 0)[1]
    st = rig.s.status(); assert st['speed'] == 6 and st['turn'] == 3 and st['rainbow']


def test_a_still_picture_is_keepalive_only(rig):
    rig.s.set(enabled=True, scene='solid', level=100, paint=own('solid', '#12ab9f'))
    f, period = rig.s._picture('solid', 0); assert period == 1 and rig.s._tick(f) and rig.dev.frame == f == bytes(int(v*v/255+.5) for v in (0x12, 0xab, 0x9f)) * 81
    sent = len(rig.dev.log); assert rig.s._tick(rig.s._picture('solid', 0)[0])
    assert [q[6:8] for q in rig.dev.log[sent:]] == [b'\x06\x23']


def test_sleep_fades_out_and_wakes_evenly_without_a_known_key(rig):
    rig.s.set(enabled=True, sleep=5); idle = [0.]; rig.s.idle = lambda: idle[0]; rig.clock.now += 999
    def step(n):
        f, _ = rig.s._picture('contour', n % 32); assert rig.s._tick(f); return sum(f)
    full = step(0); idle[0] = 299.; assert step(0) == full
    idle[0] = 300.; seen = [step(0) for _ in range(28)]
    assert seen == sorted(seen, reverse=True) and 0 < seen[13] < full and seen[-1] == 0
    st = rig.s.status(); assert st['asleep'] and st['state'] == 'running' and not any(rig.dev.frame)
    idle[0] = 0.; woke = [step(0) for _ in range(16)]
    assert woke == sorted(woke) and 0 < woke[0] < woke[7] < full and woke[-1] == full and not rig.s.status()['asleep']
    idle[0] = 9999.; rig.s.set(sleep=0); assert step(0) == full
    with pytest.raises(ValueError): rig.s.set(sleep=2)


def test_light_wakes_as_a_slow_wave_from_the_pressed_key(rig):
    idle = [0.]; rig.s.idle = lambda: idle[0]
    rig.s.set(enabled=True, scene='solid', level=100, sleep=5, paint=own('solid', '#ffffff')); rig.clock.now += 999
    def step(scene='solid'):
        f, _ = rig.s._picture(scene, 0); rig.s.frames = 1; sent = len(rig.dev.log)
        assert rig.s._tick(f) and rig.dev.frame == f and len(rig.dev.log) - sent <= 5; return f[::3]
    assert rig.s._tick(rig.s._picture('solid', 0)[0])
    def sleep(steps=30):
        idle[0] = 300.
        for _ in range(steps): f = step()
        return f
    rig.s._pressed(5); step()                                          # awake: a press changes nothing
    for key, frames in ((0, 28), (64, 20), (80, 28)):
        assert not any(sleep()); idle[0] = 0.; rig.s._pressed(key); seen = [step() for _ in range(frames)]
        far = L.distances(key); order = sorted(range(81), key=far.__getitem__)
        assert 0 < seen[0][key] < 40 and not seen[0][order[-1]]        # gently, and only around the key
        for f in seen: assert [f[i] for i in order] == sorted(f, reverse=True)       # nearer is never darker
        for a, b in zip(seen, seen[1:]): assert all(x <= y for x, y in zip(a, b)) and max(y - x for x, y in zip(a, b)) < 70
        assert seen[6][key] == 255 and min(seen[9]) < 255 and min(seen[-1]) == 255
    # A second key starts its own wave. A press in the middle of the fade never darkens anything.
    sleep(); idle[0] = 0.; rig.s._pressed(0); step(); rig.s._pressed(80); f = step(); assert f[0] and f[80] and not f[64]
    for _ in range(30): step()
    part = sleep(10); idle[0] = 0.; rig.s._pressed(0); f = step(); assert all(a <= b for a, b in zip(part, f)) and f[80] == part[80]
    # The press may arrive just after the idle time was read.
    sleep(); rig.s._pressed(40); assert step()[40] and rig.s._glow.waves
    # Flash and ripple are already local: their first press is not dimmed.
    for scene in ('flash', 'ripple'):
        sleep(); idle[0] = 0.; rig.s._pressed(32); f, _ = rig.s._picture(scene, 0); assert max(f[96:99]) >= 240 and not any(f[240:])


def test_press_after_a_missed_release_is_seen():
    # Win+L: the lock screen takes the release of L.
    import boog75_keys as K
    now = [10.]; got = []; w = K.KeyWatch(got.append, clock=lambda: now[0]); w._name = lambda h: 'VID_36B5&PID_2F8F'
    down = K.parse(raw_key(0x26)); w.feed(down)
    for _ in range(100): now[0] += .05; w.feed(down)                       # held: only repeats
    now[0] += 1.; w.feed(down); assert len(got) == 1                       # the longest repeat delay of Windows
    now[0] += 20.; w.feed(down); assert len(got) == 2


def test_depth_screen_identifies_every_new_connection(rig):
    rig.s.watch_depth(); known = asks(rig)
    rig.s.driver.disconnect(); rig.s.driver.connect(); rig.dev.r104 = False       # another firmware since
    rig.clock.now += 1
    with pytest.raises(L.LightError): rig.s.watch_depth()
    assert asks(rig) == known

@pytest.mark.parametrize('seed', SEEDS)
def test_effects_survive_random_trouble(rig, seed, caplog):
    """Unplugging, lost, late and damaged replies, Fn, settings, sleep, scene changes and the depth screen in any order."""
    import random
    r = random.Random(seed); s, dev, clock = rig.s, rig.dev, rig.clock; caplog.set_level('ERROR')
    clock.__class__ = type('Fast', (Clock,), {'__call__': lambda c: setattr(c, 'now', c.now + .002) or c.now})
    quiet = [0.]; s.idle = lambda: quiet[0]; real, late = dev.read_soft, []
    s.set(enabled=True, scene='flow', sleep=1); s.keys.held = lambda: r.sample(range(81), r.choice((0, 0, 1, 3)))
    def read(n, t):
        got = real(n, t)
        if got and trouble and r.random() < .01: late.append(got); return b''
        if got and trouble and r.random() < .005: return bytes(got[:20]) + b'\1' + bytes(got[21:])
        return got if got or not late or r.random() < .7 else late.pop()
    write, used = dev.write, [0.]
    def lease(p):                                          # the firmware lets go of the light 0.5 s after the last frame report
        if p[2] == 0x60:
            if clock.now - used[0] > .5: dev.frame = dev.part = None
            used[0] = clock.now
        return write(p)
    dev.write, dev.read_soft = lease, read
    def step():
        d = s.prefs.data
        if not d['enabled'] or s.state == 'halted' or s.session is None and clock.now < s._not_before: clock.now += .075; return
        names = L.in_order(L.chosen(d)); steps = s._place(names); before = len(dev.log)
        s._feel(names); frame, _ = s._picture(names, steps); was = s.session
        assert len(frame) == 243 and all(0 <= n < s._period(k) for k, n in steps.items())
        if s._tick(frame):
            s._advance(); assert dev.frame == frame or trouble
            if was is s.session: assert len(dev.log) - before <= 6 + 4        # five parts, depth, sometimes a check of the settings
        clock.now += .075
    trouble = True
    for _ in range(1000):
        x = r.random()
        if x < .01: dev.here = not dev.here; dev.frame = dev.part = None; dev.opened &= dev.here
        elif x < .02: dev.fn()
        elif x < .03: dev.mute = r.randint(1, 3)
        elif x < .04: dev.rx.append(notice(r.randint(0x94, 0x97), r.randint(0, 9)))
        elif x < .06: s.set(scenes=some_mix(r), speed=r.randint(1, 6), pace=r.randint(1, 4), level=r.choice(L.LEVELS), paint=some_paint(r), tune=some_tune(r), mask=some_mask(r), gains=some_gains(r), orbits=r.sample(range(81), r.randint(0, 10)), based=dict(rest=r.randint(0, 100), list=r.sample(L.BASED, r.randint(0, 4))))
        elif x < .07: s.set(enabled=r.random() < .8)
        elif x < .08: quiet[0] = r.choice((0., 100.))
        elif x < .09: dev.depth_mode = r.choice(('ok', 'ok', 'silent', 'busy'))
        elif x < .10: dev.settings[1] = r.choice((2, 2, 2, 5))
        elif x < .20:
            try: assert len(s.watch_depth()) == 81
            except OSError: pass
        elif x < .22:
            try: rig.d.read_rgb()
            except OSError: pass
        if r.random() < .3:
            k = r.randrange(81); dev.depth[k] = r.choice((254, 255, r.randint(0, 40)))
            if r.random() < .5: s._pressed(k)
            if r.random() < .5: s._released(k)
        step()
    # Calm again: the light comes back by itself or after one press of the button, and every key returns to its own state.
    trouble = False; late.clear(); dev.here, dev.mute, dev.depth_mode, dev.settings[1], quiet[0] = True, 0, 'ok', 2, 0.
    dev.rx.clear(); dev.depth[:] = [254] * 81; s.set(scene='flow', enabled=True, level=100, paint=L.default_paint(), tune=L.default_tune(), mask=L.MASK, gains=dict.fromkeys([*L.SCENES, 'paint'], 100))
    for _ in range(900): step()
    assert s.state == 'running' and dev.frame == s.session.last and max(dev.frame) > 100
    s.set(enabled=False); assert dev.frame is None and s.session is None and s.state == 'off'

def some_paint(r):
    k = r.choice(list(L.PAINT)); return own(k, *(f'#{r.randrange(1 << 24):06x}' for _ in L.PAINT[k]), on=k in L.FIXED or r.random() < .7)


def some_gains(r): return {k: r.choice(L.GAINS) for k in r.sample([*L.SCENES, 'paint'], 5)}


def some_mask(r):
    return dict(on=r.random() < .8, keys={str(k): f'#{r.randrange(1 << 24):06x}' for k in r.sample(range(81), r.choice((0, 3, 40, 81)))})


def some_tune(r):
    return {k: {p: r.random() < .5 if allowed is None else r.choice(allowed) for p, (_, allowed) in L.TUNE[k].items()} for k in r.sample(list(L.TUNE), 3)}


def some_mix(r):
    while True:
        try: return L.check_mix(r.sample(L.SCENES, r.randint(1, 4)))
        except ValueError: pass


def mixed(rig, *scenes, **more):
    rig.s.set(enabled=True, scenes=list(scenes), level=100, **more)
    def step(**keys):
        rig.dev.depth = [254]*81
        for k, v in keys.items(): rig.dev.depth[int(k[1:])] = v
        names = L.in_order(L.chosen(rig.s.prefs.data)); steps = dict(rig.s._place(names)); rig.s.frames = 1; sent, asked = len(rig.dev.log), asks(rig)
        running = rig.s.session is not None
        rig.s._feel(names); f, _ = rig.s._picture(names, steps); assert rig.s._tick(f) and rig.dev.frame == f; rig.s._advance()
        if running:         # the same traffic as one effect: one question about depth, one picture
            assert asks(rig) - asked == any(k in L.DEPTH for k in names) and sum(q[1] == 0x60 for q in rig.dev.log[sent:]) <= 5
        return [tuple(f[i:i+3]) for i in range(0, 243, 3)], steps
    return step


def test_three_effects_at_once_as_the_owner_asked(rig):
    """Rapid Trigger, colour by depth, and a background while nothing is pressed."""
    step = mixed(rig, 'trigger', 'heat', 'flow'); art = rig.s._own_art()
    def own(steps): return cells(L.background('flow', art, steps['flow'], 100))
    for _ in range(3): f, at = step(); assert f == own(at)                       # nothing pressed: only the background, as bright as alone
    order = sorted(range(81), key=L.distances(47).__getitem__)
    f, at = step(k47=12); assert f[47] != own(at)[47] and f[47][1] > f[47][0]    # not on yet: colour by depth
    rig.s._pressed(47); f, at = step(k47=34); assert f[47] == (0, 255, 0) and f[order[1]][0] > 200 and f[order[1]][2] < 60 and f[order[-1]] == own(at)[order[-1]]
    rig.s._released(47); f, at = step(k47=30); assert f[47] == (255, 0, 0) and f[order[1]] != own(at)[order[1]]
    for _ in range(12): f, at = step()
    assert f == own(at)                                                          # and back to the background
    assert rig.s.status()['scenes'] == ['trigger', 'heat', 'flow'] and rig.s.status()['scene'] == 'trigger' and not rig.s.status()['rainbow']
    # Moving backgrounds are seen as they are alone.
    step = mixed(rig, 'comet', 'heat', 'trigger')
    for _ in range(30): f, at = step(); assert b''.join(map(bytes, f)) == L.render('comet', at['comet'], 100)


def test_every_mix_rests_on_its_lowest_effect(rig):
    from itertools import combinations
    art, tried = rig.s._own_art(), 0; shown = {k: L.render(k, 5, 60) for k in L.PERIOD}; shown['snake'] = L.stock_frame('snake', art, 5, 60); shown['scan'] = L.scan_frame(art, 5, 60, 0)[0]
    from random import Random
    early, r = [k for k in L.ORDER if k not in L.shows.NAMES], Random(3)          # all mixes of the older effects, and a share of those with the new ones
    more = [tuple(k for k in L.ORDER if k in some) for some in (set(r.sample(L.ORDER, r.choice((2, 3)))) for _ in range(900)) if some & set(L.shows.NAMES)]
    shown.update({k: L.show(k, art, 5, 60)[0] for k in L.shows.MOVING})
    for count in (2, 3, 0):
        for names in combinations(early, count) if count else more:
            if any(sum(k in g for k in names) > 1 for g in (L.TWINS, L.BOARD)): continue
            tried += 1; m = L.Mix(); steps = dict.fromkeys(names, 5); low = names[0]
            alone = L.Mix().draw((low,), art, {low: 5}, 60)[0]; f, woke = m.draw(names, art, steps, 60)
            movers = [shown[k] for k in names[1:] if k in shown]
            assert not woke and all(a == b for i, (a, b) in enumerate(zip(f, alone)) if not any(any(m[i//3*3:i//3*3+3]) for m in movers)), names
            row = [254] * 81; row[47] = 40; before = m.draw(names, art, steps, 60, [254] * 81)[0]
            g = m.draw(names, art, steps, 60, row, [(0., True, [47])])[0]
            assert len(g) == 243 and max(g) <= 154 and (g[141:144] != before[141:144]) == any(k in (*L.REACTIVE, *L.DEPTH) for k in names), names
    assert tried > 1900 + 500
    assert set(L.ORDER) == set(L.SCENES)


def test_effects_keep_their_place_when_the_mix_changes(rig):
    step = mixed(rig, 'reveal', 'comet'); step()
    for _ in range(30): step()
    at = dict(rig.s._steps); assert at == {'reveal': 31, 'comet': 7}
    rig.s.set(scenes=['reveal', 'comet', 'trigger']); assert step()[1] == {**at, 'trigger': 0}
    rig.s.set(speed=6); assert step()[1] == {'reveal': 16, 'comet': 8, 'trigger': 0}       # same colour, the comet does not jump
    rig.s.set(scenes=['reveal', 'trigger']); assert step()[1]['reveal'] == 17
    rig.s.set(scene='tide'); assert step()[1] == {'tide': 0} and rig.s.status()['scenes'] == ['tide'] and not rig.s._mix.painters


def test_mix_goes_to_sleep_and_wakes_from_the_key(rig):
    step = mixed(rig, 'flow', 'heat', 'trigger', sleep=.25); idle = [0.]; rig.s.idle = lambda: idle[0]
    step(); step(); idle[0] = 99.; rig.clock.now += 99
    for _ in range(30): f, _ = step()
    assert not any(map(any, f)) and rig.s.status()['asleep']
    idle[0] = 0.; rig.s._pressed(47); f, _ = step(k47=30); assert any(f[47]) and not any(f[0]) and not rig.s.status()['asleep']
    for _ in range(12): f, _ = step(k47=30)
    assert f[47] == (0, 255, 0)


def test_mix_tells_enter_from_backslash_by_depth(rig):
    rig.d.keymap_seen = SHARED
    step = mixed(rig, 'flash', 'heat'); step(); step()
    rig.s._pressed(57); step(k57=30); assert len(rig.s._mix.painters['flash'].waves) == 1
    step = mixed(rig, 'flash', 'comet'); rig.s._pressed(57); step(); assert len(rig.s._mix.painters['flash'].waves) == 3      # two more: not known


def test_choice_of_several_effects_is_checked_and_kept(rig, tmp_path, monkeypatch):
    for bad in ([], ['comet'] * 2, ['comet', 'tide', 'orbit', 'contour', 'snake'], ['flow', 'noise'], ['reveal', 'pressure'], ['x'], [1], [[]], 'comet', {'comet': 1}, True, ['layers'], ['cycle', 'wave'], ['solid', 'breath']):
        with pytest.raises(ValueError): rig.s.set(scenes=bad)
    rig.s.set(scenes=['heat', 'comet', 'trigger']); d = L.Prefs(rig.s.prefs.path).data
    assert (d['scene'], d['extra']) == ('heat', ['comet', 'trigger']) and L.in_order(L.chosen(d)) == ('comet', 'heat', 'trigger')
    # A file changed by hand, or by an older version that knows only `scene`.
    for extra, scenes in ((['heat'], ['heat']), (['reveal', 'pressure'], ['heat']), (['comet', 'x'], ['heat']), (5, ['heat']), ('comet', ['heat']), ({}, ['heat']), ([], ['heat']), (['comet'], ['heat', 'comet'])):
        rig.s.prefs.path.write_text(__import__('json').dumps(dict(scene='heat', extra=extra))); assert L.chosen(L.Prefs(rig.s.prefs.path).data) == scenes
    rig.s.prefs.path.write_text('{"scene": "reveal", "extra": ["pressure", "comet"]}'); assert L.chosen(L.Prefs(rig.s.prefs.path).data) == ['reveal', 'comet']
    rig.s.prefs.path.write_text('{"scene": "reveal", "extra": ["pressure"]}'); assert L.chosen(L.Prefs(rig.s.prefs.path).data) == ['reveal']
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path / 'api'); dev = R104(); d = Boog75Driver(None, dev); d.connect = lambda: dev.open()
    a = Boog75Api(d); a._light.start_thread = lambda: None
    assert a.light_set({'scenes': ['flow', 'heat', 'trigger']})['light']['scenes'] == ['flow', 'heat', 'trigger']
    assert a.light_set({'scenes': ['comet', 'heat']})['ok']
    assert not a.light_set({'scenes': ['comet'] * 2})['ok'] and not a.light_set({'extra': ['comet']})['ok'] and not a.light_preview(['x', 'comet'], 60)['ok']
    assert a.light_preview(['comet'], 60) == a.light_preview('comet', 60) and a.light_status()['light']['scenes'] == ['comet', 'heat']


def test_picture_of_a_mix_in_the_window():
    for speed in L.SPECTRUM:
        art = L.LayerArt(speed, tune=dict(reveal=dict(base=100))); demo = L.mix_demo(['trigger', 'heat', 'reveal'], art, 100)
        assert len(demo) % art.period == 0 and 120 <= len(demo) <= 240 and demo[0] == art.frame(0, 100) and demo[-1] == art.frame(art.period - 1, 100)
        assert any(f[96:99] == b'\0\xff\0' for f in demo) and any(f[96:99] == b'\xff\0\0' for f in demo)
    assert len(L.mix_demo(['contour', 'reveal'], L.LayerArt(1), 60)) == 216
    r = __import__('random').Random(5)
    for _ in range(40): names = some_mix(r); art = L.LayerArt(paint=some_paint(r), tune=some_tune(r)); assert all(len(f) == 243 for f in L.mix_demo(names, art, 60))


def cells(f): return [tuple(f[i:i+3]) for i in range(0, 243, 3)]


def test_stock_effects_keep_their_time_and_pictures(rig):
    """The pictures themselves are compared with the stock code by firmware/R104/stock129.py."""
    K = L.stock
    for name in K.NAMES:
        for pace in K.PACES:
            p = K.period(name, pace); ticks = [K.tick(name, n, pace) for n in range(p)]
            assert ticks == sorted(ticks) and ticks[0] == 0 and ticks[-1] < K.TICKS[name]
            if name in K.MS: assert abs(p * 75 - K.TICKS[name] * K.MS[name][pace - 1]) <= 40       # the stock turn, to half a frame
            rig.s.set(enabled=True, scene=name, pace=pace, level=100); assert rig.s._period(name) == p == L.turn(name, rig.s._own_art())
        rig.s.set(pace=2, paint={**own('solid', '#ff8000'), **own('breath', '#ff8000')}); red = (255, 64, 0); seen = []
        for n in range(K.period(name, 2) + 3):
            f, p = rig.s._picture(name, n); rig.s.frames = 1; sent = len(rig.dev.log); seen.append(cells(f))
            assert rig.s._tick(f) and rig.dev.frame == f and (n == 0 or len(rig.dev.log) - sent <= 5)
        assert seen[-3:] == seen[:3]                                         # the turn closes
        if name == 'solid': assert seen[0] == [red] * 81 and rig.dev.log[-1][6:8] == b'\x06\x23'
        if name == 'breath': assert seen[0] == [(0, 0, 0)] * 81 and max(c[0] for f in seen for c in f) >= 243 and all(len(set(f)) == 1 and not f[0][2] for f in seen)
        if name == 'snake': assert {k for f in seen for k in range(81) if any(f[k])} == set(range(81)) and max(sum(map(any, f)) for f in seen) <= 14
        half = rig.s._own_art(); assert max(L.stock_frame(name, half, 5, 50)) <= 128
        st = rig.s.status(); assert (st['paint'][0]['fixed'], st['paced'], st['pace']) == (name in ('solid', 'breath'), name != 'solid', 2)
    # A new speed goes on from the same place of the turn.
    rig.s.set(scene='cycle', pace=1); rig.s._place(('cycle',)); rig.s._steps = {'cycle': 238}; rig.s.set(pace=4); assert abs(rig.s._place(('cycle',))['cycle'] - 68) <= 1


def test_magnetic_radiation_follows_depth(rig):
    rig.s.set(enabled=True, scene='magnet', level=100, paint=own('magnet', '#ffffff')); step = depth_step(rig, 'magnet'); dark = [(0, 0, 0)] * 81
    step(); sent = asks(rig); assert step() == dark and asks(rig) == sent + 1 and step(k47=1) == dark
    for d in (4, 12, 20, 33, 34, 40):
        f = step(k47=d); v = int(255 * d * 6 / 256 + .5); assert {i for i in range(81) if any(f[i])} == set(L.stock.AREA[47]) and f[47] == f[48] == (v, v, v)
    assert step(k47=10)[47][0] == 60 and step() == dark                      # goes out with the key, as in the keyboard
    f = step(k47=40, k48=10); assert f[47][0] == f[48][0] == 239 and f[49][0] == 60 and not any(f[50])           # the deeper key wins
    for _ in range(3): step()
    rig.s._pressed(32); rig.s._released(32); assert step()[32][0] == 239 and step() == dark             # a tap between two samples
    rig.s.set(paint=own('magnet', '#ff0000')); assert step(k0=40)[0] == (239, 0, 0) and rig.s.status()['paint'][0]['fixed']      # always the chosen colour
    demo = L.depth_demo('magnet', rig.s._own_art(), 60); assert len(demo) == 80 and any(map(any, demo)) and not any(demo[-1])


def test_stock_effects_in_a_mix_and_in_the_window(rig, tmp_path, monkeypatch):
    step = mixed(rig, 'trigger', 'wave', 'magnet', paint=own('magnet', '#ffffff')); f, at = step(); assert f == cells(L.stock_frame('wave', rig.s._own_art(), at['wave'], 100))
    rig.s._pressed(47); f, at = step(k47=34); assert f[47] == (0, 255, 0) and min(f[48]) > 190
    rig.s._released(47); step(); step()
    step = mixed(rig, 'snake', 'flow'); f, at = step(); art = rig.s._own_art(); f, at = step()
    base = cells(L.background('flow', art, at['flow'], 100)); assert f[80] == base[80] and f[0] != base[0]
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path / 'api'); dev = R104(); d = Boog75Driver(None, dev); a = Boog75Api(d); a._light.start_thread = lambda: None
    for k in L.stock.NAMES:
        r = a.light_preview([k], 60); assert r['ok'] and r['step'] == 75 and len(r['frames']) == L.stock.period(k, 2)
    assert a.light_preview('magnet', 60)['ok'] and a.light_set({'pace': 4})['light']['pace'] == 4 and len(a.light_preview('spin', 60)['frames']) == 5
    assert not a.light_set({'pace': 9})['ok']


def test_window_and_tray_may_save_at_the_same_moment(tmp_path):
    # On Windows two replacements of one file at once end with "access denied" for one of them.
    p = L.Prefs(tmp_path / 'e.json'); errors = []; go = threading.Barrier(4)
    def work(n):
        go.wait()
        for i in range(150):
            try: p.update(**{('level', 'speed', 'paint', 'scene')[n]: ((10, 20), (1, 2), (own('comet', '#ff0000'), own('tide', '#ff0000')), ('tide', 'orbit'))[n][i % 2]})
            except Exception as e: errors.append(repr(e))
    threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert not errors and L.Prefs(p.path).data == p.data and len(list(tmp_path.iterdir())) == 1


RECORDED = '38512712bda32bdbd594d339f0af696f35048697055e5d39b6ff209f590204df'


def pictures(M, names):
    """Every effect of 1.30.0 alone and in some mixes, with random presses, in usual and own colours."""
    import hashlib, random
    h = hashlib.sha256()
    for own_ in (False, True):
        art = M.LayerArt(4, {k: dict(own=own_ or v['own'], colours=v['colours']) for k, v in M.default_paint().items() if k in names}, 2)
        for mix in [[k] for k in names] + [['cycle', 'heat', 'trigger'], ['tide', 'ripple', 'flash'], ['snake', 'surge', 'magnet'], ['wave', 'reveal', 'trigger'], ['cycle', 'pressure', 'flash']]:
            order, m, r, row, held = M.in_order(mix), M.Mix(), random.Random(4), [254] * 81, {}
            for n in range(120):
                events = []
                if r.random() < .2: k = r.randrange(81); row[k] = r.choice((3, 12, 30, 40)); events.append((n * .075, True, [k])); held[k] = n
                for k in [k for k, at in held.items() if n - at > r.choice((1, 3, 9))]: row[k] = 254; del held[k]; events.append((n * .075, False, [k]))
                h.update(m.draw(order, art, {k: n % M.turn(k, art) for k in order}, 60, list(row), events)[0])
    return h.hexdigest()


def test_effects_of_1_30_0_look_as_before():
    """The owner likes them. Recorded with the code of 2.9.0, which drew them as 1.30.0 did: new parameters must not change a single byte."""
    assert pictures(L, [k for k in L.SCENES if k not in ('scan', 'trail', 'mixing', *L.FIELDS, *L.shows.NAMES)]) == RECORDED


def test_program_1_30_0_can_read_the_file(tmp_path):
    """It knows 19 effects and drops the whole `paint` if there is another one."""
    import json
    p = L.Prefs(tmp_path / 'e.json'); p.update(paint={**own('comet', '#112233'), **own('scan', '#445566'), **own('mixing', '#010203', '#040506')}, tune={'flash': {'base': 7}})
    p.update(scene='heat', extra=['trail', 'comet'], level=45); raw = json.loads(p.path.read_text()); assert raw['extra'] == ['comet'] and L.chosen(p.data) == ['heat', 'trail', 'comet'] and set(raw['paint']) == set(L.SCENES) - {'scan', 'trail', 'mixing', *L.FIELDS, *L.shows.NAMES} and raw['paint']['comet']['colours'] == ['#112233'] and set(raw['paint_new']) == {'scan', 'trail', 'mixing'}
    assert L.Prefs(p.path).data == p.data and p.data['paint']['scan'] == dict(own=True, colours=['#445566'])
    del raw['v21'], raw['v23'], raw['v24'], raw['v27']; p.path.write_text(json.dumps({**raw, 'extra_new': ['x']})); d = L.Prefs(p.path).data; assert d['extra'] == [] and d['level'] == 45                    # a wrong list does not spoil the rest
    del raw['paint_new'], raw['extra_new']; p.path.write_text(json.dumps(raw)); d = L.Prefs(p.path).data['paint']; assert d['comet']['colours'] == ['#112233'] and d['scan'] == L.default_paint()['scan']      # saved by 1.30.0 in between


def test_parameters_are_checked_kept_and_reset(tmp_path):
    import json
    p = L.Prefs(tmp_path / 'e.json'); usual = L.default_tune(); assert p.data['tune'] == usual
    p.update(tune={'ripple': {'fade': 200}}); p.update(tune={'ripple': {'inverted': True}, 'scan': {'width': 3}})
    want = L.tuned(usual, {'ripple': dict(fade=200, inverted=True), 'scan': dict(width=3)}); assert L.Prefs(p.path).data['tune'] == want      # only the named ones change
    for bad in ({}, None, [], {'x': {}}, {'ripple': {}}, {'ripple': None}, {'ripple': {'x': 1}}, {'ripple': {'fade': 49}}, {'ripple': {'fade': 301}}, {'ripple': {'fade': 100.}}, {'ripple': {'fade': True}},
                {'ripple': {'inverted': 1}}, {'scan': {'width': 0}}, {'scan': {'vertical': 'h'}}, {'comet': {'base': 5}}, {'heat': {'base': 101}}):
        with pytest.raises(ValueError): p.update(tune=bad)
    assert L.Prefs(p.path).data['tune'] == want
    p.update(tune=usual); assert L.Prefs(p.path).data['tune'] == usual
    p.path.write_text('{"scene": "comet"}'); assert L.Prefs(p.path).data == {**L.Prefs.DEFAULT, 'scene': 'comet'}                              # the file of 1.30.0
    p.path.write_text(json.dumps(dict(scene='heat', tune={'heat': {'base': 40}}))); assert L.Prefs(p.path).data['tune'] == L.tuned(usual, {'heat': {'base': 40}})
    p.path.write_text(json.dumps(dict(scene='heat', tune=5))); assert L.Prefs(p.path).data['tune'] == usual
    assert all(k in L.SCENES and all(usual_ == v if allowed is None else usual_ in allowed for usual_, allowed in d.values() for v in (usual_,)) for k, d in L.TUNE.items())


def tuned_art(paint=None, **tune): return L.LayerArt(paint=paint, tune=tune)


def drawn(scene, art, frames, press=(), depth=None, below=()):
    """Frames of a mix in which key 47 is pressed at the steps `press` and is as deep as depth(n)."""
    m, out, names = L.Mix(), [], L.in_order([scene, *below])
    for n in range(frames):
        row = [254] * 81
        if depth: row[47] = depth(n) or 254
        out.append(cells(m.draw(names, art, {k: n % L.turn(k, art) for k in names}, 100, row, [(n * .075, True, [47])] if n in press else [])[0]))
    return out


def test_what_every_parameter_does():
    light = lambda f, k: sum(max(c[k]) for c in f)
    # Fade: how long the light stays.
    for scene in ('flash', 'ripple'):
        short, usual, long = (light(drawn(scene, tuned_art(**{scene: dict(fade=v)}), 60, (2,)), 47 if scene == 'flash' else 0) for v in (50, 100, 300))
        assert short < usual < long, (scene, short, usual, long)
    for scene in ('pressure', 'heat', 'mixing'):
        lit = [sum(max(c[47]) > 60 for c in drawn(scene, tuned_art(own(scene, *['#ff0000', '#0000ff'][:len(L.PAINT[scene])]) if scene != 'heat' else None, **{scene: dict(fade=v, base=0)}), 60, depth=lambda n: 40 if n < 5 else 0)) for v in (50, 100, 300)]
        assert lit[0] < lit[1] < lit[2], (scene, lit)
    # Spread: when the wave arrives at the far corner.
    for scene, how in (('ripple', dict(press=(2,))), ('surge', dict(depth=lambda n: 40 if 2 <= n < 6 else 0))):
        there = [next(n for n, c in enumerate(drawn(scene, tuned_art(**{scene: dict(spread=v, **({'fade': 300} if scene == 'ripple' else {}))}), 80, **how)) if any(c[14])) for v in (50, 100, 200)]
        assert there[0] > there[1] > there[2], (scene, there)
    # Base: the board at rest. Alone only, because over another effect the lower one is seen.
    for scene in [k for k, v in L.TUNE.items() if 'base' in v]:
        for base in (0, 30, 100):
            f = drawn(scene, tuned_art(own(scene, '#ffffff') if scene in ('trail', 'scan') else None, **{scene: dict(base=base)}), 1)[0]; top = max(map(max, f if scene != 'scan' else f[8:15]))
            assert (abs(top - 255 * base / 100) < 3) if scene != 'magnet' else (any(map(any, f)) == (base > 0)), (scene, base, top)
            under = drawn('contour', tuned_art(), 1)[0]
            if scene != 'scan': assert drawn(scene, tuned_art(**{scene: dict(base=base)}), 1, below=('contour',))[0] == under, scene
    # Feel: light of a half pressed key.
    for scene in ('pressure', 'mixing'):
        half = [max(drawn(scene, tuned_art(**{scene: dict(feel=v)}), 4, depth=lambda n: 17)[3][47]) for v in (50, 100, 200)]
        assert half[0] < half[1] < half[2], (scene, half)
    # Inverted: the board shines, the press is dark, down to `base`, and it shines again.
    for scene in ('flash', 'ripple', 'trail'):
        art = tuned_art(own(scene, '#00ff00'), **{scene: dict(inverted=True, base=0)}); f = drawn(scene, art, 40, (2,))
        assert f[0] == f[-1] == [(0, 255, 0)] * 81 and f[2][47][1] < 60, (scene, f[2][47])
        f = drawn(scene, tuned_art(own(scene, '#00ff00'), **{scene: dict(inverted=True, base=50)}), 40, (2,)); assert 120 <= min(c[47][1] for c in f) <= 160
        f = drawn(scene, art, 40, (2,), below=('solid',)); assert f[0] == [L_led('#36cfc9')] * 81 and max(f[2][47]) < 60 and f[0] == f[-1]      # darkens what lies below
    # The breath does not go out completely.
    low = [min(max(c[0]) for c in drawn('breath', tuned_art(breath=dict(low=v)), L.turn('breath', tuned_art()))) for v in (0, 30)]; assert low[0] == 0 and 45 < low[1] < 80


def L_led(colour): return tuple(int(v + .5) for v in L.led(L._triple(colour)))


def test_scanner_runs_there_and_back():
    for vertical, line in ((False, range(15)), (True, (0, 15, 30, 45, 59, 72))):
        art = tuned_art(own('scan', '#ffffff'), scan=dict(vertical=vertical, base=0)); period = L.turn('scan', art); f = drawn('scan', art, period)
        way = [max(line, key=lambda k: c[k][0]) for c in f]; there = way.index(max(way)); assert way[0] == line[0] and max(way) == line[-1] and way[:there + 1] == sorted(way[:there + 1]) and way[there:] == sorted(way[there:], reverse=True)
    def lit(**more): return sum(c[0] > 128 for c in drawn('scan', tuned_art(own('scan', '#ffffff'), scan=dict(base=0, **more)), 9)[8])
    assert lit(width=1) < lit(width=3) < lit(width=6)
    turns = [L.turn('scan', tuned_art(own('scan', '#ffffff'), scan=dict(rate=v))) for v in (5, 15, 40)]; assert turns[0] > turns[1] > turns[2] and abs(turns[1] * .075 * 15 / 2 - 15.6) < 1
    for speed in L.SPECTRUM: art = L.LayerArt(speed, own('scan', '#ffffff', on=False)); assert L.turn('scan', art) <= 480 and abs(L.scan_period(art) - turns[1]) <= 2


def test_trail_lights_only_the_pressed_key():
    f = drawn('trail', tuned_art(own('trail', '#ffffff'), trail=dict(base=0)), 30, (2,)); keys = [sum(map(any, c)) for c in f]
    assert keys[0] == 0 and keys[2] == 1 and f[2][47] == (255,) * 3 and [c[47][0] for c in f[2:]] == sorted((c[47][0] for c in f[2:]), reverse=True) and keys[-1] == 0 and 10 <= sum(keys) <= 15
    f = drawn('trail', tuned_art(trail=dict(random=True, base=0)), 60, (2, 30)); assert max(f[2][47]) > 200 < max(f[30][47]) and f[2][47] != f[30][47]


def test_colours_of_two_keys_add_up():
    m, art = L.Mix(), tuned_art(); row = [254] * 81; seen = []
    for keys in ((47,), (47, 49), (47, 49, 34)):
        for k in keys: row[k] = 40
        seen.append(cells(m.draw(('mixing',), art, {'mixing': 0}, 100, row)[0]))
    assert seen[0][47] == (255, 0, 0) and not any(c[1] or c[2] for c in seen[0])
    assert min(seen[1][48][:2]) > 150 and seen[1][48][2] == 0 and min(seen[2][48]) > 60           # red and green meet as yellow, then blue comes
    row = [254] * 81; assert not any(map(any, [cells(m.draw(('mixing',), art, {'mixing': 0}, 100, row)[0]) for _ in range(8)][-1]))
    row[47] = 40; assert max(cells(m.draw(('mixing',), art, {'mixing': 0}, 100, row)[0])[47]) == 255


def test_parameters_reach_the_keyboard_the_window_and_the_sleep(rig, tmp_path, monkeypatch):
    step = mixed(rig, 'ripple', tune={'ripple': dict(base=40)}); s = rig.s.status(); assert s['rainbow'] and s['tune']['ripple']['base'] == 40 and s['usual']['ripple']['base'] == 0
    a, b = step()[0], step()[0]; assert min(map(max, a)) > 60 and a != b and rig.s._period('ripple') == L.SPECTRUM[4]      # lit by the running rainbow
    rig.s.set(tune={'ripple': dict(base=0)}); step(); assert not any(map(any, step()[0])) and not rig.s.status()['rainbow']
    # A lit board goes to sleep and wakes from the key as every other board does.
    step = mixed(rig, 'flash', sleep=.25, tune={'flash': dict(base=50)}); idle = [0.]; rig.s.idle = lambda: idle[0]; step(); idle[0] = 99.; rig.clock.now += 99
    for _ in range(30): f, _ = step()
    assert not any(map(any, f)); idle[0] = 0.; rig.s._pressed(47); f, _ = step(); assert any(f[47]) and not any(f[0])
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path / 'api'); dev = R104(); d = Boog75Driver(None, dev); d.connect = lambda: dev.open(); api = Boog75Api(d); api._light.start_thread = lambda: None
    before = api.light_preview('ripple', 60)['frames']; assert api.light_set({'tune': {'ripple': {'inverted': True}}})['ok'] and api.light_preview('ripple', 60)['frames'] != before
    assert not api.light_set({'tune': {'ripple': {'fade': 0}}})['ok']
    for k in L.SCENES: assert 0 < len(api.light_preview([k], 60)['frames']) <= 510 and api.light_preview([k], 60) == api.light_preview(k, 60)


# ---- 2.1.0: bases in a palette, keys painted by hand -------------------------
def run(names, art, frames=60, level=100, press=(), start=0):
    """Frames of a mix as cells. `press` are (frame, key), each held for four frames."""
    m, names, out = L.Mix(), L.in_order(names), []
    for n in range(start, start + frames):
        row, events = [254] * 81, []
        for at, k in press:
            if at <= n < at + 4: row[k] = 40
            if n in (at, at + 4): events.append((n * .075, n == at, [k]))
        out.append(cells(m.draw(names, art, {k: n % L.turn(k, art) for k in names}, level, row, events)[0]))
    return out


def middle(cell, axis):
    """Where the light is on the board, weighed by brightness."""
    centres = L.LayerArt._centres; return sum(sum(c) * centres[i][axis] for i, c in enumerate(cell)) / sum(map(sum, cell))


@pytest.mark.parametrize('name', L.FIELDS)
def test_new_bases_close_their_turn_smoothly(name):
    r = __import__('random').Random(name)
    for paint in (own(name, *L.PAINT[name]), own(name, *L.PAINT[name], on=False)):
        for tune in [{}] + [{name: some_tune_of(r, name)} for _ in range(12)]:
            art = L.LayerArt(paint=paint, tune=tune); period = L.turn(name, art); assert 1 <= period <= 400
            frames = [L.background(name, art, n, 100) for n in range(period)]; assert all(len(f) == 243 for f in frames) and L.background(name, art, period, 100) == frames[0]
            steps = [max(abs(a - b) for a, b in zip(frames[n], frames[n - 1])) for n in range(period)]
            assert steps[0] <= max(steps[1:] or [0]) * 1.3 + 3, (tune, steps[0], max(steps[1:] or [0]))                 # no jump where the turn closes
            assert max(L.background(name, art, 3, 10)) <= 26
    still = {'noise': dict(drift=0), 'spiral': dict(spin=0)}.get(name)
    if still: assert L.turn(name, L.LayerArt(tune={name: still})) == 1


def some_tune_of(r, name): return {p: r.random() < .5 if allowed is None else r.choice(allowed) for p, (_, allowed) in L.TUNE[name].items()}


def test_new_bases_move_as_the_window_says():
    red = own('flow', '#ff0000', '#000000')
    # One bright spot: it goes left, right, up, down.
    for way, axis, sign in ((0, 0, -1), (1, 0, 1), (2, 1, -1), (3, 1, 1)):
        art = L.LayerArt(paint=red, tune=dict(flow=dict(way=way, turn=60)))
        bright = [max(range(81), key=lambda i: f[i][0]) for f in run(['flow'], art, 12, start=20)]; places = [L.LayerArt._centres[i][axis] for i in bright]
        steps = [(b - a) * sign for a, b in zip(places, places[1:])]; assert sum(s >= 0 for s in steps) >= 10 and any(s > 0 for s in steps), (way, places)
    # One straight arm: from the right side of the middle it goes down when clockwise, up when not.
    for clockwise, low in ((True, 1), (False, -1)):
        art = L.LayerArt(paint=own('spiral', '#ff0000', '#000000'), tune=dict(spiral=dict(arms=1, twist=0, spin=0, clockwise=clockwise)))
        at = [middle(cells(L.background('spiral', art, 0, 100)), a) for a in (0, 1)]; assert at[0] > 330 and abs(at[1] - 133) < 25          # it starts to the right
        art = L.LayerArt(paint=own('spiral', '#ff0000', '#000000'), tune=dict(spiral=dict(arms=1, twist=0, clockwise=clockwise))); n = L.turn('spiral', art) // 4
        assert (middle(cells(L.background('spiral', art, n, 100)), 1) - 133) * low > 15
    # The whole board has one colour, and the noise uses both of its own.
    assert all(len(set(f)) == 1 for f in run(['pulse'], L.LayerArt()))
    f = run(['noise'], L.LayerArt(), 250); assert any(c[2] > 240 for x in f for c in x) and any(c[1] > 240 for x in f for c in x) and not any(c[0] for x in f for c in x)


def test_palettes_in_the_window_are_those_of_the_keyboard():
    import re
    text = (L.Path(L.__file__).parent / 'ui/runtime_src/src/components/boog75-light.jsx').read_text(encoding='utf-8'); part = text[text.index('const looks='):text.index('const stripe=')]
    seen = re.findall(r"'((?:[0-9a-f]{6} )+[0-9a-f]{6})'", part); assert len(seen) == len(L.LOOKS) == 6
    assert [L._look(t) for t in seen[1:]] == list(L.LOOKS[1:]) and all(c in [[v * v / 255 for v in x] for x in L.RAINBOW] for c in L._look(seen[0]))


PAINTED = {'47': '#ff8000', '32': '#00ff00', '75': '#000000', '5': '#ffffff'}


@pytest.mark.parametrize('names', [[k] for k in L.SCENES] + [['noise', 'trigger'], ['flow', 'ripple', 'flash', 'comet'], ['cycle', 'heat', 'trigger'], ['spiral', 'surge', 'magnet', 'scan'], ['comet', 'reveal']])
def test_painted_keys_over_every_effect(names):
    colours = {int(k): tuple(int(v + .5) for v in L.led(L._triple(c))) for k, c in PAINTED.items()}; r = __import__('random').Random(7)
    for tune in ({}, {k: dict(base=60) for k in names if 'base' in L.TUNE.get(k, {})}, {k: dict(inverted=True) for k in names if 'inverted' in L.TUNE.get(k, {})}):
        plain, art = (L.LayerArt(tune=tune, mask=m) for m in (dict(on=False, keys=PAINTED), dict(on=True, keys=PAINTED)))
        assert not plain.mask
        a, b = (run(names, x, 50, press=((12, 47), (24, 20), (33, 75))) for x in (plain, art))
        assert a == run(names, L.LayerArt(tune=tune), 50, press=((12, 47), (24, 20), (33, 75)))                 # hidden: as if there were none
        assert all(x[i] == y[i] for x, y in zip(a, b) for i in range(81) if i not in colours), names                              # the other keys do not notice
        if not set(names) & {'comet', 'tide', 'orbit', 'contour', 'scan', 'snake', *L.shows.MOVING}: assert all(f[i] == c for f in b[:12] for i, c in colours.items()), names
        else: assert any(f[i] == c for f in b[:12] for i, c in colours.items())
        base = [k for k in names if k in L.BOARD]
        if names == base: assert all(f[i] == c for f in b for i, c in colours.items())
        elif any(k in (*L.REACTIVE, *L.DEPTH) for k in names): assert any(f[47] != colours[47] for f in b[12:24]), names          # a press is seen on a painted key


def test_painted_keys_are_checked_kept_and_shown(rig, tmp_path, monkeypatch):
    for bad in (None, {}, dict(on=True), dict(on=1, keys={}), dict(on=True, keys=[]), dict(on=True, keys={'81': '#ffffff'}), dict(on=True, keys={'01': '#ffffff'}), dict(on=True, keys={'-1': '#ffffff'}),
                dict(on=True, keys={5: '#ffffff'}), dict(on=True, keys={'5': 'red'}), dict(on=True, keys={'5': 5}), dict(on=True, keys={}, more=1)):
        with pytest.raises(ValueError): rig.s.set(mask=bad)
    rig.s.set(mask=dict(on=True, keys={'47': '#FF0000'})); assert rig.s.status()['mask'] == dict(on=True, keys={'47': '#ff0000'}) == L.Prefs(rig.s.prefs.path).data['mask']
    step = mixed(rig, 'noise'); assert step()[0][47] == (255, 0, 0); rig.s.set(level=50); assert step()[0][47] == (128, 0, 0)
    rig.s.set(level=100, mask=dict(on=False, keys={'47': '#ff0000'})); assert step()[0][47] != (255, 0, 0)
    # With an effect that is dark at rest the painted keys sleep and wake as every lit board does.
    step = mixed(rig, 'flash', sleep=.25, mask=dict(on=True, keys={'0': '#ffffff'})); idle = [0.]; rig.s.idle = lambda: idle[0]; assert step()[0][0] == (255, 255, 255); idle[0] = 99.; rig.clock.now += 99
    for _ in range(40): f, _at = step()
    assert not any(map(any, f)); idle[0] = 0.; rig.s._pressed(0); step(); assert any(step()[0][0])
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path); from boog75_web import Boog75Api
    api = Boog75Api(rig.d); assert api.light_set({'mask': dict(on=True, keys={'0': '#0000ff'})})['light']['mask']['keys'] == {'0': '#0000ff'}
    for k in L.SCENES:
        frames = api.light_preview(k, 100)['frames']; assert 0 < len(frames) <= 510 and any(f[:6] == '0000ff' for f in frames), k
    assert not api.light_set({'mask': dict(on=True, keys={'0': 'x'})})['ok']


def test_programs_up_to_2_0_13_can_read_the_file(tmp_path):
    """They drop all effects, colours or parameters if they meet one name they do not know."""
    import json
    old = set(L.SCENES) - set(L.FIELDS) - set(L.shows.NAMES); p = L.Prefs(tmp_path / 'e.json')
    for scenes, first, more in ((['flow', 'heat', 'trigger', 'scan'], 'wave', ['heat', 'trigger']), (['trigger', 'noise'], 'trigger', ['cycle']),
                                (['reveal', 'noise'], 'reveal', ['cycle']), (['spiral'], 'spin', []), (['pulse', 'comet'], 'cycle', ['comet']), (['tide'], 'tide', [])):
        p.update(scene=scenes[0], extra=scenes[1:], tune={'flow': {'look': 3}, 'flash': {'base': 7}}, paint={**own('noise', '#010203', '#040506'), **own('comet', '#112233')}, mask=dict(on=True, keys={'3': '#ffffff'}))
        raw = json.loads(p.path.read_text()); assert (raw['scene'], raw['extra_new']) == (first, more) and set(raw['extra']) <= old and len(more) <= 2
        assert set(raw['paint']) | set(raw['paint_new']) == old and set(raw['tune']) == set(L.TUNE) - set(L.FIELDS) - set(L.shows.NAMES) and L.chosen(L.Prefs(p.path).data) == scenes and L.Prefs(p.path).data == p.data
    # Saved by such a program in between: its choice counts, what it does not know starts anew.
    del raw['v21'], raw['v23'], raw['v24'], raw['v27'], raw['mask']; raw.update(scene='heat', extra=['comet'], extra_new=['comet']); p.path.write_text(json.dumps(raw)); d = L.Prefs(p.path).data
    assert L.chosen(d) == ['heat', 'comet'] and d['paint']['noise'] == L.default_paint()['noise'] and d['paint']['comet']['colours'] == ['#112233'] and d['tune']['flash']['base'] == 7 and d['mask'] == L.MASK
    for bad in (5, {}, dict(scenes=['x'], paint=5, tune={'flow': {'look': 9}}), dict(scenes=['flow'] * 2)):
        p.path.write_text(json.dumps({**raw, 'v21': bad, 'mask': bad})); d = L.Prefs(p.path).data; assert L.chosen(d) == ['heat', 'comet'] and d['tune']['flash']['base'] == 7 and d['paint']['comet']['colours'] == ['#112233']
