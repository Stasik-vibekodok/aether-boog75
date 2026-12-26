"""The quick pass over all keys. A fake keyboard, never hardware."""
import json
import boog75_noise as T
from test_boog75_curve import Driver, Hand
import boog75_all as M
import boog75_curve as C


class Row(Hand):
    """Keys one by one, 2.5 s each: a second down, half a second at the bottom, a second up. Key k pulls key k + 1 by 58 units."""
    order = M.WANTED
    def place(self, k, t):
        if self.range_from is None or t < self.range_from: return 0.0
        i, x = divmod(t - self.range_from, 2.8)
        if i >= len(self.order) or self.order[int(i)] != k: return 0.0
        return 4 * max(0, min(1, x, 2.5 - x))
    def mm(self, k, t): return self.place(k, t)
    def raw(self, mm): return Hand.raw(mm)
    def write(self, p):
        r = super().write(p)
        if p[9]:                                    # a run: add the pull to the finished values
            import struct
            v = list(struct.unpack_from('<162H', self.stat, 8))
            for k in range(80):
                d = round(58 * self.place(k, self.t) / 4); v[2*k+2] -= d; v[2*k+3] -= d
            self.stat = self.stat[:8] + struct.pack('<162H', *v) + self.stat[332:]
        return r
    def ask(self, text): self.said.append(text)
    def say(self, text):
        self.said.append(text)
        if text == 'Начинай.': self.range_from = self.t + 1


def talk(order=None, **kw):
    h = Row(**kw); h.order = order or h.order; noise = T.Noise(Driver(h), clock=h.clock, sleep=h.sleep)
    return h, M.session(noise, h.depth, T.key_names(), say=h.say, wait=h.ask, forget=lambda: None)


def test_every_key_gets_a_curve_and_its_neighbour():
    h, data = talk()
    assert data['left'] == [] and h.t - h.range_from < 2.8 * len(M.WANTED) + 3
    for k in M.WANTED:
        mine = [r for r in data['runs'] if r['key'] == k]
        assert min(r['low'][k] for r in mine) < h.raw(0) - 3000 and len(mine) >= 5
    p = M.pulls(data); strong = {(a, b) for v, a, b in p if v > 40}
    assert strong == {(k, k + 1) for k in M.WANTED if k < 80} and abs(p[0][0] - 58) < 3
    assert '75 из 75' in M.report(data, T.key_names())[0] and len(json.dumps(data)) < 8_000_000


def test_a_missed_key_is_named(monkeypatch):
    monkeypatch.setattr(M, 'WANTED', tuple(range(32, 44))); monkeypatch.setattr(M.follow, '__defaults__', (60,))
    h, data = talk(order=tuple(k for k in M.WANTED if k != 40))
    assert data['left'] == [40] and any(x == 'Осталось 1: P' for x in h.said) and 'P' in M.report(data, T.key_names())[1]


def test_no_exact_values():
    h, data = talk(answers=False)
    assert data['runs'] == [] and 'R126' in M.report(data, {})[0] and M.pulls(data) == []
