"""2.7.0 and 2.8.0: the light of a press in the colours of the base, or of any other one (owner, 25.12.2026)."""
import json
import pytest
import boog75_light as L
from test_boog75_light import cells, rig  # noqa: F401  rig is a fixture

BASES = ('wave', 'spiral', 'solid', 'cycle', 'plasma', 'fire')
PRESSED = [k for k in L.BASED if k != 'scan']
KEY = 47


def art(names, rest=12, **more): return L.LayerArt(based=dict(rest=rest, list=list(names)), **more)


def play(names, a, frames=6, press=2, key=KEY, level=100):
    """Frames of a mix, the key goes down to the bottom at frame `press` and stays there."""
    m, names, out = L.Mix(), L.in_order(names), []
    for n in range(frames):
        row = [254] * 81
        if press is not None and n >= press: row[key] = 40
        out.append(m.draw(names, a, dict.fromkeys((*names, *L.lenders(names, a)), n), level, row, [(n, True, [key])] if n == press else [], down={key} if n >= (press or 0) else ())[0])
    return out


def near(a, b, by=1): return all(abs(x - y) <= by for x, y in zip(a, b))
def bright(got, whole, share=.92): return all(v * share - 2 <= g <= v + 2 for g, v in zip(got, whole))     # "Magnetic" gives .94 at the bottom


@pytest.mark.parametrize('base', BASES)
@pytest.mark.parametrize('name', PRESSED)
def test_a_press_shows_the_base_in_its_own_colours(base, name):
    a = art([name], tune={name: dict(hold=True)} if 'hold' in L.TUNE[name] else {}); alone = play([base], a, press=None)
    seen = play([base, name], a)
    for n in (0, 1): assert near(seen[n], L.scaled(alone[n], .12)), 'the base is dim while nothing is pressed'
    whole = [cells(f)[KEY] for f in alone]; got = [cells(f)[KEY] for f in seen]
    assert any(bright(got[n], whole[n]) for n in range(2, 6)), (got, whole)
    for n in range(2, 6):                       # nowhere another colour: between the dim base and the full one
        for g, b in zip(cells(seen[n]), cells(alone[n])): assert all(int(v * .12) - 2 <= w <= v + 2 for v, w in zip(b, g)), (n, g, b)


@pytest.mark.parametrize('rest', (0, 40, 100))
def test_the_rest_of_the_base_is_adjustable(rest):
    a = art(['ripple', 'reveal'], rest); alone = play(['spiral'], a, press=None); seen = play(['spiral', 'ripple', 'reveal'], a)
    assert near(seen[0], L.scaled(alone[0], rest / 100)) and (rest < 100 or all(near(x, y) for x, y in zip(seen, alone)))


def test_the_scanner_is_a_window_into_the_base():
    a = art(['scan']); alone = cells(play(['wave'], a, 1, None)[0]); seen = cells(play(['wave', 'scan'], a, 1, None)[0])
    full = [i for i in range(81) if near(seen[i], alone[i])]; dim = [i for i in range(81) if near(seen[i], [v * .12 for v in alone[i]])]
    assert 3 <= len(full) <= 12 and len(dim) > 55


def test_brightness_of_the_layers():
    plain, a = art(['trail']), art(['trail'], gains={'solid': 50, 'trail': 50}); whole = max(play(['solid'], plain, 1, None)[0])
    seen = play(['solid', 'trail'], a); assert abs(max(seen[0]) - whole * .06) <= 1
    assert abs(max(cells(seen[3])[KEY]) - whole * (.5 + .5 * .06)) <= 25              # half of the full base, the dim one through it


def test_nothing_changes_without_a_base_inverted_or_when_not_chosen():
    for name in PRESSED:
        assert play([name], art([name])) == play([name], art([])), name
        assert play(['wave', name], art([])) == play(['wave', name], L.LayerArt()), name
        if 'inverted' in L.TUNE[name]:
            t = {name: dict(inverted=True)}; assert play(['wave', name], art([name], tune=t)) == play(['wave', name], art([], tune=t)), name
    for name in set(L.SCENES) - set(L.BASED): assert not L.from_base(name, L.in_order({'wave', name}), art(L.BASED))
    assert set(L.BASED) <= set(L.SCENES) and not set(L.BASED) & set(L.BOARD)


