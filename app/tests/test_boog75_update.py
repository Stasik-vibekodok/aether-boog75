"""A firmware update beside a running program: the boot loader is left alone, the settings are remembered. Never hardware."""
import hashlib
import base64, inspect, json, logging, re, sys, threading, types
from pathlib import Path
from types import SimpleNamespace
import pytest
import boog75_firmware as F
import boog75_light as L
import boog75_update as U
from boog75_bindings import Bindings
from boog75_distances import Distances
from boog75_points import Points
from boog75_web import Boog75Api
from drivers.boog75 import Boog75Driver
from test_boog75_light import rig as lamp  # noqa: F401  a fixture
from test_boog75_points import PointDev, wish
from test_boog75_v16 import mt, pair
from test_boog75_v19 import FullDev

KEYBOARD, LOADER = ['USB\\VID_36B5&PID_2F8F\\6&1', 'USB\\VID_36B5&PID_2F8F&MI_01\\7&1'], ['USB\\VID_1A81&PID_2070\\5&1']
OTHER = ['USB\\ROOT_HUB30\\4&1', 'USB\\VID_046D&PID_C52B\\5&2']
FACTORY = bytes(v for i in range(81) for v in (i, 2, 10, 10))


class Bus:
    """What is plugged in, and the time."""
    def __init__(self): self.names, self.now, self.awake = [*OTHER, *KEYBOARD], 100., []
    def ids(self): return self.names
    def clock(self): return self.now
    def plug(self, *names): self.names = [*OTHER, *(n for part in names for n in part)]
    def updates(self): return U.Updates(self.ids, self.clock, self.awake.append)


@pytest.fixture
def bus(): return Bus()


# ---- looking for the keyboard and its loader
def test_an_update_from_start_to_end(bus):
    u, news, done = bus.updates(), [], []
    u.on_change, u.on_done = news.append, lambda: done.append(bus.now)
    assert u.why() is None and u.present() is True and not u.busy()
    u.hold(); assert u.why() == 'prepared' and u.present() is False and u.busy()
    bus.plug(); assert u.why() == 'prepared'                                 # unplugged for a moment: still let go
    bus.plug(LOADER); bus.now += 1; assert u.why() == 'update' and u.status()['loader'] and u.busy()
    bus.now += 40; assert u.why() == 'update' and not u.status()['stuck']
    bus.plug(); assert u.why() == 'update' and not u.status()['loader']
    bus.now += 2; bus.plug(KEYBOARD); assert u.why() == 'update'             # there, but it has just started
    bus.now += 1; bus.plug(); u.step(); bus.now += 1; bus.plug(KEYBOARD); u.step(); bus.now += 2.9; assert u.why() == 'update' and not done
    bus.now += .2; assert u.why() is None and len(done) == 1 and u.present() is True and not u.held and not u.busy()
    assert u.status()['times'] == 1                                         # for a window that was hidden meanwhile
    bus.now += 100; u.step(); assert len(done) == 1 and news == ['prepared', 'update', None]


def test_an_update_nobody_prepared_and_one_seen_at_the_start(bus):
    u, done = bus.updates(), []; u.on_done = lambda: done.append(1)
    bus.plug(); assert u.why() == 'missing' and u.present() is False and u.status()['state'] is None and not u.busy()
    bus.now += 3; bus.plug(LOADER); assert u.why() == 'update' and u.busy()
    bus.plug(KEYBOARD, LOADER); assert u.why() == 'update'
    bus.plug(KEYBOARD); u.step(); bus.now += 3; assert u.why() is None and done == [1]
    bus.plug(LOADER); u = bus.updates(); assert u.why() == 'update'          # the program was started in the middle of it


def test_a_loader_that_stays_and_a_keyboard_that_does_not_come_back(bus):
    u, done = bus.updates(), []; u.on_done = lambda: done.append(1); bus.plug(LOADER); u.step()
    bus.now += 599; u.step(); assert not u.status()['stuck'] and u.busy(); bus.now += 1; assert u.status()['stuck']
    bus.now += 3000; assert u.why() == 'update' and not u.busy()             # the PC is not kept awake for ever
    bus.plug(); assert u.why() == 'update'; bus.now += 31; assert u.why() == 'missing' and not u.busy()
    bus.now += 500; bus.plug(KEYBOARD); assert u.why() == 'update'; bus.now += 3; assert u.why() is None and done == [1]


def test_going_on_without_an_update(bus):
    u = bus.updates(); done = []; u.on_done = lambda: done.append(1)
    u.hold(); bus.now += 4000; assert u.why() == 'prepared' and not u.busy()
    u.release(); assert u.why() is None and not done and not u.held


