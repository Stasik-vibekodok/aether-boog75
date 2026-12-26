"""The tool that measures moving keys. A fake keyboard, never hardware."""
import json
import struct
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import boog75_curve as C
import boog75_noise as T


class Hand:
    """N126 with keys that move by the clock. One turn is 1 ms. Exact value = a bent curve of the depth."""
    def __init__(self, answers=True):
        self.t, self.answers, self.rx, self.stat, self.until = 0.0, answers, [], bytes(576), -1
        self.key, self.started, self.said, self.range_from = None, [], [], None
        self.press = C.RANGE_KEYS

    def clock(self): return self.t
    def sleep(self, s): self.t += s

    def mm(self, k, t):
        if self.range_from is not None:             # letters one by one, 0.6 s each
            i = int((t - self.range_from) / .6)
            return 4.0 if i < len(self.press) and k == self.press[i] and (t - self.range_from) % .6 < .5 else 0.0
        if k != self.key: return 0.0
        x = (t - self.since) % 20
        return 4 * (x if x < 10 else 20 - x) / 10

    @staticmethod
    def raw(mm): return round(7000 - 400 * mm - 118 * mm * mm)      # 40 units per 0.1 mm at the top, 134 at the bottom

    def depth(self):
        self.t += .003
        return [round(self.mm(k, self.t) * 10) or 254 for k in range(81)]

    def write(self, p):
        q = p[1:]; self.t += .002
        assert len(p) == 65 and q[:8] == T.HEADER and sum(q) & 255 == 0x55
        op, key, block = q[8:11]
        if op:
            assert self.t >= self.until, 'a run inside a run'
            self.started.append(key); n = 100 if self.answers else 0; at = [self.t + i / 1000 for i in range(n)]
            rows = [[self.raw(self.mm(k, x)) for x in at] for k in range(81)]
            self.stat = (struct.pack('<BBHI162H', 0, key, n, 0, *(f(r) if n else 0 for r in rows for f in (min, max)))
                         + struct.pack('<100H', *(rows[key] if n else [0] * 100))).ljust(576, b'\0')
            self.until = self.t + .121
        part = bytearray(self.stat[48*block:48*block+48])
        if not op and block == 0 and self.t < self.until: part[0] = 2
        r = bytearray(q); r[2] = 0xa1; r[15:63] = part; r[63] = 0x55 - sum(r[:63]) & 255
        self.rx.append(bytes(r)); return 65

    def ask(self, text):
        """The owner reads what to do and does it."""
        self.said.append(text); names = T.key_names()
        if 'по одной' in text: self.range_from = self.t + .5
        else: self.key = next(k for k in C.CURVE_KEYS if f'Клавиша {names[k]}.' in text); self.since = self.t + .5


class Driver:
    def __init__(self, dev): self.dev = dev
    def _read_soft(self, n, t): return self.dev.rx.pop(0) if self.dev.rx else b''


def talk(press=None, **kw):
    h = Hand(**kw); h.press = press or h.press; noise = T.Noise(Driver(h), clock=h.clock, sleep=h.sleep)
    return h, C.session(noise, h.depth, T.key_names(), say=h.said.append, wait=h.ask, forget=lambda: None)


def test_whole_talk():
    h, data = talk()
    assert set(h.started) == {0, *C.CURVE_KEYS} and [k['key'] for k in data['keys']] == list(C.CURVE_KEYS)
    for k in data['keys']:
        c = C.curve(k['pairs'])
        assert sum(s in c for s in range(1, 41)) >= 36
        # The stock depth is a whole step and comes a little earlier or later than the exact value: 0.04 mm in all.
        wrong = {s: v - h.raw(s / 10) for s, v in c.items()}
        assert all(abs(d) < .4 * (40 + 23.6 * s / 10) for s, d in wrong.items()), wrong
        assert abs(C.slope(c, 1, 8) - 50) < 5 and abs(C.slope(c, 32, 39) - 124) < 8
    r = data['ranges']; moved = [k for k in range(81) if r['high'][k] - r['low'][k] >= C.PRESSED]
    assert moved == list(C.RANGE_KEYS) and len(moved) == 37
    assert 37 * .6 < h.t - h.range_from < 37 * .6 + 3 and any(x.startswith('Осталось 1: Space') for x in h.said)
    lines = C.report(data, T.key_names())
    assert '1.0' in lines[0] and any(x.startswith('W: ') for x in lines) and '37 клавиш' in lines[-1]
    json.dumps(data)


def test_a_missed_key_is_named_and_does_not_block():
    h, data = talk(press=tuple(k for k in C.RANGE_KEYS if k != 40))
    assert C.RANGE_S <= h.t - h.range_from < C.RANGE_S + 2 and h.said[-2] == 'Осталось 1: P' and data['ranges']['high'][16]


def test_no_exact_values():
    h, data = talk(answers=False)
    assert len(data['keys']) == 1 and 'R126' in C.report(data, T.key_names())[-1]


def test_little_data_is_said():
    data = dict(keys=[dict(key=32, pairs=[(0, 7000, 0), (5, 6800, 1)], traces=[[1]], times=[.12])], ranges=dict(low=[0] * 81, high=[0] * 81))
    assert 'маловато' in C.report(data, {})[-1] and C.slope({1: 5, 2: 4}, 1, 8) is None


def test_unknown_depth_makes_no_pair():
    h = Hand(); h.key, h.since = 32, 0; noise = T.Noise(Driver(h), clock=h.clock, sleep=h.sleep)
    got = C.follow(noise, lambda: None, 32, 1)
    assert got['pairs'] == [] and got['traces']


def test_nothing_starts_without_the_flag(monkeypatch):
    class Out:
        def reconfigure(self, **k): pass
        def write(self, *a): return 0
        def flush(self): pass
    monkeypatch.setattr(sys, 'argv', ['boog75_curve.py'])
    monkeypatch.setattr(sys, 'stdout', Out())
    with pytest.raises(SystemExit): C.main()
