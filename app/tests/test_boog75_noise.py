"""The noise measuring tool: packets, summary, the talk with the owner. Never hardware."""
import json
import struct
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import boog75_noise as T


class Board:
    """N126 from outside. answers=False: MCU2 does not know mode 0. firmware=False: R126, silent."""
    def __init__(self, answers=True, firmware=True):
        self.answers, self.firmware, self.rx, self.stat = answers, firmware, [], bytes(576)
        self.left, self.runs, self.held, self.lose = 0, [], False, 0

    def write(self, p):
        q = p[1:]
        assert len(p) == 65 and q[:8] == T.HEADER and sum(q) & 255 == 0x55 and not any(q[15:63])
        if not self.firmware: return 65
        op, key, block = q[8:11]
        if op:
            self.runs.append(key); self.left = 2
            n = 100 if self.answers else 0
            value = lambda k, i: 5000 + k + i % 3 - (1600 if k == T.W and self.held else 0)
            pairs = [f(value(k, i) for i in range(n)) if n else 0 for k in range(81) for f in (min, max)]
            body = struct.pack('<BBHI162H', 0, key, n, 0, *pairs) + struct.pack('<100H', *(value(key, i) if n else 0 for i in range(100)))
            self.stat = body.ljust(576, b'\0')
        part = bytearray(self.stat[48*block:48*block+48])
        if not op and block == 0 and self.left:
            part[0] = 2; self.left -= 1
        r = bytearray(q); r[2] = 0xa1; r[15:63] = part; r[63] = 0x55 - sum(r[:63]) & 255
        if self.lose: self.lose -= 1
        else: self.rx.append(bytes(r))
        return 65


class Driver:
    def __init__(self, board): self.dev = board
    def _read_soft(self, n, t): return self.dev.rx.pop(0) if self.dev.rx else b''


def tool(**kw):
    t = [0.0]
    def clock():
        t[0] += .01
        return t[0]
    b = Board(**kw)
    return b, T.Noise(Driver(b), clock=clock, sleep=lambda s: None)


def quiet(x): return None


def test_request_limits():
    for bad in ((2, 0, 0), (0, 81, 0), (0, 0, 12), (1, 0, 1), (-1, 0, 0)):
        with pytest.raises(ValueError): T.request(*bad, 1)
    q = T.request(0, 0, 3, 9); r = bytearray(q); r[2] = 0xa1; r[63] = q[63] - 0xa1 & 255
    assert T.response(bytes(r), q) == bytes(48)
    for i in range(64):
        bad = bytearray(r); bad[i] ^= 1
        with pytest.raises(ValueError): T.response(bytes(bad), q)


def test_whole_talk():
    b, noise = tool(); said = []
    def nap(s): b.held = s == 5
    data = T.session(noise, say=said.append, wait=said.append, sleep=nap); s = data['summary']
    assert b.runs == [*range(81), *[T.W] * 10] and s['ok'] and s['median_range'] == 2
    assert abs(4 / s['mm_per_unit'] - 1600) < 1 and s['rest_mm'] == .005
    names = T.key_names()
    assert names[T.W] == 'W' and any('1600' in x for x in T.report(s, names))
    json.dumps(data)


def test_no_answer_in_this_mode_and_no_w():
    b, noise = tool(answers=False); data = T.session(noise, say=quiet, wait=quiet, sleep=quiet)
    assert b.runs == [0, 1, 2] and not data['summary']['ok'] and 'R126' in T.report(data['summary'], {})[-1]
    b, noise = tool(); data = T.session(noise, say=quiet, wait=quiet, sleep=quiet)
    assert 'mm_per_unit' not in data['summary'] and 'W' in T.report(data['summary'], T.key_names())[-1]


def test_other_firmware_and_lost_replies():
    b, noise = tool(firmware=False)
    with pytest.raises(T.NoReply): noise.read(0)
    b, noise = tool(); b.lose = 2
    assert noise.read(0) == bytes(48)
    b.lose = 1
    with pytest.raises(T.NoReply): noise.measure(3)     # a start is never repeated by itself


def test_nothing_starts_without_the_flag(monkeypatch):
    class Out:
        def reconfigure(self, **k): pass
        def write(self, *a): return 0
        def flush(self): pass
    monkeypatch.setattr(sys, 'argv', ['boog75_noise.py'])
    monkeypatch.setattr(sys, 'stdout', Out())
    with pytest.raises(SystemExit): T.main()