def test_windows_does_not_tell(bus):
    u = bus.updates(); bus.names = None; assert u.why() is None and u.present() is None
    bus.plug(LOADER); u.step(); bus.names = None; assert u.why() == 'update'         # one failed look is no news
    u = U.Updates(); assert u.why() is None and u.present() is None; u.hold(); assert u.why() == 'prepared'


def test_the_pc_stays_awake_only_during_an_update(bus):
    u = bus.updates(); u.LOOK_S = .005; done = threading.Event(); u.on_done = done.set
    def until(what): assert any(what() or threading.Event().wait(.01) for _ in range(300))
    u.start(); u.hold(); until(lambda: bus.awake == [True])
    bus.plug(LOADER); until(lambda: u.status()['loader']); bus.plug(KEYBOARD); until(lambda: not u.status()['loader']); bus.now += 1; until(lambda: u._back); bus.now += 5
    assert done.wait(3); until(lambda: bus.awake == [True, False]); u.stop()
    u = bus.updates(); u.LOOK_S = .005; bus.awake.clear(); u.start(); u.hold(); until(lambda: bus.awake == [True]); u.stop(); assert bus.awake == [True, False]


def test_simulated_windows_list_opens_nothing(simulated_usb_ids):
    read_ids, cm = simulated_usb_ids
    data = '\0'.join(KEYBOARD).lower() + '\0\0'

    def fill(bus, buffer, size, flags):
        assert bus == 'USB' and flags == 0x101
        buffer[:len(data)] = data
        return 0

    def measure(size, bus, flags):
        size._obj.value = len(data)
        return 0

    cm.CM_Get_Device_ID_List_SizeW.side_effect = measure
    cm.CM_Get_Device_ID_ListW.side_effect = fill
    assert read_ids() == KEYBOARD
    cm.CM_Get_Device_ID_List_SizeW.side_effect = [1]
    assert read_ids() is None
    code = inspect.getsource(U); assert not re.search(r'CreateFile|import hid|HidD_|\.open\(|WriteFile', code)


# ---- the driver
def test_nothing_is_opened_during_an_update_and_the_log_has_two_lines(bus, monkeypatch, caplog):
    caplog.set_level('INFO'); calls, now = [], [50.]
    def enumerate_(vid, pid): calls.append((vid, pid)); return [dict(path=b'x', usage_page=0xFF01, usage=1)] if bus.names and KEYBOARD[0] in bus.names else []
    monkeypatch.setitem(sys.modules, 'hid', types.SimpleNamespace(enumerate=enumerate_))
    monkeypatch.setattr('drivers.boog75.time.monotonic', lambda: now[0])
    dev = SimpleNamespace(is_open=lambda: False, open=lambda: dict(path=b'x'), close=lambda: None, present=lambda: 1/0)
    d = Boog75Driver(None, dev); d._updates = bus.updates()
    d.connect(); assert len(calls) == 1 and not caplog.records and d.present() is True
    for names, why in (((), 'missing'), ((LOADER,), 'update'), ((LOADER,), 'update')):
        bus.plug(*names); now[0] += 5
        for _ in range(4):
            with pytest.raises(U.KeyboardAway) as e: d.connect()
            assert e.value.why == why and isinstance(e.value, IOError)
        assert d.present() is False
    assert len(calls) == 1
    bus.plug(KEYBOARD); d._updates.step(); bus.now += 5; now[0] += 5; d.connect(); assert len(calls) == 2
    lines = [r.getMessage() for r in caplog.records if r.name == 'aether.boog75.link']
    assert lines == ['Expected exactly one BOOG75 vendor interface', 'the keyboard is there again after 15 s and 12 attempts']
    d.connect(); assert len([r for r in caplog.records if r.name == 'aether.boog75.link']) == 2


def test_without_the_list_of_windows_it_works_as_before(monkeypatch, caplog):
    found = []; monkeypatch.setitem(sys.modules, 'hid', types.SimpleNamespace(enumerate=lambda v, p: found))
    dev = SimpleNamespace(is_open=lambda: False, open=lambda: dict(path=b'x'), close=lambda: None, present=lambda: 'asked'); d = Boog75Driver(None, dev)
    for _ in range(3):
        with pytest.raises(IOError, match='Expected exactly one BOOG75 vendor interface'): d.connect()
    assert d.present() == 'asked' and len(caplog.records) == 1
    found.append(dict(path=b'x', usage_page=0xFF01, usage=1)); d.connect()
    found.append(dict(path=b'y', usage_page=0xFF01, usage=1))
    with pytest.raises(U.KeyboardAway): d.connect()


