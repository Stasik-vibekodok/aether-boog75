"""2.10.0: assignments that are switched off, full profiles with everything in them, simple profiles beside Advanced Keys, Caps Lock. No hardware."""
import copy
import json
from pathlib import Path

import pytest
import boog75_light as L
import boog75_profile_pc as PC
from boog75_bindings import Bindings, PARKED, portable
from boog75_full_profiles import FullProfiles
from boog75_points import HALF, Points
from boog75_web import Boog75Api
from drivers.boog75 import Boog75Driver
from test_boog75_points import PointDev
from test_boog75_v161 import OPT
from test_boog75_v19 import FullDev, bind, ok, review, switch
from test_boog75_v3 import RGB

from boog75_codes import FN

W, S, A, D, F13, SPACE = 32, 47, 46, 48, 13, 75
LOOKS = (0x02, 0x5b, 0x71, 0x19, 0x36)          # the commands that only read; of 0x36 the byte 9 tells
KINDS = {'dks': OPT, 'mt': dict(target=S, hold=160, tap=65, duration=400), 'toggle': dict(target=49),
         'socd': dict(pair=[A, D], priority=0, alternative=False), 'rs': dict(pair=[A, D], priority=0, alternative=False)}
ROOT = Path(__file__).resolve().parents[1]


class Dev(PointDev, FullDev):
    def __init__(self): super().__init__(); self.firmware = 'R138'


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setattr('drivers.boog75.Path.home', lambda: tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep', lambda _: None)
    monkeypatch.setattr('boog75_points.time.sleep', lambda _: None)
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path)
    dev = Dev(); d = Boog75Driver(None, dev); d.connect = lambda: (d._gate(), dev.open())[1]
    def api():
        a = Boog75Api(d); a._points = Points(d, a._lock, tmp_path / 'points.json'); a._light.prefs = L.Prefs(tmp_path / 'effects.json')
        return a
    a = api(); ok(a.read()); a.again = api
    return dev, d, a


def managed(a): return ok(a.bindings_status())['managed']
def wrote(dev, n): return [p for p in dev.writes[n:] if p[2] not in LOOKS or p[2] == 0x36 and p[9] == 1]
def off_all(a): return portable(managed(a)['off'])


# ---- off and on again
@pytest.mark.parametrize('kind', KINDS)
def test_off_and_on_again(rig, kind):
    dev, d, a = rig; c = FullProfiles(d); plain = c.capture()
    bind(a, kind, KINDS[kind]); on, was = c.capture(), portable(managed(a)['records'])
    r = managed(a)['records'][0]; m = ok(a.bindings_switch(r['id'], False, True))['managed']
    assert not m['records'] and portable(m['off']) == was and c.capture() == plain
    a = a.again(); n = len(dev.writes); m = managed(a); assert portable(m['off']) == was and not wrote(dev, n), 'it is there after a restart'
    m = ok(a.bindings_switch(m['off'][0]['id'], True, True))['managed']
    assert not m['off'] and portable(m['records']) == was and c.capture() == on


def test_a_switch_wants_a_yes_and_a_number_that_is_there(rig):
    dev, d, a = rig; bind(a, 'mt', KINDS['mt']); n = len(dev.writes); i = managed(a)['records'][0]['id']
    for args in ((i, False, False), (i, 0, True), (99, False, True), (True, False, True), (0, True, True)):
        r = a.bindings_switch(*args); assert not r['ok'] and r['managed']['records'] and not r['managed']['off'], args
    assert not wrote(dev, n)


def test_what_stands_in_the_way_is_said(rig):
    dev, d, a = rig
    for kind in ('mt', 'socd'): bind(a, kind, KINDS[kind])
    for r in managed(a)['records']: ok(a.bindings_switch(r['id'], False, True))
    number = {r['kind']: r['id'] for r in managed(a)['off']}
    bind(a, 'toggle', dict(target=S)); bind(a, 'rs', dict(pair=[W, 33], priority=0, alternative=False)); n = len(dev.writes)
    assert 'is on for this key' in a.bindings_switch(number['mt'], True, True)['error'] and 'Only one pair' in a.bindings_switch(number['socd'], True, True)['error']
    assert not wrote(dev, n) and len(managed(a)['off']) == 2
    for r in managed(a)['records']: ok(a.bindings_remove(r['id'], True, True))
    ok(a.remap_keys([[S, 83, 66]])); n = len(dev.writes)
    assert 'Remap' in a.bindings_switch(number['mt'], True, True)['error'] and not wrote(dev, n)
    ok(a.remap_keys([[S, 66, 83]])); ok(a.bindings_switch(number['mt'], True, True)); ok(a.bindings_switch(number['socd'], True, True))
    assert {r['kind'] for r in managed(a)['records']} == {'mt', 'socd'} and not managed(a)['off']


