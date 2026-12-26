"""The slow pass over keys with a rough curve. A fake keyboard, never hardware."""
import json
import pytest
import boog75_all as M
import boog75_curve as C
import boog75_noise as T
import boog75_slow as S
from test_boog75_curve import Driver, Hand


class Slow(Hand):
    """Presses the keys of `order`, `way` seconds down and up. Goes to the next one after the sound, or after the third try.
    `order` is for the full presses, `light` for the light ones, 1 mm deep."""
    def __init__(self, order, light=(), way=3.0, deep=4.0, **kw):
        super().__init__(**kw); self.order, self.way, self.top, self.i, self.since, self.sounds = list(order), way, deep, None, 0, 0
        self.light = list(light)
    def mm(self, k, t):
        if self.i is None or self.i >= len(self.order) or self.order[self.i] != k: return 0.0
        x = t - self.since
        if x > 3 * (2 * self.way + .5): self.i += 1; self.since = t + .3; return 0.0
        x %= 2 * self.way + .5
        return self.top * max(0, min(1, x / self.way, 2 - x / self.way))
    def beep(self): self.sounds += 1; self.i += 1; self.since = self.t + .5
    def say(self, text):
        self.said.append(text)
        if text.startswith('\nЛёгкие'): self.order, self.i, self.top = self.light, None, 1.0
        if text == 'Начинай.': self.i, self.since = 0, self.t + .5


@pytest.fixture(autouse=True)
def few(monkeypatch): monkeypatch.setattr(S, 'WANTED', (16, 43, 46, 60))


def talk(folder, order, **kw):
    h = Slow(order, **kw); noise = T.Noise(Driver(h), clock=h.clock, sleep=h.sleep)
    return h, S.session(noise, h.depth, T.key_names(), say=h.say, wait=h.said.append, forget=lambda: None, folder=folder, beep=h.beep)


def test_every_key_ends_with_a_sound_and_right_pairs(tmp_path):
    h, data = talk(tmp_path, S.WANTED, light=S.WANTED)
    assert data['done'] == list(S.WANTED) and data['left'] == [] and h.sounds == 8 and h.t < 8 * 13          # one or two presses a key
    assert data['top_done'] == list(S.WANTED) and data['top_left'] == []
    assert all(sum(s <= 5 for r in data['runs'] if r['key'] == k for s, _ in S.slow_pairs(r)) >= 8 for k in S.WANTED)
    for k in S.WANTED:
        pairs = [p for r in data['runs'] if r['key'] == k for p in S.slow_pairs(r)]
        assert len(pairs) >= 11 and all(abs(v - h.raw(s / 10)) < .9 * (40 + 2.36 * s) for s, v in pairs if s < 40)     # 0.05 mm of rounding and 0.03 mm of way in the 20 turns after the last frame
    assert any(x.startswith('\\ (над Enter) готова') for x in h.said) and 'Все клавиши сняты' in S.report(data, {})[1]


def test_unfinished_keys_are_said_and_asked_next_time(tmp_path):
    h, data = talk(tmp_path, (16, 43))
    assert data['done'] == [16, 43] and data['left'] == [46, 60] and 'A, Z' in S.report(data, T.key_names())[1]
    (tmp_path / 'slow-1.json').write_text(json.dumps(data), encoding='utf-8'); (tmp_path / 'slow-2.json').write_text('{', encoding='utf-8')
    h, data = talk(tmp_path, (46, 60), light=(16, 43)); assert data['done'] == [46, 60] and data['left'] == [] and data['top_done'] == [16, 43] and data['top_left'] == [46, 60]
    assert 'Остались: A, Z' in S.report(data, T.key_names())[1]
    (tmp_path / 'slow-3.json').write_text(json.dumps(data), encoding='utf-8')
    h, data = talk(tmp_path, (), light=(46, 60)); assert data['done'] == [] and data['top_done'] == [46, 60] and data['top_left'] == []       # only light ones are left
    (tmp_path / 'slow-4.json').write_text(json.dumps(data), encoding='utf-8')
    h, data = talk(tmp_path, ()); assert data['runs'] == [] and 'уже сняты' in S.report(data, {})[0]


def test_too_fast_and_too_shallow_are_not_done(tmp_path):
    h, data = talk(tmp_path, (16,), way=.12); assert data['done'] == [] and any('1: ещё раз' in x for x in h.said)
    h, data = talk(tmp_path, (16,), deep=3.7); assert data['done'] == [] and any('до самого дна' in x for x in h.said)


def test_no_exact_values(tmp_path):
    h, data = talk(tmp_path, (), answers=False)
    assert data['runs'] == [] and 'N126' in S.report(data, {})[0]


def test_good_keys_are_not_asked():
    assert not set(S.GOOD) & {k for k in M.WANTED if k not in S.GOOD} and set(S.GOOD) <= set(M.WANTED)