# ---- the light
def test_the_light_steps_aside_and_returns_by_itself(lamp, bus, caplog):
    caplog.set_level('INFO'); s, d, dev = lamp.s, lamp.d, lamp.dev; u = d._updates = bus.updates(); u.on_change = s.away
    d.connect = lambda: (d._gate(), dev.open())[1]; f = lamp.f(0)
    s.set(enabled=True); assert s._tick(f) and s.state == 'running' and dev.frame
    s.let_go(); u.hold(); d.disconnect(); n = len(dev.log)
    assert dev.frame is None and s.state == 'prepared' and s.prefs.data['enabled']
    for _ in range(5): lamp.clock.now += 10; assert not s._tick(f)
    bus.plug(LOADER); u.step(); assert s.state == 'update'
    for _ in range(5): lamp.clock.now += 10; assert not s._tick(f)
    assert len(dev.log) == n and s.state == 'update' and not dev.opened
    u.on_done = s.updated; bus.plug(KEYBOARD); u.step(); bus.now += 3; u.step(); assert s.state == 'starting'
    assert s._tick(f) and s.state == 'running'
    assert not [r for r in caplog.records if r.getMessage().startswith('link:')]


def test_an_effect_that_is_off_stays_off(lamp, bus):
    s, u = lamp.s, bus.updates(); u.on_change, u.on_done = s.away, s.updated
    s.let_go(); u.hold(); bus.plug(LOADER); u.step(); assert s.state == 'off'
    bus.plug(KEYBOARD); u.step(); bus.now += 3; u.step(); assert s.state == 'off'


def test_an_update_nobody_prepared_stops_the_light_too(lamp, bus):
    s, d, dev = lamp.s, lamp.d, lamp.dev; u = d._updates = bus.updates(); u.on_change, u.on_done = s.away, s.updated
    d.connect = lambda: (d._gate(), dev.open())[1]; f = lamp.f(0); s.set(enabled=True); assert s._tick(f)
    bus.plug(); dev.here = False; assert not s._tick(lamp.f(1)) and s.state == 'offline'
    bus.plug(LOADER); u.step(); assert s.state == 'update'; n = len(dev.log); lamp.clock.now += 10; assert not s._tick(f) and len(dev.log) == n
    dev.here, dev.frame = True, None; bus.plug(KEYBOARD); u.step(); bus.now += 3; u.step(); assert s._tick(f) and s.state == 'running'


# ---- the whole way through the API
class Dev(PointDev, FullDev): pass


@pytest.fixture
def pad(tmp_path, monkeypatch, bus):
    monkeypatch.setattr('drivers.boog75.Path.home', lambda: tmp_path); monkeypatch.setattr(L, 'default_folder', lambda: tmp_path)
    for m in ('drivers.boog75', 'boog75_points'): monkeypatch.setattr(m + '.time.sleep', lambda _: None)
    dev = Dev(); dev.firmware = 'R132'; d = Boog75Driver(None, dev); api = Boog75Api(d)
    u = api._updates; u.ids, u.clock, u.awake = bus.ids, bus.clock, bus.awake.append
    d.connect = lambda: (d._gate(), dev.open())[1]
    now = SimpleNamespace(t=0.)
    def tick(): now.t += .01; return now.t
    api._points = Points(d, api._lock, tmp_path / 'points.json', clock=tick)
    dev.raw[:] = FACTORY
    r = SimpleNamespace(dev=dev, d=d, api=api, bus=bus, folder=tmp_path)
    def flash():
        """The keyboard goes to its loader, and comes back as the maker sets it."""
        bus.plug(); u.step(); bus.plug(LOADER); u.step(); bus.now += 30; n = len(dev.writes)
        assert not api.read()['ok'] and not api.points_read()['ok'] and len(dev.writes) == n, 'nothing may be sent during an update'
        dev.raw[:], dev.map, dev.rgb = FACTORY, base, light; dev.power_cycle(); dev.rx = []; dev.opened = False
        bus.plug(KEYBOARD); u.step(); bus.now += 3; u.step()
    base, light = dev.map, dev.rgb
    r.flash = flash; return r