def test_a_write_that_fails_loses_nothing(rig, monkeypatch):
    dev, d, a = rig; bind(a, 'dks', KINDS['dks']); on = FullProfiles(d).capture(); i = managed(a)['records'][0]['id']
    real = Bindings.remove_binding
    monkeypatch.setattr(Bindings, 'remove_binding', lambda *args: (_ for _ in ()).throw(IOError('gone')))
    r = a.bindings_switch(i, False, True); assert not r['ok'] and len(r['managed']['records']) == 1 and not r['managed']['off'] and FullProfiles(d).capture() == on


def test_an_interrupted_switch_shows_it_once(rig):
    """The program was ended between the file and the keyboard."""
    dev, d, a = rig; bind(a, 'mt', KINDS['mt']); b = Bindings(d); r = b._load()['records'][0]
    b._park([dict(id=0, **portable([r])[0])]); assert not managed(a)['off'] and len(managed(a)['records']) == 1
    ok(a.bindings_remove(r['id'], True, True)); assert not managed(a)['off'], 'what was removed on purpose does not come back as one that is off'


def test_switching_on_that_fails_stays_off(rig):
    dev, d, a = rig; bind(a, 'dks', KINDS['dks']); ok(a.bindings_switch(managed(a)['records'][0]['id'], False, True)); plain = FullProfiles(d).capture()
    dev.fail_slot_once = True; r = a.bindings_switch(managed(a)['off'][0]['id'], True, True); assert not r['ok'], r
    if managed(a)['pending']: ok(a.bindings_recover(True, True))
    assert FullProfiles(d).capture() == plain and len(managed(a)['off']) == 1 and not managed(a)['records']
    ok(a.bindings_switch(managed(a)['off'][0]['id'], True, True)); assert len(managed(a)['records']) == 1


def test_one_that_is_off_is_changed_and_removed_without_the_keyboard(rig):
    dev, d, a = rig; bind(a, 'mt', KINDS['mt']); bind(a, 'socd', KINDS['socd'])
    for r in managed(a)['records']: ok(a.bindings_switch(r['id'], False, True))
    n = len(dev.writes); mt, pair = managed(a)['off']
    ok(a.bindings_off_save('mt', dict(KINDS['mt'], duration=250, target=49), mt['id'], True)); assert managed(a)['off'][0] == dict(mt, duration=250, target=49)
    for bad in (dict(KINDS['mt'], duration=5), dict(KINDS['mt'], target=FN), dict(KINDS['mt'], extra=1), dict(target=S), 'x'):
        assert not a.bindings_off_save('mt', bad, mt['id'], True)['ok']
    assert not a.bindings_off_save('toggle', dict(target=S), mt['id'], True)['ok'] and not a.bindings_off_save('mt', KINDS['mt'], mt['id'], False)['ok'] and not a.bindings_off_save('mt', KINDS['mt'], 9, True)['ok']
    assert not a.bindings_off_remove(pair['id'], False)['ok']; ok(a.bindings_off_remove(pair['id'], True)); assert [r['kind'] for r in managed(a)['off']] == ['mt'] and not wrote(dev, n)


def test_the_journal_stays_readable_for_older_versions_and_a_bad_list_is_kept(rig):
    dev, d, a = rig; bind(a, 'mt', KINDS['mt']); b = Bindings(d); fields = set(b._load()); ok(a.bindings_switch(managed(a)['records'][0]['id'], False, True))
    assert set(json.loads(b.path.read_text(encoding='utf-8'))) == fields and b._off.exists()
    b._off.write_text('{"schema":1', encoding='utf-8'); assert managed(a)['off'] == [] and b._off.with_suffix('.bad.json').exists()
    with pytest.raises(ValueError): b.park_all([KINDS['mt'] | dict(kind='mt')] * (PARKED + 1))
    with pytest.raises(ValueError): b.park_all([dict(kind='dks', target=W, depths=[8, 19, 25, 8], actions=OPT['actions'])])


def test_a_sign_of_an_assignment_that_is_off_is_taken(rig):
    dev, d, a = rig; bind(a, 'mt', dict(KINDS['mt'], tap=0x87)); assert 0x87 in a._signs_taken()
    ok(a.bindings_switch(managed(a)['records'][0]['id'], False, True)); assert 0x87 in a._signs_taken()


