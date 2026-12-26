"""2.6.0: places of "Orbit", and the light of a press that lasts until the release (owner, 25.12.2026).
2.11.0: the shape of "Cross" and "Orbit", and a key that is held at Win+L (owner, 26.12.2026)."""
import json
import pytest
import boog75_keys as K
import boog75_light as L
from test_boog75_light import cells, own, raw_key, rig, titles  # noqa: F401  rig is a fixture

HELD = ('flash', 'ripple', 'reveal', 'trail', 'cross', 'splash', 'lightning')


def art(**more): return L.LayerArt(**more)


def lit(frame): return {i for i, c in enumerate(cells(frame)) if max(c)}


# ---- Orbit --------------------------------------------------------------------
def test_every_key_has_a_circle_of_its_neighbours():
    art()
    for key in range(81):
        steps = L.around(key); near = [k for keys in steps for k in keys]
        assert len(steps) == 8 and key not in near and len(set(near)) == len(near) >= 2, key
        x, y = L.LayerArt._centres[key]
        for step, keys in enumerate(steps):             # clockwise from the upper left, nothing far away
            for k in keys:
                a, b = L.LayerArt._centres[k]; reach = L.LayerArt._extra[k] + L.LayerArt._extra[key] + 1.8 * L.KEY_PITCH
                assert abs(a - x) < reach and abs(b - y) < 1.8 * L.KEY_PITCH and (b < y - 5 if step < 3 else abs(b - y) < 5 if step in (3, 7) else b > y + 5) and (step != 3 or a > x) and (step != 7 or a < x), (key, step, k)
    assert L.around(47) == tuple((k,) for k in (31, 32, 33, 48, 62, 61, 60, 46))          # as "WASD orbit" had it
    assert L.around(75) == ((61, 62), (63, 64, 65), (66, 67), (76,), (), (), (), (74,))        # Space: all that lie on it, X too, as much to the left as to the right
    assert L.around(48) == tuple((k,) for k in (32, 33, 34, 49, 63, 62, 61, 47))              # D: C is below it, X and V in the corners


def test_a_cross_runs_along_the_column_of_one_finger():
    art(); C, X = L.LayerArt._centres, L.LayerArt._extra
    assert L.column(48) == {3, 18, 33, 62, 75} and L.column(47) == {2, 17, 32, 61, 75} and L.column(46) == {1, 16, 31, 60, 74}       # D: F3 3 E C Space. X belongs to S
    assert L.column(54) == {8, 24, 39, 68, 76} and L.column(75) == {*range(2, 9), *range(17, 24), *range(32, 39), *range(47, 54), *range(61, 68)}      # L; Space: seven columns side by side
    row = [next(i for i, r in enumerate(L._ROWS) if k in r) for k in range(81)]
    for key in range(81):
        line = L.column(key)
        assert key not in line and not any(row[k] == row[key] for k in line)
        for i, r in enumerate(L._ROWS):
            here = sorted(k for k in line if k in r)
            assert here == list(range(here[0], here[-1] + 1)) if here else i == row[key] or row[key] == 4 or i == 4, (key, i)       # no holes, and a gap only where there is no key
            if i != row[key] and X[key] < 1 and i < 5: assert len(here) <= 1, (key, i)                                              # an ordinary key never lights two in one row
        # From row to row the line steps aside by half a key at most: it leans, but does not jump. Long keys have their middle elsewhere.
        way = [k for k in sorted({*line, key}) if X[k] < 1 and X[key] < 1]
        for a, b in zip(way, way[1:]):
            if row[b] - row[a] == 1: assert abs(C[a][0] - C[b][0]) <= 19.1, (key, a, b)
    f = film('cross', lambda n: [48], {0: 48}, 61); assert lit(f[60]) == {*range(45, 59), *L.column(48)}