def test_prepare_update_ask_compare_restore(pad):
    api, dev = pad.api, pad.dev; assert api.read()['ok']
    assert api.apply([32, 46], '0.1', '0.2')['ok']
    assert api.remap_key(12, 123, 122)['ok'] and api.apply_rgb({'brightness': 4})['ok']
    assert api.points_set([32], 20)['ok'] and api.fine_set(wish(keys=(32,), low=(40,)))['ok']
    want = bytes(dev.raw), dev.map, dev.rgb, list(dev.points)
    r = api.update_prepare(); assert r['ok'], r
    assert r['update']['state'] == 'prepared' and r['snapshot'] == dict(at=r['snapshot']['at'], firmware='unknown', program=r['program'], light=True, bindings=0, points=1, own=2)
    n = len(dev.writes); assert not dev.opened and not api.read()['ok'] and not api.points_read()['ok'] and len(dev.writes) == n
    kept = json.loads((pad.folder / 'snapshot.json').read_text(encoding='utf-8')); assert {'points.json', 'distances.json'} <= set(kept['files'])

    pad.flash(); s = api.safety_status(); assert s['update']['state'] is None and s['firmware']['ask'] and s['firmware']['guess'] == 'unknown'
    pad.api._points.auto = False
    r = api.read(); assert r['ok']; s = api.safety_status(); assert s['table']['reset'] and [k['index'] for k in s['table']['lost']] == [32, 46]
    assert api.firmware_say('R136')['ok']; assert api.read()['ok'] and not api.safety_status()['firmware']['ask'] and api.safety_status()['firmware']['name'] == 'R136'
    assert not api.update_snapshot()['ok'], 'a reset keyboard must not take the place of the good snapshot'
    n = len(dev.writes); r = api.update_compare(); assert r['ok'], r; c = r['changes']
    assert not any(p[2] in (0x18, 0x70, 0x5A, 0x34, 0x60) or p[2] == 0x36 and p[9] == 1 for p in dev.writes[n:]), 'comparing only reads'
    assert c['firmware'] == 'unknown' and not c['same'] and c['parts'] == ['triggers', 'keymap', 'points', 'light']
    assert [(k['index'], k['before'], k['after']) for k in c['triggers']] == [(i, dict(mode=2, make=.1, release=.2), dict(mode=2, make=1., release=1.)) for i in (32, 46)]
    assert [(k['index'], k['before_label'], k['after_label'], k['back']) for k in c['keymap']] == [(12, 'F11', 'F12', True)]
    # A key with a macro sends F24 or the like. The list says the name of the macro, not that sign (owner, 26.12.2026).
    assert not any('after_macro' in k or 'before_macro' in k for k in c['keymap']); sign = api._macros.put(dict(name='S1', mode='once', times=1, gap=20, steps=[dict(do='tap', key=4)])); sign = next(m['sign'] for m in api._macros.status()['macros'])
    assert api.remap_key(5, 116, sign)['ok']; k = next(k for k in api.update_compare()['changes']['keymap'] if k['index'] == 5); assert k['after_macro'] == 'S1' and 'before_macro' not in k and k['before_label'] == 'F5'; assert api.remap_key(5, sign, 116)['ok']
    assert c['points'] == [dict(index=32, before=20, after=0)] and c['fine']['adaptive'] == [32] and c['fine']['bottom'] == [40] and c['light']
    for left, part in ((['keymap', 'points', 'light'], 'triggers'), (['points', 'light'], 'keymap'), (['light'], 'points'), ([], 'light')):
        r = api.update_restore(part); assert r['ok'], r; assert r['changes']['parts'] == left
    assert r['changes']['same'] and (bytes(dev.raw), dev.map, dev.rgb, dev.points) == want and not api.safety_status()['table']['lost']
    assert api.update_snapshot()['ok'] and api.update_status()['snapshot']['firmware'] == 'R136'


def test_ordinary_rapid_trigger_after_an_update(pad):
    """The choice of R138 in the snapshot: it goes back, and firmware without it says so."""
    api, dev = pad.api, pad.dev; dev.firmware = 'R138'; assert api.read()['ok'] and api.points_set([32], 28)['ok'] and api.crt_set([32, 46], False)['ok'] and api.firmware_say('R138')['ok']
    want = list(dev.points); assert api.update_prepare()['ok'] and api.update_status()['snapshot']['points'] == 1; api._points.auto = False
    pad.flash(); assert api.read()['ok']; c = api.update_compare()['changes']; assert c['points'] == [dict(index=32, before=28, after=0)] and c['fine']['usual'] == [32, 46] and not c['usual_silent'] and 'points' in c['parts']
    assert not api.safety_status()['firmware']['ask'], 'R138 tells its number, so nobody is asked'
    r = api.update_restore('points'); assert r['ok'] and dev.points == want and r['changes']['fine']['usual'] == [] and 'points' not in r['changes']['parts']
    dev.firmware = 'R132'; pad.flash(); assert api.read()['ok']; assert api.update_restore('points')['ok']; c = api.update_compare()['changes']
    assert c['usual_silent'] and c['fine']['usual'] == [32, 46] and 'points' not in c['parts'] and not c['same'] and dev.points[32] == 28 and dev.points[46] == 0