def test_keys_painted_by_hand():
    a = art(['reveal'], mask=dict(on=True, keys={'0': '#ff0000', str(KEY): '#00ff00'})); alone = cells(play(['wave'], art([]), 3, None)[2]); seen = [cells(f) for f in play(['wave', 'reveal'], a, press=2)]
    assert seen[0][0] == (255, 0, 0) and seen[0][KEY] == (0, 255, 0) and near(seen[2][KEY], alone[KEY], 2)
    # All 81 keys are painted: the painting is the base, whether another one lies below it or not.
    every = dict(on=True, keys={str(i): '#ff0000' if i % 2 else '#0000ff' for i in range(81)}); want = [(255, 0, 0) if i % 2 else (0, 0, 255) for i in range(81)]
    for below in ([], ['wave']):
        for gains in ({}, {'paint': 40}):
            seen = [cells(f) for f in play([*below, 'pressure'], art(['pressure'], mask=every, gains=gains))]; share = .12 * gains.get('paint', 100) / 100
            assert all(near(c, [v * share for v in w]) for c, w in zip(seen[0], want)) and near(seen[3][KEY], want[KEY], 2), (below, gains)


def test_the_setting_is_checked_and_kept(rig):
    s = rig.s; assert s.status()['based'] == dict(rest=12, list=[]) == L.Prefs.DEFAULT['based'] and s.status()['given'] == {}
    s.set(enabled=True, scenes=['wave', 'ripple'], level=100, based=dict(rest=30, list=['flash', 'ripple'])); d = s.status()
    assert d['given'] == {'ripple': 'wave'} and d['based'] == dict(rest=30, list=['ripple', 'flash']) == L.Prefs(s.prefs.path).data['based']
    names = L.in_order(d['scenes']); a = s._picture(names, dict.fromkeys(names, 0))[0]; assert near(a, L.scaled(L.background('wave', s._own_art(), 0, 100), .3))
    s.set(based=dict(rest=0, list=['ripple'])); assert not any(s._picture(names, dict.fromkeys(names, 0))[0])
    for bad in (dict(rest=12), dict(rest=101, list=[]), dict(rest=True, list=[]), dict(rest=1., list=[]), dict(rest=1, list=['heat']), dict(rest=1, list=[1]), dict(rest=1, list=None), [], None):
        with pytest.raises(ValueError): s.set(based=bad)
    raw = json.loads(s.prefs.path.read_text()); s.prefs.path.write_text(json.dumps({**raw, 'based': dict(rest=500, list=[])})); d = L.Prefs(s.prefs.path).data; assert d['based'] == L.FROM_BASE and d['scene'] == 'wave'
    s.set(scenes=['solid', 'reveal']); assert s.status()['given'] == {} and s.status()['rainbow']
    s.set(based=dict(rest=12, list=['reveal'])); assert s.status()['given'] == {'reveal': 'solid'} and not s.status()['rainbow']


def test_the_window_shows_it(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path)); monkeypatch.setenv('HOME', str(tmp_path)); monkeypatch.setenv('USERPROFILE', str(tmp_path))
    import boog75_web as W
    a = W.Boog75Api()
    try:
        r = a.light_set({'scenes': ['solid', 'flash'], 'level': 100, 'based': dict(rest=20, list=['flash'])}); assert r['ok'] and r['light']['given'] == {'flash': 'solid'}
        frames = [cells(bytes.fromhex(f)) for f in a.light_preview(['solid', 'flash'], 100)['frames']]; full = max(frames[0][0]) / .2
        assert max(frames[0][0]) == min(max(c) for c in frames[0]) and max(max(c) for f in frames for c in f) == pytest.approx(full, abs=4)
        assert not a.light_set({'based': dict(rest=-1, list=[])})['ok']
    finally: a._light.shutdown()