# ---- a full profile is everything
MACRO = dict(name='greeting', mode='once', gap=30, times=1, steps=[dict(do='tap', key=72)])
OTHER = dict(name='other', mode='once', gap=40, times=1, steps=[dict(do='tap', key=73)])


def everything(rig):
    """Two quite different states, each saved as a full profile. Returns what every one looked like."""
    dev, d, a = rig
    def look():
        now = a._pc_now(); return FullProfiles(d).capture(), now, PC.light_now(a._light.prefs.data)
    ok(a.save_full_profile('First', True)); first = look()
    m = ok(a.macros_put(MACRO))['macros']['macros'][0]
    ok(a.remap_keys([[12, 123, m['sign']]])); ok(a.apply([W], .5, .2)); ok(a.apply_rgb({'brightness': 3}))
    for kind in ('dks', 'mt', 'socd'): bind(a, kind, KINDS[kind])
    ok(a.bindings_switch(next(r['id'] for r in managed(a)['records'] if r['kind'] == 'mt'), False, True))
    ok(a.points_set([33, 34], 15)); ok(a.points_set([SPACE], HALF)); ok(a.crt_set([33], False))
    ok(a.fine_set({**{k: v for k, v in ok(a.points_read())['points']['fine'].items() if k != 'state'}, 'bottom': dict(on=True, keys=[34], depth=4)}))
    ok(a.light_set({'scenes': ['tide'], 'level': 40, 'gains': {'tide': 60}, 'caps': dict(on=False, colour='#00ff00'), 'mask': dict(on=True, keys={'5': '#102030'})}))
    ok(a.save_full_profile('Second', True)); return first, look()


def looks_like(rig, what):
    dev, d, a = rig; state, now, light = what
    assert FullProfiles(d).capture() == state and a._pc_now() == now and PC.light_now(a._light.prefs.data) == light


def test_a_full_profile_changes_everything_there_and_back(rig):
    dev, d, a = rig; first, second = everything(rig); looks_like(rig, second)
    assert first[1]['points']['values'] == [0] * 81 and second[1]['points']['values'][SPACE] == HALF and len(second[1]['off']) == 1
    n = len(dev.writes); p = review(a, 'First'); assert not wrote(dev, n) and not p['unchanged']
    diff = p['pc']; assert {x['index'] for x in diff['points']} == {33, 34, SPACE} and diff['continuous'] == [33] and diff['fine'] and len(diff['off_before']) == 1 and not diff['off_after']
    assert set(diff['light']) == {'scenes', 'level', 'gains', 'mask', 'caps'}
    r = switch(a, 'First'); assert 'warning' not in r or not r['warning'], r; assert r['points']['values'] == [0] * 81
    state, now, light = first; assert FullProfiles(d).capture() == state and a._pc_now() == now
    switch(a, 'Second'); looks_like(rig, second); assert dev.points[SPACE] == HALF and [k for k, v in enumerate(dev.points) if v >> 6 & 2] == [34]
    assert ok(a.match_full_profiles())['matching_profiles'] == ['Second'] and review(a, 'Second')['unchanged']
    n = len(dev.writes); switch(a, 'Second'); assert not wrote(dev, n), 'the same profile again writes nothing'
    # Only a setting of the PC differs: it is not a match any more, and applying it does not touch the settings of the keyboard.
    ok(a.light_set({'level': 90})); assert ok(a.match_full_profiles())['matching_profiles'] == []; switch(a, 'Second'); assert a._light.prefs.data['level'] == 40 and not wrote(dev, n)


def test_painted_keys_go_with_the_profile(rig):
    dev, d, a = rig; ok(a.save_full_profile('Bare', True)); ok(a.light_set({'mask': dict(on=True, keys={'5': '#102030'})})); ok(a.save_full_profile('Painted', True))
    assert review(a, 'Bare')['pc']['light'] == ['mask']; switch(a, 'Bare'); assert a._light.prefs.data['mask']['keys'] == {}
    switch(a, 'Painted'); assert a._light.prefs.data['mask']['keys'] == {'5': '#102030'}


def test_the_language_and_the_start_with_windows_are_no_part_of_a_profile(rig):
    dev, d, a = rig; assert set(PC.light_now(a._light.prefs.data)) == set(a._light.prefs.data) - {'scene', 'extra', 'lang'} | {'scenes'}


def test_a_preview_that_is_out_of_date_writes_nothing(rig):
    dev, d, a = rig; everything(rig); token = review(a, 'First')['token']; ok(a.points_set([33], 20)); n = len(dev.writes)
    assert not a.apply_full_profile('First', token, True)['ok'] and not a.apply_full_profile('First', review(a, 'First')['token'], False)['ok'] and not wrote(dev, n)