def test_other_modes_and_assignments_are_shown_but_left_alone(pad):
    api, dev = pad.api, pad.dev; api.read(); dev.raw[4*31+1:4*31+4] = bytes((1, 20, 10)); dev.map = dev.map[:2*13] + b'\x94\0' + dev.map[28:]; assert api.update_snapshot()['ok']
    pad.flash(); c = api.update_compare()['changes']; assert c['triggers'][0]['before'] == dict(mode=1, make=2., release=1.) and c['triggers'][0]['back']
    assert c['keymap'][0]['index'] == 13 and not c['keymap'][0]['back'] and c['parts'] == ['triggers']
    r = api.update_restore('triggers'); assert r['ok'] and bytes(dev.raw[124:128]) == bytes((31, 1, 20, 10)) and r['changes']['parts'] == [] and not r['changes']['same']
    n = len(dev.writes); assert not api.update_restore('everything')['ok'] and len(dev.writes) == n


def test_advanced_keys_after_an_update(pad):
    api, dev = pad.api, pad.dev; api.read()
    for kind, options in (('mt', mt(49)), ('socd', pair())): assert api.bindings_apply(kind, options, None, True, True)['ok']
    assert api.apply([32], '0.1', '0.2')['ok'] and api.update_snapshot()['ok']
    pad.flash(); assert api.bindings_status()['managed']['pair_unknown'], 'the loader was there, so the pair is not sure any more'
    c = api.update_compare()['changes']; assert [r['kind'] for r in c['bindings']] == ['mt', 'socd'] and not c['same']
    # Press and Release go back beside the pair, by the card and by the snapshot. The pair is not sent by itself.
    n = len(dev.writes); assert api.distances_restore()['ok'] and bytes(dev.raw[128:132]) == bytes((32, 2, 1, 2)) and not any(p[2] == 0x34 for p in dev.writes[n:])
    dev.raw[130] = 9; assert not api.apply([33], '0.3', '0.3')['ok'], 'something the journal does not know stops an ordinary change'
    assert api.update_restore('triggers')['ok'] and dev.raw[130] == 1 and api.bindings_status()['managed']['pair_unknown'] and api.apply([33], '0.3', '0.3')['ok']


def test_a_broken_write_beside_advanced_keys_goes_back(pad):
    api, dev = pad.api, pad.dev; api.read(); assert api.apply([32, 33], '0.1', '0.2')['ok']
    for kind, options in (('mt', mt(49)), ('socd', pair())): assert api.bindings_apply(kind, options, None, True, True)['ok']
    was = bytes(dev.raw); dev.raw[130] = 9; api._distances.broke(was, bytes(dev.raw)); assert api.read()['ok'] and api.safety_status()['table']['broken']
    assert api.distances_restore()['ok'] and bytes(dev.raw) == was and not api.safety_status()['table']['broken']
    dev.raw[4*49+2] ^= 1; dev.raw[130] = 9; n = len([p for p in dev.writes if p[2] == 0x70]); assert not api.distances_restore()['ok'], 'the own distances of Mod Tap belong to the journal'
    assert len([p for p in dev.writes if p[2] == 0x70]) == n


def test_assignments_go_back_beside_a_pair(pad, monkeypatch):
    api, dev = pad.api, pad.dev; api.read(); assert api.remap_key(12, 123, 122)['ok'] and api.remap_key(31, 81, 90)['ok']
    assert api.bindings_apply('socd', pair(), None, True, True)['ok'] and api.update_snapshot()['ok']; want = dev.map
    pad.flash(); assert dev.map != want; n = len(dev.writes); r = api.update_restore('keymap'); assert r['ok'], r
    assert dev.map == want and [k['index'] for k in r['changes']['keymap']] == [] and not any(p[2] in (0x34, 0x70) for p in dev.writes[n:])
    s = api.bindings_status()['managed']; assert s['pair_unknown'] and len(s['records']) == 1 and api.apply([32], '0.4', '0.3')['ok'], 'the journal knows the new assignments'

    # The program stops between the keyboard and the journal: the next start takes what is really there.
    pad.flash(); save = Bindings._save; monkeypatch.setattr(Bindings, '_save', lambda self, s: (_ for _ in ()).throw(KeyboardInterrupt()) if self._intent.exists() else save(self, s))
    with pytest.raises(KeyboardInterrupt): api.update_restore('keymap')
    monkeypatch.setattr(Bindings, '_save', save); assert dev.map == want and Bindings(pad.d)._intent.exists()
    assert api.apply([32], '0.5', '0.3')['ok'] and not Bindings(pad.d)._intent.exists() and len(api.bindings_status()['managed']['records']) == 1

    # A write that breaks off leaves the journal as it was.
    pad.flash(); before = Bindings(pad.d).path.read_bytes(); monkeypatch.setattr(pad.d, '_verified_keymap', lambda *a: (_ for _ in ()).throw(IOError('gone')))
    assert not api.update_restore('keymap')['ok'] and json.loads(before)['records'] == Bindings(pad.d)._load()['records']