def test_circles_around_up_to_ten_keys():
    one = [L.render('orbit', n, 100) for n in range(24)]; assert one == [L.render('orbit', n, 100, None, [47]) for n in range(24)]
    ten = [47, 53, 71, 75, 0, 14, 80, 5, 36, 57]
    for n in range(24):
        whole = cells(L.render('orbit', n, 100, None, ten)); parts = [cells(L.render('orbit', n, 100, None, [k])) for k in ten]
        assert whole == [tuple(map(max, *c)) for c in zip(*parts)] and all(max(whole[k]) for k in ten)
        assert lit(L.render('orbit', n, 100, [0, 255, 0], ten)) == lit(L.render('orbit', n, 100, None, ten))
        assert not any(L.render('orbit', n, 100, None, []))
    for bad in ([1] * 2, [81], [-1], [True], ['1'], list(range(11)), (1, 2), None, 5, {}):
        with pytest.raises(ValueError): L.check_orbits(bad)


def test_the_window_sets_the_places(rig, tmp_path):
    s = rig.s; s.set(enabled=True, scene='orbit', level=100); a = s._picture('orbit', 3)[0]; assert 47 in lit(a) and 75 not in lit(a)
    s.set(orbits=[75, 0]); b = s._picture('orbit', 3)[0]; assert b == L.render('orbit', 3, 100, None, [75, 0]) and {75, 0} <= lit(b) and 47 not in lit(b)
    assert s.status()['orbits'] == [75, 0] and L.Prefs(s.prefs.path).data['orbits'] == [75, 0] and L.Prefs.DEFAULT['orbits'] == [47]
    with pytest.raises(ValueError): s.set(orbits=list(range(11)))
    raw = json.loads(s.prefs.path.read_text()); s.prefs.path.write_text(json.dumps({**raw, 'orbits': [99]})); d = L.Prefs(s.prefs.path).data; assert d['orbits'] == [47] and d['scene'] == 'orbit'
    assert titles('en')['orbit'] == 'Orbit' and titles('ru')['orbit'] == 'Орбита'


# ---- the light lasts while the key is down ------------------------------------
def film(name, held, presses, frames, below=(), **more):
    """`held` tells the keys that are down at a frame, `presses` are frame -> key."""
    m, names, out = L.Mix(), L.in_order([*below, name]), []; a = art(tune={name: dict(hold=True, base=0, **more)})
    for n in range(frames): out.append(m.draw(names, a, dict.fromkeys(names, n), 100, None, [(n, True, [presses[n]])] if n in presses else [], down=held(n))[0])
    return out


@pytest.mark.parametrize('name', HELD)
def test_light_stays_until_the_release_and_goes_with_it(name):
    f = film(name, lambda n: [47] if 2 <= n < 150 else [], {2: 47}, 160)
    assert not any(f[1]) and all(max(cells(x)[47]) >= 70 for x in f[2:150]) and not any(map(any, f[150:]))
    if name in ('flash', 'cross', 'lightning'): assert len(set(f[30:150])) == 1                 # it stands still
    if name in ('ripple', 'splash'): assert len(set(f[30:150])) > 3                             # it goes on running
    if name == 'cross': assert set(range(45, 59)) <= lit(f[60]) and not {0, 31, 80} & lit(f[60])
    if name == 'splash': assert len(lit(f[60])) == 81
    if name == 'ripple':
        far = [max(cells(x)[57]) for x in f[20:150]]; assert max(far) > 200 and min(far) < 40 and sum(a < 40 <= b for a, b in zip(far, far[1:])) >= 15       # ring after ring
    # The usual light is over long before.
    m, a = L.Mix(), art(tune={name: dict(base=0)}); g = [m.draw((name,), a, {name: n}, 100, None, [(n, True, [47])] if n == 2 else [], down=[47])[0] for n in range(40)]
    assert any(g[2]) and not any(g[39])


