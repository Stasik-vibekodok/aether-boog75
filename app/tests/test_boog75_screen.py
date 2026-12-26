"""2.4.0: the light "Screen colours", 2.5.0: stronger in dim scenes, areas of the screen with keys of their own. No test opens the real screen: a made one stands in for it."""
import base64
import io
import json
import random
import re
import subprocess
import sys
import threading
import time

import pytest

import boog75_light as L
import boog75_screen as C
import boog75_shows as S
import boog75_web as W
from test_boog75_light import own, rig  # noqa: F401  rig is a fixture

SIZE = 60, 33                           # what the owner's 4K screen becomes
TUNE = dict(lift=0, vivid=0, smooth=0)
LEFT, RIGHT, ESC, SPACE = 45, 57, 0, 75     # Caps Lock, Enter


def dots(paint, size=SIZE):
    """Rows of B, G, R, A out of paint(x, y) -> (r, g, b)."""
    w, h = size
    return [bytes(v for x in range(w) for v in (*paint(x, y)[::-1], 255)) for y in range(h)]


def part(rows, area, size=SIZE):
    """What the card cuts out of the picture, here without larger copies."""
    level, a, b, c, d = C.cut(*size, area); assert level == 0
    return c - a, d - b, [r[4 * a:4 * c] for r in rows[b:d]]


def areas(*items, on=True, rest=True):
    return dict(on=on, rest=rest, list=[dict(dict(name='', keys=[], box=None, one=False), **i) for i in items])


def key(colours, i):
    return tuple(round(v) for v in colours[3 * i:3 * i + 3])


class Made:
    """A screen for the tests. `film` gives the next picture, None for no change, or raises."""
    opened = closed = 0
    last = None

    def __init__(self, film):
        self.film, self.open_now = film, 0

    def __call__(self):
        self.opened += 1
        self.open_now += 1
        assert self.open_now == 1, 'Windows gives the screen to a program only once'
        return self

    def grab(self, wait_ms, areas=(), again=False):
        got = self.film()
        if isinstance(got, BaseException):
            raise got
        if not got and not again:
            return None
        self.last = got or self.last
        return self.last and ((*SIZE, self.last), [part(self.last, a) for a in areas])

    def picture(self, width):
        return self.last and (*SIZE, 4 * SIZE[0] + 8, b''.join(r + bytes(8) for r in self.last))     # a row may be longer than its dots

    def close(self):
        self.closed += 1
        self.open_now -= 1


def until(what, seconds=5):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, 'too long'
        time.sleep(.005)


def test_every_key_has_its_own_place():
    spots = C.places(); assert len(spots) == 81 and all(0 <= a < c <= 1 and 0 <= b < d <= 1 for a, b, c, d in spots)
    halves = C.averages(*SIZE, dots(lambda x, y: (255, 0, 0) if x < 30 else (0, 0, 255)), spots)
    assert key(halves, LEFT) == (255, 0, 0) and key(halves, RIGHT) == (0, 0, 255) and 0 < key(halves, SPACE)[0] < 255
    rows = C.averages(*SIZE, dots(lambda x, y: (0, 255, 0) if y < 8 else (0, 0, 0)), spots)
    assert key(rows, ESC) == (0, 255, 0) and key(rows, LEFT) == key(rows, SPACE) == (0, 0, 0)