def test_prepare_does_not_hold_without_a_snapshot(pad):
    pad.api.read(); pad.bus.plug(); r = pad.api.update_prepare(); assert not r['ok'] and not pad.api._updates.held
    pad.bus.plug(KEYBOARD); assert pad.api.update_prepare()['ok'] and pad.api.update_release()['update']['state'] is None and pad.api.read()['ok']
    assert not pad.api.safety_status()['firmware']['ask'], 'nothing was updated'


def test_stepping_aside_is_allowed_with_a_write_lock(pad):
    pad.api.read(); pad.d._lock_writes('test'); n = len(pad.dev.writes); assert pad.api.update_prepare()['ok'] and len(pad.dev.writes) == n and not pad.dev.opened


def test_a_damaged_snapshot_is_as_none(pad):
    pad.api.read(); assert pad.api.update_snapshot()['ok']; p = pad.folder / 'snapshot.json'; good = json.loads(p.read_text(encoding='utf-8'))
    for bad in ('', '[]', '{}', json.dumps({**good, 'table': 'ff'}), json.dumps({**good, 'points': {'live': [1], 'fine': {}}}), json.dumps({**good, 'rgb': 'zz'}), json.dumps({**good, 'at': 5})):
        p.write_text(bad, encoding='utf-8'); assert pad.api.update_status()['snapshot'] is None and not pad.api.update_compare()['ok'] and not pad.api.update_restore('points')['ok']


# ---- the question which firmware it is
def test_it_is_asked_once_for_every_reset(tmp_path):
    f = F.Firmware(tmp_path / 'f.json'); good, bad = [(FACTORY, ('link', i)) for i in range(6)], [(FACTORY, ('reset', i)) for i in range(6)]
    assert f.name == 'unknown' and not f.ask and not f.path.exists()
    f.note(None, False); f.note(good[0], False); assert not f.ask
    same = (FACTORY, good[0][1]); f.note(same, True); assert not f.ask, 'the keyboard was not away: Fn at work, no other firmware'
    f.note(good[1], False); f.note(bad[0], True); assert f.ask
    g = F.Firmware(f.path); assert g.ask; g.say('R136'); assert not g.ask and g.name == 'R136'
    for s in (bad[1], bad[2]): g.note(s, True); assert not g.ask                      # it stays reset by choice
    g = F.Firmware(f.path); g.note(bad[3], True); assert not g.ask and g.name == 'R136'
    g.note(good[2], False); g.note(bad[4], True); assert g.ask                          # and again
    g.say('other'); g.note(good[3], False); g.updated(); assert g.ask; g.say('R137'); g.note(bad[5], True); assert not g.ask, 'one question for one update'
    with pytest.raises(ValueError): g.say('R999')


def test_a_damaged_file_with_the_name(tmp_path):
    for text in ('', '[]', '{"name": "x", "ask": 1}'): (tmp_path / 'f.json').write_text(text); f = F.Firmware(tmp_path / 'f.json'); assert (f.name, f.ask, f.at) == ('unknown', False, None)


# ---- the file
def test_r139_manual_and_reported(tmp_path):
    path = tmp_path / 'firmware.json'
    fw = F.Firmware(path)
    assert 'R139' in F.NAMES
    fw.say('R139')
    assert F.Firmware(path).name == 'R139'
    fw.say('R138')
    fw.ask = True
    fw.heard(139)
    assert not fw.ask and F.Firmware(path).name == 'R139 / R140'