@pytest.mark.parametrize('name', HELD)
def test_taps_several_keys_and_a_change_of_the_way(name):
    tap = film(name, lambda n: [], {2: 47}, 6); assert any(tap[2]) and not any(tap[3])            # released before the first frame: still seen once
    two = film(name, lambda n: [47] * (n < 20) + [38] * (5 <= n < 30), {0: 47, 5: 38}, 40); assert all(any(x) for x in two[:30]) and not any(two[30])
    alone = film(name, lambda n: [38] if 5 <= n < 30 else [], {5: 38}, 40)
    if name in ('cross', 'flash', 'trail'): assert lit(two[25]) == lit(alone[25]) and lit(two[15]) > lit(two[25])
    again = film(name, lambda n: [47], {0: 47, 9: 47}, 30); assert any(again[29])
    # Over another effect the light below comes back at once.
    over = film(name, lambda n: [47] if n < 10 else [], {0: 47}, 14, below=['solid']); assert over[5] != over[12] == over[13] and len(set(cells(over[12]))) == 1
    # Changed in the window while a key is down, or while the usual light fades: nothing stays behind.
    m, ways = L.Mix(), [art(tune={name: dict(hold=h, base=0)}) for h in (False, True)]
    for first in (0, 1):
        for n in range(3): m.draw((name,), ways[first], {name: n}, 100, None, [(n, True, [47])] if not n else [], down=[47] if first else [])
        for n in range(30): f = m.draw((name,), ways[1 - first], {name: n}, 100)[0]
        assert not any(f), first
    # Eighty keys at once: never more lights than usual.
    for k in range(80): m.draw((name,), ways[1], {name: 0}, 100, None, [(k, True, [k])], down=range(k + 1))
    assert len(m.painters[name].waves) == L.Reactive.LIMIT and not any(m.draw((name,), ways[1], {name: 0}, 100)[0])


def test_inverted_a_held_key_keeps_it_dark():
    a = art(tune=dict(flash=dict(hold=True, inverted=True)), paint=own('flash', '#ffffff')); m = L.Mix()
    f = [cells(m.draw(('flash',), a, dict(flash=n), 100, None, [(0, True, [47])] if not n else [], down=[47] if n < 50 else [])[0]) for n in range(52)]
    assert max(f[49][47]) < 5 and f[49][80] == (255,) * 3 and f[50][47] == (255,) * 3


def watcher():
    now = [50.]; w = K.KeyWatch(lambda k: None, clock=lambda: now[0]); w._name = lambda h: 'VID_36B5&PID_2F8F'; return w, now


def test_what_is_held_and_a_release_that_never_came():
    w, now = watcher(); feed = lambda make, up=0: w.feed(K.parse(raw_key(make, up)))
    assert w.held() == []; feed(0x11); feed(0x1E); assert w.held() == [32, 46]
    for _ in range(100): now[0] += .5; feed(0x1E)                                              # A repeats, W does not
    assert w.held() == [32, 46]; feed(0x1E, 1); now[0] += 30; assert w.held() == [32]           # nothing repeats after a release
    now[0] += 31; assert w.held() == []                                                        # a minute of silence: missed
    feed(0x1E); feed(0x1E, 1); feed(0x11, 1); feed(0x26); assert len(w.held()) == 1
    now[0] += 1.9; assert w.held(); now[0] += .2; assert w.held() == []                         # Win+L: L would have repeated


def test_a_key_held_at_the_lock_screen_is_let_go():
    said = []; w, now = watcher(); w.on_release = lambda k: said.append(k); codes = []; w.on_code = lambda c, on: codes.append((c, on)); away = [False]; w._away = lambda: away[0]
    feed = lambda make, up=0: w.feed(K.parse(raw_key(make, up)))
    # D stays down. Win and L are let go before Windows locks, then nothing of D is ever told: it does not repeat, and the last event was a release.
    feed(0x20); feed(0x5B, 2); feed(0x26); feed(0x26, 1); feed(0x5B, 3); now[0] += 10; w.look(); assert w.held() == [48] and said == [54, 73]
    away[0] = True; w.look(); assert w.held() == [] and said == [54, 73, 48] and codes[-1] == (0x44, False); w.look(); assert len(said) == 3
    away[0] = False; feed(0x1C, 1); now[0] += .1; assert w.held() == []; feed(0x20); assert w.held() == [48]; feed(0x20, 1); assert said[-1] == 48       # Enter of the password, then D again


def test_how_the_lock_screen_is_seen():
    class User:
        desk, name, closed = 7, 'Default', 0
        def OpenInputDesktop(self, *a): K.C.set_last_error(0 if self.desk else self.error); return self.desk
        def GetUserObjectInformationW(self, desk, what, out, size, need): out.value = self.name; return 1
        def CloseDesktop(self, desk): self.closed += 1
    w, now = watcher(); u = w._user = User(); locked = [False]; w._locked = lambda: locked[0]
    assert w._away() is False and u.closed == 1; locked[0] = True; assert w._away() is True; locked[0] = False
    u.name = 'Winlogon'; assert w._away() is True and u.closed == 3; u.desk, u.error = 0, 5; assert w._away() is True; u.error = 6; assert w._away() is False       # an odd error is not a lock


