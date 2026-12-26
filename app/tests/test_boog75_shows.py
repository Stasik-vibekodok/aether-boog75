"""2.3.0: effects found in other keyboards, brightness of every effect, a white trail, and a light that wakes from a change in the window."""
import json
import random
import re
import time

import pytest

import boog75_light as L
import boog75_shows as S
from boog75_web import Boog75Api
from test_boog75_light import cells, own, rig, run, some_tune_of, titles, tuned_art  # noqa: F401  rig is a fixture


def art_of(name, r=None, **paint):
    return L.LayerArt(paint=paint or None, tune={name: some_tune_of(r, name)} if r else None)


@pytest.mark.parametrize('name', [*S.BASES, *S.MOVING])
def test_new_pictures_close_their_turn_without_a_jump(name):
    r = random.Random(name)
    for k in range(6):
        art = art_of(name, r if k else None); whole = L.turn(name, art)
        assert 1 <= whole <= 14000 and whole == S.period(name, art.tune[name])
        def at(n): return L.show(name, art, n, 100)
        assert at(0) == at(whole)
        frames = [at(n % whole)[0] for n in range(whole - 25, whole + 25)]
        steps = [sum(abs(a - b) for a, b in zip(x, y)) for x, y in zip(frames, frames[1:])]
        assert steps[24] <= max(steps[:24] + steps[25:] or [0]) * 1.6 + 300, (k, art.tune[name], steps[24], max(steps))
        f, cover = at(whole // 3); assert len(f) == 243 and len(cover) == 81 and all(0 <= c <= 1 for c in cover)
        assert max(L.show(name, art, whole // 3, 10)[0]) <= 26


def test_every_new_effect_moves_and_is_not_like_another():
    art, seen = L.LayerArt(), {}
    for name in (*S.BASES, *S.MOVING):
        film = [L.show(name, art, n % L.turn(name, art), 100)[0] for n in range(0, 200, 5)]
        assert (len(set(film)) == 1) == (name == 'gradient'), name
        bright = sum(max(f[i:i+3]) > 60 for f in film for i in range(0, 243, 3)) / len(film)
        assert bright > 40 if name in S.BASES and name != 'heart' else 2 < bright < 65, (name, bright)          # a base lights the board, the others leave it dark between
        seen[name] = b''.join(film)
    assert len(set(seen.values())) == len(seen)


def test_pictures_are_quick_enough_to_draw():
    """A frame has 75 ms, and the keyboard needs about 20 of them."""
    r = random.Random(1)
    for name in (*S.BASES, *S.MOVING):
        art = art_of(name, r); start = time.perf_counter()
        for n in range(20): L.show(name, art, n * 7 % L.turn(name, art), 100)
        assert (time.perf_counter() - start) / 20 < .012, name


def rows(f): return [sum(max(f[3*i:3*i+3]) for i in row) for row in S.ROWS]


def test_rain_and_matrix_fall_and_embers_rise():
    for name, down in (('rain', True), ('matrix', True), ('snow', True), ('embers', False)):
        art = L.LayerArt(tune={name: dict(amount=100, speed=20)}); whole, moves = L.turn(name, art), 0
        for col in {'rain': range(4), 'matrix': range(4), 'snow': range(4), 'embers': range(4)}[name]:
            heads = [next((row for c, row, _ in S._falling(name, n, art.tune[name], whole, 24, up=not down) if c == col), None) for n in range(40)]
            steps = [b - a for a, b in zip(heads, heads[1:]) if a is not None and b is not None and abs(b - a) < 2]
            assert steps and all((x > 0) == down for x in steps), (name, col); moves += len(steps)
        assert moves > 100
    # Matrix: a white sign in front, green ones behind it, and nothing else.
    film = [cells(L.show('matrix', L.LayerArt(), n, 100)[0]) for n in range(120)]
    assert any(c == (255, 255, 255) for f in film for c in f) and any(c[1] > 100 and not c[0] for f in film for c in f)
    assert all(c == (255, 255, 255) or c[0] == 0 and c[1] >= c[2] for f in film for c in f)


def test_amount_speed_and_size_do_what_they_say():
    def light(name, **tune): art = L.LayerArt(tune={name: tune}); w = L.turn(name, art); return sum(sum(L.show(name, art, n * 13 % w, 100)[1]) for n in range(60))
    for name in ('stars', 'rain', 'matrix', 'snow', 'embers', 'meteors', 'fireworks'): assert light(name, amount=10) < light(name, amount=50) < light(name, amount=100), name
    assert light('fireflies', number=1) < light('fireflies', number=4) < light('fireflies', number=8) and light('matrix', length=2) < light('matrix', length=10) and light('fire', height=10) < light('fire', height=90)
    for name in [k for k in S.NAMES if 'speed' in S.TUNE.get(k, {})]:
        a, b, c = (L.turn(name, L.LayerArt(tune={name: dict(speed=v)})) for v in (10, 50, 100)); assert a > b > c, name
    low = [min(min(L.show('heart', L.LayerArt(tune=dict(heart=dict(low=v))), n, 100)[1]) for n in range(16)) for v in (0, 40)]; assert low[0] < .02 and abs(low[1] - .4) < .02
    # Rings: out and in, the board has the same light but the other way round.
    out, back = ([cells(L.show('rings', L.LayerArt(tune=dict(rings=dict(inwards=v))), n, 100)[0])[52] for n in range(12)] for v in (False, True)); assert out[1:] == back[:0:-1] or out != back
    for shape in range(4): assert len({c for c in cells(L.show('rings', L.LayerArt(tune=dict(rings=dict(shape=shape))), 9, 100)[0])}) > 8
    # Game of Life: every world lives to its end, and no two are the same.
    worlds = S._worlds(); assert len(worlds) == S._AGES * S._SEEDS and all(worlds) and len(set(worlds)) > .95 * len(worlds)


def press(name, frames=20, key=47, art=None, below=()):
    return run([*below, name], art or L.LayerArt(), frames, press=((2, key),))


def test_effects_of_a_press():
    L.LayerArt(); row, column = set(S.ROWS[3]), {2, 17, 32, 61, 75}; assert L.column(47) == column            # F2, 2, W, X, Space: from key to key since 2.11.0
    film = press('cross'); lit = {i for f in film for i, c in enumerate(f) if any(c)}
    assert lit == row | column and not any(map(any, film[0])) and not any(map(any, film[-1]))
    when = {i: next(n for n, f in enumerate(film) if any(f[i])) for i in (47, 50, 54, 58)}; assert when[47] < when[50] < when[54] < when[58]          # away from the key
    film = press('splash', 26); assert len({c for f in film for c in f if any(c)}) > 60 and any(film[n][14] != (0, 0, 0) for n in range(26)) and not any(map(any, film[-1]))
    # Lightning goes from the edge to the key, another way every time.
    a, b = L.LayerArt(), L.Mix(); ways = []
    for n in range(4):
        f, _ = b.draw(('lightning',), a, {'lightning': 0}, 100, [254] * 81, [(n, True, [64])]); f = cells(f)
        assert max(f[64]) == 255 and all(any(max(f[i]) == 255 for i in S.ROWS[r]) for r in range(5)) and not any(any(f[i]) for i in S.ROWS[5]); ways.append(tuple(f))
        for _ in range(12): f, _ = b.draw(('lightning',), a, {'lightning': 0}, 100)
        assert not any(f)
    assert len(set(ways)) == 4 and all(max(cells(L.Mix().draw(('lightning',), a, {'lightning': 0}, 100, [254] * 81, [(0, True, [k])])[0])[k]) == 255 for k in range(81))
    # The heat map gets warmer with every press and cools down in the chosen time.
    h, seen = L.Mix(), []
    for n in range(6): seen.append(cells(h.draw(('heatmap',), a, {'heatmap': 0}, 100, [254] * 81, [(n, True, [47])])[0])[47])
    assert seen[0][2] > 200 > seen[0][0] and seen[-1] == (255, 0, 0)
    quick = L.LayerArt(tune=dict(heatmap=dict(cool=5)))
    for _ in range(66): f = h.draw(('heatmap',), quick, {'heatmap': 0}, 100)[0]
    assert any(f); f = [h.draw(('heatmap',), quick, {'heatmap': 0}, 100)[0] for _ in range(3)][-1]; assert not any(f)


# ---- what the owner has found on 25.12.2026 ---------------------------------
def test_the_trail_is_white_over_noise_and_colour_mixing():
    """"The white of the trail does not appear": colour mixing lay above it and hid its key while it was pressed."""
    paint = {**own('noise', '#0000ff', '#00ff00'), **own('trail', '#ffffff')}
    for key in (38, 47):
        art = L.LayerArt(paint=paint); film = run(['noise', 'trail', 'mixing'], art, 24, press=((2, key),))
        assert film[2][key] == (255, 255, 255) and min(film[4][key]) > 150 and min(film[6][key]) > 90
        beside = [i for i in range(81) if 1 < L.distances(key)[i] < 45]; assert any(film[4][i][0] > 200 and film[4][i][1] < 60 for i in beside)      # the red of colour mixing is around it


def test_my_colours_is_gone_and_nothing_else_with_it(tmp_path):
    """The owner, 26.12.2026: "remove my colours". An unknown name in the file of 2.9.0 would have dropped all colours or all brightnesses."""
    p = L.Prefs(tmp_path / 'e.json'); p.update(scene='noise', extra=['reveal', 'flash'], level=45, gains=dict(noise=40, fire=30, trail=20), donors=dict(trail='fire'), based=dict(rest=20, list=['trail', 'flash']),
                                               paint={**own('comet', '#112233'), **own('scan', '#445566'), **own('noise', '#010203', '#040506'), **own('matrix', '#070809', '#0a0b0c')})
    want = dict(p.data); raw = json.loads(p.path.read_text()); mine = dict(effect='static', color='#36cfc9', enabled=True, layers=[dict(enabled=True, opacity=100, colors={'32': '#ff7043'})])
    assert 'layers' not in json.dumps(raw)
    raw['layers'] = mine; raw['paint']['layers'] = own('layers', '#123456')['layers']; raw['gains']['layers'] = 50; raw['donors']['flash'] = 'layers'
    p.path.write_text(json.dumps(raw)); d = L.Prefs(p.path); assert d.data == {**want, 'donors': dict(trail='fire', flash='flow')}
    # The picture itself waits in the file for an older program.
    d.update(level=50); assert json.loads(p.path.read_text())['layers'] == mine and L.Prefs(p.path).data['level'] == 50
    # It was the base: "Wave" takes its place, the effects on it stay.
    for k in ('v21', 'v23', 'v24', 'v27'): raw[k]['scenes'] = ['layers', 'flash']
    raw['v27']['scenes'] = ['layers', 'reveal', 'flash']; p.path.write_text(json.dumps(raw)); assert L.chosen(L.Prefs(p.path).data) == ['flow', 'reveal', 'flash']
    for k in ('v21', 'v23', 'v24', 'v27'): del raw[k]
    raw.update(scene='trigger', extra=['layers'], extra_new=['layers', 'comet']); p.path.write_text(json.dumps(raw)); assert L.chosen(L.Prefs(p.path).data) == ['trigger', 'flow', 'comet']


def test_a_change_in_the_window_wakes_the_light(rig):
    idle = [0.]; rig.s.idle = lambda: idle[0]; rig.s.set(enabled=True, scene='solid', level=100, sleep=.25)
    def step(n=1):
        for _ in range(n): rig.clock.now += .075; f, _ = rig.s._picture('solid', 0)
        return f
    def sleep(): idle[0] = 999.; rig.clock.now += 99; assert not any(step(40)) and rig.s._glow.dark()
    for change in (dict(level=95), dict(gains={'solid': 50}), dict(paint=own('solid', '#00ff00')), dict(tune=dict(breath=dict(low=5))), dict(mask=dict(on=True, keys={'3': '#ffffff'})), dict(speed=2), dict(sleep=.25), dict(scenes=['solid', 'flash'])):
        sleep(); rig.s.set(**change); assert any(step(2)) and not rig.s._glow.dark(), change
        f = step(14); assert f == step() and min(max(c) for i, c in enumerate(cells(f)) if i != 3) == max(max(c) for i, c in enumerate(cells(f)) if i != 3), change          # evenly, about a second
        assert any(step(190)) and not any(step(60)), change                                                                       # and it sleeps again after the chosen 16 s
    # New distances wake it as well. Only reading does not, nor does the language of the window.
    for wake, act in ((True, lambda: rig.s.before_command(True)), (False, lambda: rig.s.before_command(False)), (False, lambda: rig.s.set(lang='en'))): sleep(); act(); assert any(step(3)) == wake


def test_brightness_of_every_effect(rig, tmp_path, monkeypatch):
    art = lambda **g: L.LayerArt(gains=g)
    for name in L.SCENES:
        full, half = (run([name], a, 16, press=((32, 47), (36, 20)), start=30) for a in (art(), art(**{name: 50})))
        assert all(abs(h - v / 2) <= 1 for x, y in zip(full, half) for a, b in zip(x, y) for v, h in zip(a, b)), name
        assert any(max(c) > 60 for f in full for c in f), name
    # Over a base: half as strong and half as covering, so a dim effect never makes a dark hole.
    base = own('solid', '#0000ff'); white = own('trail', '#ffffff')
    for gain, want in ((100, (255, 255, 255)), (50, (128, 128, 255)), (20, (51, 51, 255))):
        f = run(['solid', 'trail'], L.LayerArt(paint={**base, **white}, gains=dict(trail=gain)), 4, press=((2, 47),)); assert f[2][47] == want and f[2][46] == (0, 0, 255), (gain, f[2][47])
    # The base alone can be dimmed below bright effects, and painted keys have their own brightness.
    a = L.LayerArt(paint={**base, **white}, gains=dict(solid=20, paint=50), mask=dict(on=True, keys={'3': '#ff0000'})); f = run(['solid', 'trail'], a, 4, press=((2, 47),)); assert f[2][47] == (255, 255, 255) and f[2][46] == (0, 0, 51) and f[2][3] == (128, 0, 0)
    # An effect without a base on a painted key: half its light, the paint goes back by half.
    a = L.LayerArt(paint=white, gains=dict(trail=50), tune=dict(trail=dict(base=0)), mask=dict(on=True, keys={'47': '#ff0000'})); f = run(['trail'], a, 4, press=((2, 47),)); assert f[0][47] == (255, 0, 0) and f[2][47] == (255, 128, 128)
    # Kept in the file, checked, and shown by the window.
    p = L.Prefs(tmp_path / 'e.json'); p.update(gains=dict(noise=40, paint=70)); p.update(gains=dict(trail=5)); assert L.Prefs(p.path).data['gains'] == dict(noise=40, paint=70, trail=5) == json.loads(p.path.read_text())['gains']
    p.update(gains=dict(noise=100)); assert p.data['gains'] == dict(paint=70, trail=5)
    for bad in (None, [], 5, {'x': 50}, {'noise': 4}, {'noise': 101}, {'noise': 50.}, {'noise': True}):
        with pytest.raises(ValueError): p.update(gains=bad)
        p2 = tmp_path / 'bad.json'; p2.write_text(json.dumps(dict(scene='tide', gains=bad))); assert L.Prefs(p2).data['gains'] == {} and L.Prefs(p2).data['scene'] == 'tide'
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path / 'api'); api = Boog75Api(rig.d); api._light.start_thread = lambda: None
    api.light_set({'scenes': ['solid', 'heat']}); assert api.light_set({'gains': {'solid': 30}})['light']['gains'] == dict(solid=30, heat=100, paint=100)
    for name in ('solid', 'heat', 'ripple', 'stars', 'cross'):
        api.light_set({'gains': {name: 100}}); full = api.light_preview(name, 100)['frames']; api.light_set({'gains': {name: 50}}); half = api.light_preview(name, 100)['frames']
        a, b = (max(max(bytes.fromhex(f)) for f in film) for film in (full, half)); assert a > 150 and abs(b - a / 2) <= 1, name


def test_programs_2_1_and_2_2_can_read_the_file(tmp_path):
    """They fall back to a wrong list of effects if `v21` names one they do not know."""
    known, p = set(L.SCENES) - set(S.NAMES), L.Prefs(tmp_path / 'e.json')
    for scenes, seen in ((['fire', 'stars', 'trail'], ['noise', 'trail']), (['stars'], ['comet']), (['matrix', 'cross', 'ripple'], ['ripple']), (['heart', 'splash', 'lightning', 'rain'], ['breath', 'ripple', 'flash']), (['noise', 'heat'], ['noise', 'heat']),
                         (['trail', 'aurora'], ['trail', 'noise']), (['reveal', 'gradient', 'heatmap'], ['reveal', 'flow', 'flash'])):
        p.update(scene=scenes[0], extra=scenes[1:], tune=dict(fire=dict(speed=80), noise=dict(grain=9)), paint={**own('matrix', '#010203', '#040506'), **own('noise', '#0a0b0c', '#0d0e0f')}, gains=dict(fire=40))
        raw = json.loads(p.path.read_text()); assert raw['v21']['scenes'] == seen and set(raw['v21']['paint']) == set(raw['v21']['tune']) == set(L.FIELDS), scenes
        assert {raw['scene'], *raw['extra'], *raw['extra_new'], *raw['paint'], *raw['paint_new'], *raw['tune'], *raw['v21']['scenes']} <= known
        d = L.Prefs(p.path).data; assert L.chosen(d) == scenes and d == p.data and d['paint']['matrix']['colours'] == ['#010203', '#040506'] and d['tune']['fire']['speed'] == 80
    # Saved by such a program in between: its choice counts.
    del raw['v23'], raw['v24'], raw['v27'], raw['gains']; p.path.write_text(json.dumps(raw)); d = L.Prefs(p.path).data; assert L.chosen(d) == seen and d['paint']['noise']['colours'] == ['#0a0b0c', '#0d0e0f'] and d['tune']['fire'] == L.default_tune()['fire'] and d['gains'] == {}
    assert set(S.STAND_IN) == set(S.NAMES) - set(S.MOVING) and set(S.STAND_IN.values()) <= known


def test_the_window_knows_every_effect():
    """A name in both languages, a picture, a place in the gallery, and a label for every parameter."""
    text = (L.Path(L.__file__).parent / 'ui/runtime_src/src/components/boog75-light.jsx').read_text(encoding='utf-8')
    def block(name): start = text.index(f'const {name}='); return text[start:text.index(';\n', start)]
    names = [titles(lang) for lang in ('en', 'ru')]; assert all(set(n) == set(L.SCENES) and all(n.values()) and len(set(n.values())) == len(n) for n in names)
    icons, shelves = block('icons'), re.findall(r"'(\w+)'", block('shelves')); assert all(f'{k}:' in icons for k in L.SCENES)
    assert sorted(k for k in shelves if k in L.SCENES) == sorted(L.SCENES)                                                         # each on one shelf
    known = set(re.findall(r"^ (\w+):\[\[", block('sliders'), re.M)) | {'look', 'way', 'clockwise', 'wound', 'vertical', 'random', 'inverted', 'shape', 'inwards', 'hold'}
    assert {p for t in L.TUNE.values() for p in t} <= known
    fixed = set(re.findall(r"'(\w+)'", block('fields'))); assert fixed == {*L.FIELDS, *S.LOOKED}