def test_a_profile_of_an_older_version_leaves_the_rest(rig):
    dev, d, a = rig; _, second = everything(rig); a._profiles.save_full('Old', a._profiles.full('First'))
    assert a._profiles.document('Old')['schema'] == 3 and review(a, 'Old')['pc'] is None; switch(a, 'Old')
    assert FullProfiles(d).capture() == a._profiles.full('First') and a._pc_now() == second[1] and PC.light_now(a._light.prefs.data) == second[2]
    assert 'Old' in ok(a.match_full_profiles())['matching_profiles']


def test_macros_come_back_and_none_is_lost(rig):
    dev, d, a = rig; everything(rig); sign = 0x87; switch(a, 'First'); number = a._macros.status()['macros'][0]['id']
    # Changed later: it stays as it is now.
    ok(a.macros_put({**MACRO, 'gap': 99}, number)); assert review(a, 'Second')['pc']['macros'] == []; ok(a.macros_put(MACRO, number))
    # Deleted: it is back, with its sign.
    a._macros.drop(number); assert review(a, 'Second')['pc']['macros'] == ['greeting'] and not a._macros.status()['macros']
    switch(a, 'Second'); assert [(m['name'], m['sign']) for m in a._macros.status()['macros']] == [('greeting', sign)] and dev.map[24] == sign
    # Deleted, and its sign has another macro now: it gets a sign of its own, the key follows, the other one stays.
    switch(a, 'First'); a._macros.drop(a._macros.status()['macros'][0]['id']); ok(a.macros_put(OTHER)); assert a._macros.status()['macros'][0]['sign'] == sign
    switch(a, 'Second'); names = {m['name']: m['sign'] for m in a._macros.status()['macros']}
    assert names['other'] == sign != names['greeting'] and dev.map[24] == names['greeting'] and ok(a.match_full_profiles())['matching_profiles'] == ['Second']


def test_no_room_for_the_macros_is_said_and_a_failed_write_takes_them_back(rig):
    dev, d, a = rig; everything(rig); switch(a, 'First'); a._macros.drop(a._macros.status()['macros'][0]['id'])
    dev.fail_rgb = True; r = a.apply_full_profile('Second', review(a, 'Second')['token'], True); assert not r['ok'] and 'restored' in r['error'] and not a._macros.status()['macros']
    for i in range(11): ok(a.macros_put({**OTHER, 'name': f'm{i}'}))
    n = len(dev.writes); r = a.preview_full_profile('Second'); assert not r['ok'] and 'room for 0' in r['error'] and not wrote(dev, n)
    assert ok(a.match_full_profiles())['matching_profiles'] == ['First']


def test_what_the_keyboard_or_the_pc_refuses_is_told(rig, monkeypatch):
    dev, d, a = rig; _, second = everything(rig); switch(a, 'First')
    monkeypatch.setattr(a._points, 'put', lambda *args: (_ for _ in ()).throw(IOError('no answer')))
    r = switch(a, 'Second'); assert 'except: First press points and fine tuning: no answer' in r['warning'] and FullProfiles(d).capture() == second[0] and a._light.prefs.data['level'] == 40
    monkeypatch.undo()


def test_firmware_without_points_keeps_the_rest_of_the_profile(rig):
    dev, d, a = rig; everything(rig); switch(a, 'First'); dev.firmware = 'R122'; a = a.again()
    p = review(a, 'Second'); assert p['pc']['no_points'] and not p['pc']['points']; r = switch(a, 'Second'); assert 'unavailable or no reply' in r['warning'] and a._light.prefs.data['level'] == 40
    ok(a.save_full_profile('Third', True)); assert a._profiles.pc('Third')['points'] is None