def test_the_service_follows_the_keyboard(rig):
    s = rig.s; s.set(enabled=True, scene='cross', level=100, tune=dict(cross=dict(hold=True))); w = K.KeyWatch(s._pressed, clock=rig.clock, on_release=s._released); w._name = lambda h: 'VID_36B5&PID_2F8F'; s.keys = w
    feed = lambda make, up=0: w.feed(K.parse(raw_key(make, up)))
    def step(n=1):
        for _ in range(n): rig.clock.now += .075; f = s._picture('cross', 0)[0]
        return f
    assert not any(step()); feed(0x11); assert 32 in lit(step())
    for _ in range(80): feed(0x11); assert 32 in lit(step())                                   # six seconds with repeats
    feed(0x11, 1); assert not any(step())
    feed(0x11); feed(0x11, 1); assert 32 in lit(step()) and not any(step())                     # a tap between two frames
    feed(0x11); step(5); assert any(step(15)) and not any(step(10))                             # locked with the key down: dark after two seconds
    w._away = lambda: True; feed(0x11, 1); feed(0x11); feed(0x26); feed(0x26, 1); assert any(step(40)); w.look(); assert not any(step())     # the lock screen came while W was down
    # A pause of the light, e.g. while settings are written: the release was in it.
    feed(0x11, 1); feed(0x11); assert any(step()); feed(0x11, 1); rig.clock.now += 5; s._presses.clear(); assert not any(step())
    s.set(tune=dict(cross=dict(hold=False))); feed(0x11); s.keys = None; assert any(step()) and not any(step(30))      # the usual light asks nobody what is held


def test_a_key_set_to_two_places_and_an_ordinary_symbol(rig):
    from test_boog75_light import SHARED
    s = rig.s; rig.d.keymap_seen = SHARED; s.set(enabled=True, scene='flash', level=100, tune=dict(flash=dict(hold=True))); down = [57]; s.keys.held = lambda: down
    s._pressed(57)
    for _ in range(30): f = s._picture('flash', 0)[0]
    assert {43, 57} <= lit(f); down.clear(); assert not any(s._picture('flash', 0)[0])


def test_older_programs_read_the_file(tmp_path):
    """2.5.3 and older drop all parameters of all effects if they meet one they do not know."""
    p = L.Prefs(tmp_path / 'e.json'); p.update(scene='cross', extra=['flash'], tune=dict(cross=dict(hold=True, spread=150), flash=dict(hold=True, fade=80)))
    raw = json.loads(p.path.read_text()); assert 'hold' not in json.dumps({k: v for k, v in raw.items() if k != 'v26'}) and raw['tune']['flash']['fade'] == 80 and raw['v23']['tune']['cross']['spread'] == 150
    assert raw['v26'] == dict(tune={k: dict(hold=k in ('cross', 'flash')) for k in HELD}) and L.Prefs(p.path).data == p.data and p.data['tune']['cross']['hold'] is True
    del raw['v26']; p.path.write_text(json.dumps(raw)); d = L.Prefs(p.path).data; assert d['tune']['cross'] == dict(hold=False, spread=150, fade=100, base=0, inverted=False)       # saved by 2.5.3 in between
    for bad in (5, {}, dict(tune=5), dict(tune=dict(cross=dict(hold=1))), dict(tune=dict(comet=dict(hold=True)))): p.path.write_text(json.dumps({**raw, 'v26': bad})); assert L.Prefs(p.path).data == d


def test_example_in_the_window_shows_both_ways():
    for name in HELD:
        for doc in (dict(base=0), dict(base=30)):
            usual, held = (L.reactive_demo(name, art(tune={name: dict(doc, hold=h)}), 60) for h in (False, True)); assert len(usual) == len(held) and usual != held
            assert len(L.mix_demo([name], art(tune={name: dict(doc, hold=True)}), 60)) >= 40
        assert not L.TUNE[name]['hold'][0]
    assert {k for k, t in L.TUNE.items() if 'hold' in t} == set(HELD)