@pytest.mark.parametrize('version', ['R139', 'R140'])
def test_shared_reply_preserves_user_choice_until_update(tmp_path, version):
    path = tmp_path / 'firmware.json'
    fw = F.Firmware(path)
    fw.heard(139)
    fw.say(version)
    fw = F.Firmware(path)
    fw.heard(139)
    assert fw.name == version
    fw.updated()
    fw.heard(139)
    assert fw.name == F.SHARED
    fw.heard(138)
    assert fw.name == 'R138'


def test_legacy_auto_label_and_checked_file_are_not_proof(tmp_path):
    path = tmp_path / 'firmware.json'
    path.write_text('{"name":"R139","picked":"R140"}')
    fw = F.Firmware(path)
    fw.heard(139)
    assert fw.name == F.SHARED
    assert {'R139', 'R140', F.SHARED} <= set(fw.status()['names'])


def test_the_known_files_are_those_of_the_safety_document():
    text = (Path(__file__).resolve().parents[2] / 'docs' / 'SAFETY.md').read_text(encoding='utf-8')
    rows = [(re.search(r'\*{0,2}([RN]\d{3}|DW01)\b', line).group(1), sha) for line in text.splitlines() if '.hex`' in line for sha in re.findall(r'\b[0-9a-f]{64}\b', line)]
    assert dict((sha, name) for name, sha in rows) == {sha: name for sha, (name, _) in F.KNOWN.items()} and len(rows) == len(F.KNOWN)
    never = {name for name, sha in rows if F.KNOWN[sha][1] in F.NEVER}
    assert never == {'R124', 'R127', 'R130', 'R131', 'R132'} == {re.search(r'([RN]\d{3})', line).group(1) for line in text.splitlines() if '.hex`' in line and re.search('не ставить', line, re.I)}


# Pin the public reference digests independently of the runtime catalogue.
@pytest.mark.parametrize('name,verdict,stop,folder,reference', [
    ('R140', 'new', False, None,
     'a04883e3c2c4bf8a7ce3dfd9d2b81f65e7a5ab109892efbfad893a39a267e463'),
    ('R139', 'new', False, '21-MCU1-R139',
     '0df7c0aeb78821a0d40a9ce57545fb7740a6aa95391b9321e815442ac191414b'),
    ('R138', 'good', False, '20-MCU1-R138',
     '5e851e3073d02daa4baf21d1f8b74d5862efddc6ac4f5ea8b05d516612293c27'),
    ('R137', 'good', False, '19-MCU1-R137',
     '1c12a58e9473cfc20c7df79f0515dff69d6306450aef807d0de695c4d40489df'),
    ('R136', 'good', False, '18-MCU1-R136',
     'd04505074d4ecbfd0bca1e36674491244be3acac98456350c1cdf10a7102b05b'),
    ('R130', '2mm', True, '12-MCU1-R130',
     'fff101c8415477157b5987d8e90c6a3e9eb53eef54f7f116d3dd0c1ce7ae4883'),
    ('R131', '2mm', True, '13-MCU1-R131',
     'ffbdc62be9f8f7162dab79a3459643d214d8b26bb9d65572a2ab426c08078eb7'),
    ('R132', '2mm', True, '14-MCU1-R132',
     'f69c143ac6bb74d5a29e045fce8c5edc01087e9acd3dd4500332cf244e7bd497'),
    ('DW01', 'old', False, '02-Return-DW01',
     'f8fa24db601fc8d4f7ef68873b4608ed820a57016aee3ded9483a75650d2b079'),
    ('R124', 'replaced', True, None,
     'd871f0e26d36f5894a9c4e8c032c2a203c6002bf7a2706aa27d428906d7dd669'),
    ('R127', 'nolight', True, None,
     '5c8475c9aa544c41dd5311f182ee5c1a1e37e2158dffdb6deba75f4334d34a36'),
])
def test_a_chosen_file(pad, monkeypatch, name, verdict, stop, folder, reference):
    entry = F.KNOWN[reference]
    assert entry == (name, verdict)
    assert (verdict in F.NEVER) is stop

    def choose(filename, data):
        encoded = base64.b64encode(data).decode('ascii')
        result = pad.api.update_file('C:\\x\\' + filename, encoded)
        assert result['ok'], result
        assert not pad.dev.writes
        info = result['file']
        assert info['file'] == filename
        assert info['size'] == len(data)
        assert info['sha'] == hashlib.sha256(data).hexdigest()
        return info

    def check_known(info):
        assert (info['name'], info['verdict'], info['stop']) == (name, verdict, stop)
        assert pad.api.update_status()['firmware']['guess'] == ('unknown' if stop else name)
        assert pad.api.update_status()['firmware']['name'] == 'unknown'
        assert pad.api._firmware.picked == (None if stop else name)
        assert not pad.dev.writes

    # Inert text, never a firmware image. The filename alone must not identify it.
    filename = name + '.hex'
    sample = b':offline test only / ' + name.encode('ascii')
    digest = hashlib.sha256(sample).hexdigest()
    assert digest not in F.KNOWN
    assert choose(filename, sample)['name'] is None
    assert pad.api._firmware.picked is None

    # Exercise the real decoder, digest, catalogue lookup, stop policy and API.
    # Only this test-local copy recognises the synthetic bytes.
    with monkeypatch.context() as patch:
        patch.setattr(F, 'KNOWN', {**F.KNOWN, digest: entry})
        changed = choose(filename, sample[:-1] + b'!')
        assert changed['name'] is None and changed['verdict'] == 'unknown'
        assert pad.api._firmware.picked is None
        check_known(choose('renamed.hex', sample))

    assert digest not in F.KNOWN
    assert choose('renamed.hex', sample)['name'] is None

    # Preserve the original file-based check when local references are present.
    if folder:
        directory = Path(__file__).resolve().parents[2] / 'firmware/R104/out' / folder
        if directory.is_dir():
            image, = directory.glob('*.hex')
            data = image.read_bytes()
            assert hashlib.sha256(data).hexdigest() == reference
            # Start without the synthetic selection so it cannot mask a missed pick.
            with monkeypatch.context() as patch:
                patch.setattr(pad.api, '_firmware', F.Firmware(pad.folder / 'reference.json'))
                check_known(choose(image.name, data))