@pytest.mark.parametrize('size', [(60, 33), (64, 36), (40, 25), (30, 17), (64, 18), (17, 30), (2, 1), (1, 1)])
def test_a_plain_screen_is_plain_on_every_key(size):
    for colour in ((255, 255, 255), (200, 100, 50), (0, 0, 0)):
        for frame in ((0, 0), (size[1] // 4, size[0] // 4)):
            out = C.averages(*size, dots(lambda x, y: colour, size), C.places(), frame)
            assert len(out) == 243 and {key(out, i) for i in range(81)} == {tuple(round(v * v / 255) for v in colour)}
        C.bars(*size, dots(lambda x, y: colour, size))


def test_the_mean_is_a_mean_of_light():
    """A field of white and black dots shines half as bright as a white one, not a quarter."""
    out = C.averages(*SIZE, dots(lambda x, y: (255,) * 3 if (x + y) % 2 else (0,) * 3), C.places())
    assert all(95 < v < 160 for v in out)


def test_the_frame_of_a_film():
    film = lambda x, y: (90, 60, 30)
    def framed(top, side): return dots(lambda x, y: film(x, y) if top <= y < 33 - top and side <= x < 60 - side else (0, 0, 0))
    for top, side in ((0, 0), (4, 0), (0, 7), (3, 5)): assert C.bars(*SIZE, framed(top, side)) == (top, side)
    assert C.bars(*SIZE, dots(lambda x, y: (0, 0, 0))) is None and C.bars(*SIZE, dots(lambda x, y: (5, 6, 7))) is None
    assert C.bars(*SIZE, dots(lambda x, y: film(x, y) if y > 12 else (0, 0, 0))) == (0, 0)                   # a dark sky is not a frame
    assert C.bars(*SIZE, dots(lambda x, y: film(x, y) if (x, y) == (30, 16) else (0, 0, 0))) == (8, 15)       # never more than a quarter
    now = [0.0]; s = C.Screen(clock=lambda: now[0]); colour = tuple(round(v * v / 255) for v in (90, 60, 30))
    s.take((*SIZE, framed(4, 0))); assert key(s._seen, ESC) != colour                                         # not at once: it may be one dark scene
    now[0] = 1.9; s.take((*SIZE, framed(4, 0))); assert key(s._seen, ESC) != colour
    now[0] = 2.0; s.take((*SIZE, framed(4, 0))); assert key(s._seen, ESC) == colour == key(s._seen, SPACE)
    s.take((*SIZE, dots(lambda x, y: (0, 0, 0)))); now[0] = 9.0; s.take((*SIZE, framed(4, 0))); assert key(s._seen, ESC) == colour      # black in between changes nothing
    s.take((*SIZE, framed(0, 0))); now[0] = 11.0; s.take((*SIZE, framed(0, 0))); assert s._frame == (0, 0) and key(s._seen, ESC) == colour


def test_vividness_and_smoothness():
    assert C.vivid([10, 20, 30], 0) == [[10, 20, 30]] and C.vivid([80, 80, 80], 1)[0] == pytest.approx([80] * 3)      # grey stays grey
    r, g, b = C.vivid([120, 80, 80], 1)[0]; assert r > 170 and g == b < 70 and all(0 <= v <= 255 for c in C.vivid([255, 0, 0, 0, 0, 255], 1) for v in c)
    now = [0.0]; s = C.Screen(clock=lambda: now[0]); s._seen = [0.0] * 243 + [1.0]; soft = dict(TUNE, smooth=50)
    assert s.colours(soft)[0] == [0, 0, 0]; s._seen = [200.0] * 243 + [1.0]; way = []
    for _ in range(40): now[0] += .075; way.append(s.colours(soft)[80][2])
    assert way == sorted(way) and 20 < way[0] < 40 and way[6] == pytest.approx(200 * .65, rel=.03) and way[-1] > 198
    s._seen = [10.0] * 243 + [1.0]; now[0] += .075; assert s.colours(TUNE)[5] == [10, 10, 10]                         # 0 %: at once


def test_the_screen_is_read_only_while_it_is_asked_for():
    come = threading.Event(); made = Made(lambda: (come.wait(5), dots(lambda x, y: (255, 0, 0)))[1]); s = C.Screen(made); s.EVERY_S, s.REST_S = .002, .15
    assert s.state == 'off' and s.colours(TUNE) == [(0, 0, 0)] * 81; come.set(); s.colours(TUNE); until(lambda: s.state == 'ok'); assert s.colours(TUNE)[7] == [255, 0, 0]
    until(lambda: s._thread is None); assert (made.opened, made.closed, made.open_now) == (1, 1, 0) and s.state == 'off' and s._seen is None
    s.resting = True; s.colours(TUNE); time.sleep(.03); assert s._thread is None and made.opened == 1          # the light is asleep
    s.resting = False
    for _ in range(40): s.colours(TUNE); time.sleep(.005)
    assert made.opened == 2 and s._thread.is_alive(); s.close(); assert made.open_now == 0 and s._thread is None
    s.colours(TUNE); time.sleep(.03); assert s._thread is None and made.opened == 2                             # not after the end of the program


def test_a_question_at_the_last_moment_is_not_lost():
    made = Made(lambda: dots(lambda x, y: (0, 255, 0))); s = C.Screen(made); s.EVERY_S, s.REST_S = .0005, .004; r = random.Random(3)
    for _ in range(150): s.colours(TUNE); time.sleep(r.choice((0, .003, .004, .005, .006)))
    s.REST_S = 2; s.colours(TUNE); until(lambda: s.colours(TUNE)[0] == [0, 255, 0]); s.close(); assert made.open_now == 0 and made.opened == made.closed > 1


def test_a_lost_picture_comes_back():
    """Another resolution, the lock screen, a question of Windows: the last colours stay, then it is opened anew."""
    lost = threading.Event(); made = Made(lambda: C.Lost('gone') if lost.is_set() else dots(lambda x, y: (0, 0, 255)))
    s = C.Screen(made); s.EVERY_S, s.AGAIN_S = .002, (.005, .01); keep = lambda: s.colours(TUNE)
    keep(); until(lambda: keep()[0] == [0, 0, 255]); lost.set(); until(lambda: keep() and s.state == 'none'); assert keep()[0] == [0, 0, 255] and made.opened >= 3
    lost.clear(); until(lambda: keep() and s.state == 'ok'); s.close(); assert made.open_now == 0
    def never(): raise OSError('no such screen')
    s = C.Screen(never); s.AGAIN_S = (.002,); until(lambda: s.colours(TUNE) == [(0, 0, 0)] * 81 and s.state == 'none'); s.close(); assert s._thread is None


def test_the_keyboard_shows_the_screen(rig, tmp_path):
    shown = [(255, 0, 0)]; made = Made(lambda: dots(lambda x, y: shown[0])); s = rig.s
    s.screen.source = made; s.screen.EVERY_S = .001; s.screen.clock = time.monotonic
    s.set(enabled=True, scene='ambient', level=100, sleep=0, tune=dict(ambient=TUNE))
    names = ('ambient',)
    def frame(): return s._picture(names, dict(ambient=0))[0]
    until(lambda: frame() == bytes((255, 0, 0)) * 81); shown[0] = (0, 255, 0); until(lambda: frame() == bytes((0, 255, 0)) * 81)
    st = s.status(); assert st['screen'] == 'ok' and st['paint'] == [] and st['tune'] == dict(ambient=TUNE) and st['usual'] == dict(ambient=dict(lift=50, vivid=40, smooth=30)) and st['areas'] == L.SCREEN and not st['reactive'] and not st['rainbow']
    # Brightness of the layer, painted keys and an effect of key presses work on it as on any other base.
    s.set(gains=dict(ambient=50), mask=dict(on=True, keys={'3': '#0000ff'})); until(lambda: frame()[:3] == bytes((0, 128, 0))); assert frame()[9:12] == bytes((0, 0, 255))
    s.shutdown(); assert made.open_now == 0


def test_the_example_in_the_window_never_reads_the_screen(rig, monkeypatch):
    s = rig.s; s.screen.source = Made(lambda: pytest.fail('the screen was read')); art = L.LayerArt(); assert art.ambient is None
    film = L.mix_demo(['ambient', 'flash'], art, 100); assert len(set(film)) > 100 and s.screen._thread is None
    whole = L.turn('ambient', art); assert L.show('ambient', art, 0, 100) == L.show('ambient', art, whole, 100)


def test_only_the_real_program_may_open_the_screen(monkeypatch):
    seen = []; monkeypatch.setattr(W, 'LightService', lambda *a, **k: seen.append(k) or L.LightService(*a, **k))
    api = W.Boog75Api(type('Driver', (), {})()); assert seen == [dict(screen=None)] and api._light.screen.source is None
    assert api._light.screen.colours(TUNE) == [(0, 0, 0)] * 81 and api._light.screen._thread is None


def test_2_3_0_can_read_the_file(tmp_path):
    """It drops the brightness of all layers, or all that is new in 2.3.0, if it meets a name it does not know there."""
    known, p = set(L.SCENES) - set(S.SINCE_2_4), L.Prefs(tmp_path / 'e.json')
    for scenes, before, older in ((['ambient', 'stars', 'trail'], ['plasma', 'stars', 'trail'], ['noise', 'trail']), (['heat', 'ambient'], ['heat', 'plasma'], ['heat', 'noise']), (['fire'], ['fire'], ['noise'])):
        p.update(scene=scenes[0], extra=scenes[1:], tune=dict(ambient=dict(vivid=70), fire=dict(speed=80)), paint=own('matrix', '#010203', '#040506'), gains=dict(ambient=35, fire=60))
        raw = json.loads(p.path.read_text()); assert raw['v23']['scenes'] == before and raw['v21']['scenes'] == older and raw['v24'] == dict(scenes=scenes, tune=dict(ambient=dict(vivid=70, smooth=30)), gains=dict(ambient=35))
        assert raw['gains'] == dict(fire=60) and {*raw['v23']['tune'], *raw['v23']['paint'], *raw['tune'], *raw['paint'], *raw['paint_new'], *raw['gains'], raw['scene'], *raw['extra'], *raw['extra_new']} <= known
        d = L.Prefs(p.path).data; assert L.chosen(d) == scenes and d == p.data and d['gains'] == dict(ambient=35, fire=60)
    del raw['v24'], raw['v25']; p.path.write_text(json.dumps(raw)); d = L.Prefs(p.path).data; assert L.chosen(d) == ['fire'] and d['gains'] == dict(fire=60) and d['tune']['ambient'] == dict(lift=50, vivid=40, smooth=30)       # saved by 2.3.0 in between
    for bad in (5, {}, dict(scenes=['x'], tune=5, gains={'x': 1}), dict(scenes=['ambient'] * 2)): p.path.write_text(json.dumps({**raw, 'v24': bad})); d = L.Prefs(p.path).data; assert L.chosen(d) == ['fire'] and d['gains'] == dict(fire=60)


def test_nothing_of_the_screen_is_kept(tmp_path):
    """No picture reaches a file or the journal, and the module knows no network."""
    text = (L.Path(C.__file__)).read_text(encoding='utf-8'); assert not re.search(r'(?<!\w)open\(|write_|socket|requests|urllib|base64', text)
    # Importing it touches no graphics card either: the program starts the same without the effect.
    code = "import sys; sys.path.insert(0, sys.argv[1]); import ctypes; ctypes.WinDLL = None; import boog75_screen as C; s = C.Screen(); s.colours(dict(lift=0, vivid=0, smooth=0)); print(s.state)"
    assert subprocess.run([sys.executable, '-B', '-c', code, str(L.Path(C.__file__).parent)], capture_output=True, text=True, timeout=30).stdout.strip() == 'off'


def test_a_dim_scene_is_half_as_strong_again_and_a_bright_one_stays():
    """The owner's words, 25.12.2026: "when the screen is bright as now, when it is dim half stronger"."""
    assert [C.lifted(v, .5) for v in (0, .1, .25, .4)] == [1.5] * 4 and C.lifted(.8, .5) == C.lifted(1, .5) == 1 and 1 < C.lifted(.6, .5) < 1.5 and C.lifted(.1, 0) == 1
    for share in (0, .1, .5, 1, 1.5, 2):                     # a brighter scene never comes out darker, and no step is seen
        seen = [v / 500 * C.lifted(v / 500, share) for v in range(501)]
        assert all(0 <= b - a < .0065 for a, b in zip(seen, seen[1:])) and max(seen) <= 1, share
    now = [0.0]; s = C.Screen(clock=lambda: now[0]); how = lambda lift: dict(lift=lift, vivid=0, smooth=0)
    def shows(paint, lift, i=ESC): s.take((*SIZE, dots(paint))); return s.colours(how(lift))[i]
    assert shows(lambda x, y: (60, 40, 20), 50) == pytest.approx([v * 2.25 for v in shows(lambda x, y: (60, 40, 20), 0)])            # LEDs are linear: 1.5 to the eye
    for bright in ((255, 255, 255), (230, 220, 210), (255, 40, 0)): assert shows(lambda x, y: bright, 200) == shows(lambda x, y: bright, 0)
    # One bright key in a dim scene keeps its hue and never gets more than an LED can do.
    spot = lambda x, y: (250, 125, 0) if x < 8 and y < 8 else (20, 20, 20); r, g, b = shows(spot, 200); assert r == pytest.approx(255) and b == 0 and g / r == pytest.approx(shows(spot, 0)[1] / shows(spot, 0)[0]) and shows(spot, 200, RIGHT)[0] == pytest.approx(9 * shows(spot, 0, RIGHT)[0])
    assert shows(lambda x, y: (0, 0, 0), 200) == [0, 0, 0]


def test_dots_of_an_area_lie_inside_it():
    r = random.Random(5)
    for w, h in ((3840, 2160), (2560, 1440), (1920, 1080), (1366, 768), (1080, 1920), (3440, 1440), (60, 33), (1, 1)):
        for _ in range(400):
            x, y = r.random() * .998, r.random() * .998; a = (x, y, min(1, x + .002 + r.random() ** 3), min(1, y + .002 + r.random() ** 3))
            level, left, top, right, bottom = C.cut(w, h, a); n = 2 ** level
            assert 0 <= left < right <= max(1, w >> level) and 0 <= top < bottom <= max(1, h >> level) and right - left <= C.AREA_W and bottom - top <= C.AREA_H
            for low, high, first, last, whole in ((a[0] * w, a[2] * w, left, right, w), (a[1] * h, a[3] * h, top, bottom, h)):
                if last - first > 1: assert first * n >= low - .02 * n and last * n <= high + .02 * n
            wide, tall = (a[2] - a[0]) * w, (a[3] - a[1]) * h                                              # a thin bar keeps some dots
            if tall >= 20: assert bottom - top >= 2, (w, h, a)
            if wide >= 20 and tall <= 1000: assert right - left >= 2, (w, h, a)
    assert C.cut(3840, 2160, (.05, .9, .15, .909)) == (2, 48, 486, 144, 490)                                                             # a health bar of 384 x 19 dots


def test_a_pixel_of_the_picture():
    """One dot chosen in the window: exactly the dot of the picture that was clicked, on every size of screen (boog75-areas.jsx, `around`)."""
    r = random.Random(6); half = .00051
    def around(n, size): c = min(1 - half, max(half, (n + .5) / size)); return c - half, c + half
    for w, h in ((3840, 2160), (2560, 1440), (1920, 1080), (1366, 768), (1080, 1920), (3440, 1440), (60, 33)):
        level = C.shrunk(w); a, b = w >> level, h >> level; assert a <= C.WINDOW_W and (level == 0 or w >> level - 1 > C.WINDOW_W)
        for x, y in [(0, 0), (a - 1, b - 1), (0, b - 1), (a - 1, 0)] + [(r.randrange(a), r.randrange(b)) for _ in range(500)]:
            (x0, x1), (y0, y1) = around(x, a), around(y, b)
            box, = [v['box'] for v in L.check_areas(L.check_areas(areas(dict(keys=[1], box=[x0, y0, x1, y1]))))['list']]              # as kept in the file, and read again
            assert C.cut(w, h, box) == (level, x, y, x + 1, y + 1), (w, h, x, y)
    # All its keys show its colour, whatever `one` says. What is beside it does not matter.
    now = [0.0]; s = C.Screen(clock=lambda: now[0]); (x0, x1), (y0, y1) = around(20, 60), around(7, 33); rows = dots(lambda x, y: (0, 255, 0) if (x, y) == (20, 7) else (255, 0, 0))
    for one in (False, True):
        plan = C.Plan(areas(dict(keys=[1, 2, 12, 57], box=[x0, y0, x1, y1], one=one), rest=False)); s.take((*SIZE, rows), [part(rows, b) for b in plan.boxes], plan)
        out = [tuple(round(v) for v in c) for c in s.colours(TUNE, plan)]; assert {out[k] for k in (1, 2, 12, 57)} == {(0, 255, 0)} and out[45] == (0, 0, 0)


def test_an_area_is_stretched_over_its_keys():
    """A health bar on F1 to F12: red as far as it is full. The other keys show the whole screen, or nothing."""
    f = list(range(1, 13)); box = [10 / 60, 20 / 33, 34 / 60, 22 / 33]; now = [0.0]; s = C.Screen(clock=lambda: now[0]); red, grey = (255, 0, 0), (0, 0, 255)
    def film(full): return dots(lambda x, y: ((255, 0, 0) if x < 10 + 24 * full else (0, 0, 0)) if 10 <= x < 34 and 20 <= y < 22 else grey)
    def show(plan, full): rows = film(full); s.take((*SIZE, rows), [part(rows, b) for b in plan.boxes], plan); return [tuple(round(v) for v in c) for c in s.colours(TUNE, plan)]
    plan = C.Plan(areas(dict(keys=f, box=box))); assert plan.boxes == [tuple(box)]
    for full in (1, .75, .5, .25, 0):
        lit = [show(plan, full)[k] for k in f]; assert sum(c[0] for c in lit) / 255 == pytest.approx(12 * full, abs=.8) and [c[0] for c in lit] == sorted((c[0] for c in lit), reverse=True) and all(c[2] == 0 for c in lit), full
    out = show(plan, 1); assert out[ESC] == out[SPACE] == grey
    out = show(C.Plan(areas(dict(keys=f, box=box), rest=False)), 1); assert out[1] == red and out[ESC] == out[SPACE] == (0, 0, 0)
    out = show(C.Plan(areas(dict(keys=f, box=box, one=True))), .5); assert {out[k] for k in f} == {out[1]} and out[1][0] == pytest.approx(128, abs=2)        # one colour for all
    out = show(C.Plan(areas(dict(keys=[75], box=box))), 1); assert out[75] == red
    # Ten at once, each with its own place, and unfinished ones are left out.
    many = areas(*[dict(keys=[i], box=[i / 10, 0, i / 10 + .1, 1]) for i in range(10)]); plan = C.Plan(many); rows = dots(lambda x, y: (25 * (x // 6), 0, 0)); s.take((*SIZE, rows), [part(rows, b) for b in plan.boxes], plan)
    assert [round(c[0]) for c in s.colours(TUNE, plan)[:10]] == [C.SQUARE[25 * i] for i in range(10)]
    assert C.Plan(areas(dict(keys=[3]), dict(box=box))).boxes == []


def test_areas_of_a_dim_game_are_as_strong_as_the_rest():
    """The boost follows the whole screen, also if the other keys are dark."""
    s = C.Screen(clock=lambda: 0.0); rows = dots(lambda x, y: (100, 0, 0) if x < 6 and y < 3 else (20, 20, 20)); plan = C.Plan(areas(dict(keys=[1, 2], box=[0, 0, .1, 3 / 33]), rest=False)); s.take((*SIZE, rows), [part(rows, plan.boxes[0])], plan)
    assert s.colours(dict(TUNE, lift=50), plan)[1][0] == pytest.approx(2.25 * C.SQUARE[100]) and s.colours(TUNE, plan)[1][0] == C.SQUARE[100]


def test_areas_are_checked_and_kept(tmp_path):
    p = L.Prefs(tmp_path / 'e.json'); good = areas(dict(name='Health', keys=[3, 1, 2], box=[0, .5, 1, .75]), dict(keys=[80], one=True), rest=False); p.update(areas=good)
    d = L.Prefs(p.path).data['areas']; assert d == p.data['areas'] == areas(dict(name='Health', keys=[1, 2, 3], box=[0.0, .5, 1.0, .75]), dict(keys=[80], one=True), rest=False)
    ok = good['list'][0]
    for bad in (5, None, {}, dict(good, x=1), dict(good, on=1), dict(good, rest=None), dict(good, list=5), dict(good, list=[{}]), areas(*[{}] * 11), areas(dict(ok, x=1)), areas(dict(ok), dict(ok)), areas(dict(ok, keys=[1, 1])), areas(dict(ok, keys=[81])),
                areas(dict(ok, keys=[True])), areas(dict(ok, keys='12')), areas(dict(ok, one=1)), areas(dict(ok, name=5)), areas(dict(ok, name='x' * 17)), areas(dict(ok, box=[0, 0, 1])), areas(dict(ok, box=[.5, 0, .5, 1])), areas(dict(ok, box=[0, 0, 1, 1.1])),
                areas(dict(ok, box=[0, 0, float('nan'), 1])), areas(dict(ok, box=[0, 0, '1', 1])), areas(dict(ok, box=[.6, 0, .5, 1]))):
        with pytest.raises(ValueError): p.update(areas=bad)
    assert L.Prefs(p.path).data['areas'] == d
    raw = json.loads(p.path.read_text()); raw['areas']['list'][0]['keys'] = [99]; p.path.write_text(json.dumps(raw)); assert L.Prefs(p.path).data == {**p.data, 'areas': L.SCREEN}       # a damaged part does no harm to the rest


def test_the_keyboard_shows_an_area_chosen_in_the_window(rig, tmp_path, monkeypatch):
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path / 'api'); api = W.Boog75Api(rig.d); s = api._light; s.start_thread = lambda: None
    film = [dots(lambda x, y: (255, 0, 0) if x < 30 else (0, 0, 255))]; made = Made(lambda: film.pop() if film else None)          # after the first picture nothing on the screen changes
    s.screen.source = made; s.screen.EVERY_S = .001; s.screen.clock = time.monotonic
    assert api.light_set({'scenes': ['ambient'], 'level': 100, 'sleep': 0, 'tune': {'ambient': TUNE}})['ok']
    def frame(): f = s._picture(('ambient',), dict(ambient=0))[0]; return f[3 * LEFT:3 * LEFT + 3], f[3 * RIGHT:3 * RIGHT + 3]
    red, blue = b'\xff\0\0', b'\0\0\xff'; until(lambda: frame() == (red, blue))
    r = api.light_set({'areas': areas(dict(keys=[LEFT], box=[.6, .1, .9, .9]))}); assert r['ok'] and r['light']['areas']['list'][0]['keys'] == [LEFT]; until(lambda: frame() == (blue, blue))
    api.light_set({'areas': areas(dict(keys=[RIGHT], box=[.1, .1, .4, .9]), rest=False)}); until(lambda: frame() == (bytes(3), red))
    api.light_set({'areas': areas(dict(keys=[RIGHT], box=[.1, .1, .4, .9]), on=False)}); until(lambda: frame() == (red, blue))
    assert not api.light_set({'areas': 5})['ok']; s.shutdown(); assert made.open_now == 0


def test_a_picture_for_the_window(rig, tmp_path, monkeypatch):
    """Only on request, after the chosen time, also with the effect off. It is not kept in the program."""
    from PIL import Image
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path / 'api'); api = W.Boog75Api(rig.d); s = api._light.screen
    assert api.light_screen(0) == {'ok': False, 'error': 'No picture of the screen'} and s._thread is None                         # no real screen in the tests
    for bad in (1, -1, 'x', None, 3600): assert not api.light_screen(bad)['ok']
    s.source = Made(lambda: dots(lambda x, y: (255, 0, 0) if x < 30 else (0, 0, 255))); s.EVERY_S, s.REST_S = .002, .1; s.clock = time.monotonic
    r = api.light_screen(0); assert r['ok'] and (r['width'], r['height']) == SIZE; head, _, data = r['picture'].partition(','); assert head == 'data:image/jpeg;base64'
    im = Image.open(io.BytesIO(base64.b64decode(data))); assert im.size == SIZE and im.getpixel((5, 5))[0] > 200 > 60 > im.getpixel((5, 5))[2] and im.getpixel((55, 30))[2] > 200
    assert s._want is None; until(lambda: s._thread is None); assert s.source.open_now == 0 and not list(tmp_path.rglob('*.jp*g'))
    waited = []; monkeypatch.setattr(s._quit, 'wait', lambda t=None: waited.append(t) or True); assert not api.light_screen(5)['ok'] and waited == [5]        # the program ends meanwhile
    s = C.Screen(Made(lambda: C.Lost('gone'))); s.PICTURE_S, s.AGAIN_S = .2, (.01,); assert s.picture(0) is None; s.close()


def test_2_4_0_can_read_the_file(tmp_path):
    """It drops vividness and smoothness if it meets the new slider beside them."""
    p = L.Prefs(tmp_path / 'e.json'); p.update(scene='ambient', tune=dict(ambient=dict(lift=120, vivid=100, smooth=50)), areas=areas(dict(keys=[1], box=[0, 0, 1, 1])))
    raw = json.loads(p.path.read_text()); assert raw['v24']['tune'] == dict(ambient=dict(vivid=100, smooth=50)) and raw['v25'] == dict(tune=dict(ambient=dict(lift=120)))
    assert L.Prefs(p.path).data == p.data and p.data['tune']['ambient'] == dict(lift=120, vivid=100, smooth=50)
    del raw['v25'], raw['areas']; p.path.write_text(json.dumps(raw)); d = L.Prefs(p.path).data; assert d['tune']['ambient'] == dict(lift=50, vivid=100, smooth=50) and d['areas'] == L.SCREEN and L.chosen(d) == ['ambient']      # the owner's settings of 2.4.0
    for bad in (5, {}, dict(tune=5), dict(tune=dict(ambient=dict(lift=999)))): p.path.write_text(json.dumps({**raw, 'v25': bad})); assert L.Prefs(p.path).data == d