# ---- 2.8.0: another base may give the colours ------------------------------
@pytest.mark.parametrize('giver', L.BOARD)
def test_every_base_can_give_its_colours(giver):
    """The base that is on stays as bright as it was, a press shows the other one."""
    on = 'solid' if giver != 'solid' else 'wave'; free = art([]); under, whole = play([on], free, press=None), play([giver], free, press=None)
    for name in PRESSED:
        a = art([name], tune={name: dict(hold=True)} if 'hold' in L.TUNE[name] else {}, donors={name: giver}); seen = play([on, name], a)
        assert L.from_base(name, (on, name), a) == giver and L.lenders((on, name), a) == (giver,), name
        assert seen[:2] == under[:2], name
        got = [cells(f)[KEY] for f in seen]; want = [cells(f)[KEY] for f in whole]; low = [cells(f)[KEY] for f in under]
        def share(n): return max((abs(g - u) / abs(w - u) for g, w, u in zip(got[n], want[n], low[n]) if abs(w - u) > 25), default=1)
        assert any(share(n) > .9 for n in range(2, 6)), (name, got, want, low)
        for n in range(2, 6):                   # no third colour anywhere
            for g, w, u in zip(cells(seen[n]), cells(whole[n]), cells(under[n])): assert all(min(x, y) - 2 <= v <= max(x, y) + 2 for v, x, y in zip(g, w, u)), (name, n, g, w, u)


def test_the_giver_is_on_by_itself_or_there_is_no_base():
    a = art(['ripple', 'reveal'], donors={'ripple': 'spiral'}); names = ('spiral', 'ripple', 'reveal')
    assert play(names, a) == play(names, art(['ripple', 'reveal'])) and L.lenders(names, a) == ()        # chosen by name or not, it is the base that is on
    # Two effects, two bases: only the one that gives its colours to an effect above it goes dim.
    a = art(['ripple', 'reveal'], donors={'reveal': 'plasma'}); assert L.lenders(names, a) == ('plasma',) and near(play(names, a)[0], L.scaled(play(['spiral'], a, press=None)[0], .12))
    a = art(['ripple', 'reveal'], donors={'ripple': 'fire', 'reveal': 'plasma'}); assert L.lenders(names, a) == ('plasma', 'fire') and play(names, a)[0] == play(['spiral'], a, press=None)[0]
    # No base: the keyboard is dark until a press, or dim in the same colours as "At rest" says.
    whole = play(['plasma'], art([]), press=None)
    for name in PRESSED:
        t = L.TUNE[name]
        for rest in (0, 30) if 'base' in t else (0,):
            a = art([name], tune={name: {**({'base': rest} if 'base' in t else {}), **({'hold': True} if 'hold' in t else {})}}, donors={name: 'plasma'}); seen = play([name], a)
            assert near(seen[0], L.scaled(whole[0], rest / 100)), (name, rest)
            assert any(bright(cells(seen[n])[KEY], cells(whole[n])[KEY]) for n in range(2, 6)), (name, rest)
    a = art(['scan'], tune=dict(scan=dict(base=10)), donors=dict(scan='plasma')); seen = cells(play(['scan'], a, 1, None)[0]); full = cells(whole[0])
    assert 3 <= sum(near(x, y) for x, y in zip(seen, full)) <= 14 and sum(near(x, [v * .1 for v in y]) for x, y in zip(seen, full)) > 55


def test_a_giver_and_keys_painted_by_hand():
    every = dict(on=True, keys={str(i): '#ff0000' for i in range(81)}); a = art(['pressure'], mask=every, donors=dict(pressure='wave')); want = cells(play(['wave'], art([]), press=None)[3])[KEY]
    for names in (('pressure',), ('solid', 'pressure'), ('wave', 'pressure')):      # the painting is what is seen, so it stays bright
        seen = [cells(f) for f in play(names, a)]; assert set(seen[0]) == {(255, 0, 0)} and near(seen[3][KEY], want, 2), names
    a = art(['pressure', 'ripple'], mask=every, donors=dict(pressure='wave')); assert set(cells(play(['wave', 'pressure', 'ripple'], a)[0])) == {(31, 0, 0)}      # and dim for an effect that takes its own colours


def test_a_giver_does_nothing_when_it_is_not_asked():
    for more in (dict(names=[]), dict(names=['cross'], tune=dict(cross=dict(inverted=True))) if 'inverted' in L.TUNE['cross'] else dict(names=[]), dict(names=['flash'], tune=dict(flash=dict(inverted=True)))):
        k = (more['names'] or ['flash'])[0]; a, b = art(donors={k: 'fire'}, **more), art(**{**more, 'names': []})
        assert L.lenders(('wave', k), a) == () and play(['wave', k], a) == play(['wave', k], b)