def test_unknown_and_wrong_files(pad):
    for raw, verdict, stop in ((b':020000040800F2\n', 'unknown', False), (b'MZ', 'nohex', True), (b'', 'nohex', True)):
        r = pad.api.update_file('a.hex', base64.b64encode(raw).decode())['file']; assert (r['verdict'], r['stop'], r['name']) == (verdict, stop, None)
    for bad in ((None, ''), ('a', None), ('a', 'не base64'), ('a', 'A' * 6_000_000)): assert not pad.api.update_file(*bad)['ok']


# ---- a write that broke off
def test_a_broken_write_is_told_and_survives_a_new_start(pad):
    api, d, dev = pad.api, pad.d, pad.dev; api.read(); api.apply([32, 46, 47], '0.5', '0.5'); real, sent = dev.write, []
    def write(p):
        if p[2] == 0x70:
            sent.append(p)
            if len(sent) > 4: raise IOError('cable out')            # keys 32 and 46 are in the pages that arrived
        return real(p)
    dev.write = write; r = api.apply([32, 80], '0.1', '0.1'); assert not r['ok'] and 'Write Lock' in r['error']
    s = api.safety_status(); assert s['locked'] and s['table']['broken']
    dev.write = real; assert api.read()['ok']; s = api.safety_status()
    api._distances = Distances(d, pad.folder / 'distances.json'); d.rgb_write_fault = False                 # a new start of the program
    s = api.safety_status(); assert s['table']['broken'] and [k['index'] for k in s['table']['lost']] == [32] and not s['table']['reset'] and not s['locked']
    assert json.loads((pad.folder / 'distances.json').read_text(encoding='utf-8'))['table']               # 2.0.12 reads this file as before
    assert api.distances_restore()['ok'] and api.safety_status()['table']['broken'] is None and not api.safety_status()['table']['lost']


def test_a_broken_write_that_left_nothing_is_forgotten_after_a_reading(pad):
    api, d, dev = pad.api, pad.d, pad.dev; api.read(); api.apply([32], '0.5', '0.5'); real = dev.write
    dev.write = lambda p: (_ for _ in ()).throw(IOError('cable out')) if p[2] == 0x70 else real(p)
    assert not api.apply([32], '0.1', '0.1')['ok'] and api.safety_status()['table']['broken'], 'what was read before the write proves nothing'
    dev.write = real; api.read(); assert api.safety_status()['table']['broken'] is None
    d.rgb_write_fault = False; dev.write = lambda p: (_ for _ in ()).throw(IOError('cable out')) if p[2] == 0x70 else real(p)
    assert not api.apply([32], '0.1', '0.1')['ok']; assert api.distances_keep()['ok'] and api.safety_status()['table']['broken'] is None


# ---- what the page can reach
def test_the_page_sees_methods_only(pad):
    assert [n for n in vars(pad.api) if not n.startswith('_')] == [] and all(callable(getattr(pad.api, n)) for n in dir(pad.api) if not n.startswith('_'))