def test_files_of_profiles(rig):
    dev, d, a = rig; everything(rig); text = ok(a.export_profile('Second'))['profile_text']; doc = json.loads(text); assert doc['schema'] == 4
    doc['name'] = 'Moved'; ok(a.import_profile(json.dumps(doc))); assert a._profiles.pc('Moved') == a._profiles.pc('Second') and a._profiles.full('Moved') == a._profiles.full('Second')
    ok(a.manage_profile('duplicate', 'Moved', 'Copy', True)); assert a._profiles.pc('Copy') == a._profiles.pc('Second')
    card = next(p for p in ok(a.list_profiles())['profile_details'] if p['name'] == 'Second'); assert card['whole'] and card['bindings'] == 2 and card['off'] == 1
    def broken(change):
        bad = copy.deepcopy(doc); bad['name'] = 'Bad'; change(bad); return not a.import_profile(json.dumps(bad))['ok']
    assert broken(lambda b: b.pop('pc')) and broken(lambda b: b['pc'].pop('off')) and broken(lambda b: b['pc']['points']['values'].pop()) and broken(lambda b: b['pc']['points']['values'].__setitem__(0, 99))
    assert broken(lambda b: b['pc']['points']['usual'].append(77)) and broken(lambda b: b['pc']['macros'][0].update(sign=65)) and broken(lambda b: b['pc']['off'][0].update(target=FN)) and broken(lambda b: b.update(schema=3)) and broken(lambda b: b['pc'].update(light=[]))
    # An effect this version does not know, or a value it does not allow, must not hide the rest.
    doc['name'] = 'Later'; doc['pc']['light'].update(level=7777, scenes=['nothing like this'], novelty=1); ok(a.import_profile(json.dumps(doc))); switch(a, 'First'); switch(a, 'Later')
    assert a._light.prefs.data['level'] in L.LEVELS and a._light.prefs.data['scene'] in L.SCENES
    assert a._light.prefs.data['gains'] == {'tide': 60}


# ---- simple profiles beside Advanced Keys
def test_a_simple_profile_loads_beside_advanced_keys(rig):
    dev, d, a = rig; ok(a.save_profile('Plain', True)); plain = bytes(dev.raw); ok(a.apply([W, 33], .5, .2)); ok(a.apply_rgb({'brightness': 3}))
    for kind in ('mt', 'socd'): bind(a, kind, KINDS[kind])
    records = portable(managed(a)['records']); raw = bytes(dev.raw); r = a.load_profile('Plain'); assert r['ok'], r
    assert portable(managed(a)['records']) == records and dev.rgb == RGB and not managed(a)['pending']
    assert bytes(dev.raw)[4*S:4*S+4] == raw[4*S:4*S+4], 'the key of Mod Tap keeps its own numbers'
    assert raw[4*W:4*W+8] != plain[4*W:4*W+8] == bytes(dev.raw)[4*W:4*W+8]


# ---- Caps Lock
def test_caps_lock_on_its_key(rig):
    dev, d, a = rig; s = a._light; state = [False]; s.caps = lambda: state[0]; frame = bytes(range(243))
    assert L.check_caps(dict(on=True, colour='#FF2A2A')) == L.CAPS and s._with_caps(frame, s.prefs.data) == frame
    state[0] = True; out = s._with_caps(frame, dict(s.prefs.data, level=100)); assert out[135:138] == bytes(int(v + .5) for v in L.led((255, 0x2a, 0x2a))) and out[:135] + out[138:] == frame[:135] + frame[138:]
    half = s._with_caps(frame, dict(s.prefs.data, level=50)); assert all(abs(2 * h - f) <= 1 for h, f in zip(half[135:138], out[135:138]))
    assert s._with_caps(frame, dict(s.prefs.data, caps=dict(on=False, colour='#ff2a2a'))) == frame
    ok(a.light_set({'caps': dict(on=True, colour='#00FF10')})); assert s.prefs.data['caps'] == dict(on=True, colour='#00ff10') and ok(a.light_status())['light']['caps']['colour'] == '#00ff10'
    for bad in (dict(on=1, colour='#ffffff'), dict(on=True, colour='red'), dict(on=True), None): assert not a.light_set({'caps': bad})['ok']
    n = len(dev.writes); assert a.caps_lock() == dict(ok=True, on=True); state[0] = False; assert a.caps_lock() == dict(ok=True, on=False) and len(dev.writes) == n


def test_caps_lock_follows_the_key_that_sends_it(rig):
    dev, d, a = rig; s = a._light; s.caps = lambda: True; m = bytearray(dev.map); m[2*F13] = 20; m[2*45] = 65; d.keymap_seen = bytes(m)
    out = s._with_caps(bytes(243), s.prefs.data); assert any(out[39:42]) and not any(out[135:138])


def test_names_of_the_layout():
    keys = json.loads((ROOT / 'ui/layouts/boog75.json').read_text(encoding='utf-8'))['keys']; k = next(k for k in keys if k['code'] == 'Backquote'); assert k['name'] == '` (Ё)' and k['index'] == '15'
    assert not any(k['name'] == 'Backquote' for k in keys) and '"name":"Backquote"' not in (ROOT / 'ui/runtime_src/src/app.jsx').read_text(encoding='utf-8')