def test_the_giver_goes_on_with_its_own_step(rig):
    s = rig.s; s.set(enabled=True, scenes=['solid', 'ripple'], level=100, based=dict(rest=12, list=['ripple']), donors=dict(ripple='wave')); names = ('solid', 'ripple')
    d = s.status(); assert d['given'] == {'ripple': 'wave'} == d['donors'] == L.Prefs(s.prefs.path).data['donors'] and d['scenes'] == d['order'] == list(names)
    assert {'solid', 'wave'} <= {p['scene'] for p in d['paint']} and d['paced']                # the window sets the giver up as well
    s.session = object()
    try:
        for n in range(5): assert s._place(names)['wave'] == n; s._advance()
        assert s._names == names and set(s._steps) == {'solid', 'ripple', 'wave'}
        s.set(scenes=['wave', 'ripple']); assert s._place(('wave', 'ripple'))['wave'] == 5      # it becomes the base and goes on from the same place
    finally: s.session = None
    s.set(scenes=['solid', 'ripple']); assert s._picture(names, dict(solid=0, ripple=0))[0] == L.background('solid', s._own_art(), 0, 100)      # chosen a moment ago, has no step yet
    s.set(donors=dict(ripple='plasma')); d = s.status(); assert 'plasma' in d['tune'] and 'plasma' in d['usual'] and not d['paced'] and not d['rainbow']


def test_the_choice_of_a_giver_is_checked_and_kept(rig):
    s = rig.s; assert L.Prefs.DEFAULT['donors'] == {} == s.status()['donors']
    for bad in ({'heat': 'wave'}, {'ripple': 'comet'}, {'ripple': 'paint'}, {'ripple': None}, {'ripple': ['wave']}, {1: 'wave'}, [], None, 'wave'):
        with pytest.raises(ValueError): s.set(donors=bad)
    s.set(donors=dict(flash='ambient', scan='fire'), based=dict(rest=20, list=['scan'])); raw = json.loads(s.prefs.path.read_text())
    assert list(raw['donors']) == ['scan', 'flash'] and raw['based'] == dict(rest=20, list=['scan'])        # 2.7.0 reads `based` and does not look at the other one
    s.prefs.path.write_text(json.dumps({**raw, 'donors': dict(scan='nothing')})); d = L.Prefs(s.prefs.path).data; assert d['donors'] == {} and d['based'] == raw['based']


def test_the_screen_can_give_the_colours(rig):
    s = rig.s; s.set(enabled=True, scenes=['ripple'], level=100, based=dict(rest=12, list=['ripple']), donors=dict(ripple='ambient')); asked = []
    class Eye:
        state, resting = 'ok', False
        def colours(self, tune, plan=None): asked.append(tune); return [(0, 200, 40)] * 81
        def close(self): pass
    s.screen, s._art = Eye(), (None, None)
    assert not any(s._picture(('ripple',), dict(ripple=0, ambient=0))[0]) and len(asked) == 1       # read once in a frame, ready before the press


def test_the_window_shows_the_giver(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path)); monkeypatch.setenv('HOME', str(tmp_path)); monkeypatch.setenv('USERPROFILE', str(tmp_path))
    import boog75_web as W
    a = W.Boog75Api()
    try:
        colour = dict(solid=dict(own=True, colours=['#00ff00']))
        r = a.light_set({'scenes': ['flash'], 'level': 100, 'based': dict(rest=12, list=['flash']), 'donors': dict(flash='solid'), 'paint': colour, 'tune': dict(flash=dict(base=0))}); assert r['ok'] and r['light']['given'] == {'flash': 'solid'}
        seen = {c for f in a.light_preview(['flash'], 100)['frames'] for c in cells(bytes.fromhex(f))}; assert (0, 0, 0) in seen and max(c[1] for c in seen) > 230 and all(c[0] == c[2] == 0 for c in seen)
        assert not a.light_set({'donors': dict(flash='heat')})['ok']
    finally: a._light.shutdown()
