"""Macros: what is accepted, what is sent and that nothing stays pressed. Windows is replaced, no key is really sent."""
import ctypes
import json
import threading
import time
from types import SimpleNamespace

import pytest
import boog75_macros as M
from boog75_keys import KeyWatch
from boog75_codes import ADVANCED, GROUPS, LOST, LOUDER, SCAN, TARGETS


class Fake:
    """Takes what would go to Windows. `down` are the codes held now."""
    def __init__(self):
        self.sent, self.pressed = [], set()

    def send(self, inputs):
        for x in inputs:
            self.sent.append(('key', x.key.scan, x.key.vk, x.key.flags) if x.type == 1 else ('mouse', x.mouse.flags, x.mouse.data))

    def held(self, code): return code in self.pressed

    def names(self):
        """Scan codes with + and -, the wheel and text as they are."""
        out = []
        for x in self.sent:
            if x[0] == 'mouse': out.append(x[1:])
            elif x[3] & 4: out.append(chr(x[1]) if not x[3] & 2 else None)
            else: out.append(('-' if x[3] & 2 else '+') + format(x[1] | (0xE000 if x[3] & 1 and x[1] else 0) or x[2], 'x'))
        return [x for x in out if x is not None]


@pytest.fixture
def rig(tmp_path):
    heard = []
    light = SimpleNamespace(keys=SimpleNamespace(on_code=None), _listen=lambda on, who: heard.append((on, who)) or True)
    fake = Fake(); m = M.Macros(light, tmp_path / 'macros.json', windows=fake); m.heard = heard
    yield m, fake
    m.stop()


def macro(steps, mode='once', gap=10, name='Test'): return dict(name=name, mode=mode, gap=gap, steps=steps)
def tap(k): return dict(do='tap', key=k)
def key(k, down): return dict(do='down' if down else 'up', key=k)
def wait(ms): return dict(do='wait', ms=ms)


def until(test, limit=5):
    end = time.monotonic() + limit
    while not test():
        assert time.monotonic() < end, 'nothing happened'
        time.sleep(.005)


def test_a_combination_and_text(rig):
    m, w = rig
    n = m.put(macro([key(0xA2, True), tap(0x43), key(0xA2, False), wait(5), dict(do='text', text='Hé\n'), tap(0xAF), tap(0x07), tap(0x01)]))
    assert n == 1 and m.list[0]['sign'] == 0x87 and m.listening and m.light.keys.on_code == m.event and m.heard[-1] == (True, 'macros')
    m.event(0x87, True); until(lambda: not m._runs)
    assert w.names() == ['+1d', '+2e', '-2e', '-1d', 'H', 'é', '+1c', '-1c', '+af', '-af', (0x800, 120), (2, 0), (4, 0)]
    m.event(0x87, False); m.event(0x41, True); assert not m._runs       # a release and other keys start nothing


def test_once_ignores_a_second_press(rig):
    m, w = rig
    m.put(macro([tap(0x41), wait(150), tap(0x42)])); m.event(0x87, True); time.sleep(.05); m.event(0x87, True); until(lambda: not m._runs)
    assert w.names() == ['+1e', '-1e', '+30', '-30']


def test_while_held_and_a_missed_release(rig):
    m, w = rig
    m.put(macro([tap(0x41)], 'hold')); w.pressed.add(0x87); m.event(0x87, True); until(lambda: len(w.sent) >= 6)
    m.event(0x87, False); until(lambda: not m._runs); n = len(w.sent); time.sleep(.08); assert len(w.sent) == n
    # The release never comes, but Windows knows that the key is up.
    m.event(0x87, True); until(lambda: len(w.sent) > n + 3); w.pressed.clear(); until(lambda: not m._runs)


def test_toggle_goes_on_and_off_by_a_press(rig):
    m, w = rig
    m.put(macro([tap(0x41)], 'toggle')); m.event(0x87, True); m.event(0x87, False); until(lambda: len(w.sent) >= 6); assert m.status()['running'] == [1]
    m.event(0x87, True); until(lambda: not m._runs)


def test_several_times_and_a_second_press_stops_it(rig):
    m, w = rig
    m.put(dict(macro([tap(0x41)], gap=10), times=3)); start = time.monotonic(); m.event(0x87, True); m.event(0x87, False); until(lambda: not m._runs)
    assert w.names() == ['+1e', '-1e'] * 3 and time.monotonic() - start > .09
    m.put(dict(macro([tap(0x41)]), times=1000), 1); w.sent.clear(); m.event(0x87, True); until(lambda: len(w.sent) >= 4); m.event(0x87, True); until(lambda: not m._runs); assert len(w.sent) < 20 and len(w.sent) % 2 == 0
    w.sent.clear(); m.put(dict(macro([tap(0x41)]), times=2), 1); m.test(1); until(lambda: not m._runs); assert w.names() == ['+1e', '-1e'] * 2
    m.put(dict(macro([tap(0x41)], 'toggle'), times=5), 1); assert m.list[0]['times'] == 1       # only `once` counts


def test_a_file_of_an_older_program_and_back(rig, tmp_path):
    """2.1.x writes no `times`, and reads name, mode, gap and steps of a file from here."""
    m, w = rig
    p = tmp_path / 'old.json'; p.write_text(json.dumps(dict(schema=1, on=True, macros=[dict(id=1, sign=0x87, **macro([tap(65)]))])))
    assert M.Macros(m.light, p, windows=w).list == [dict(id=1, sign=0x87, times=1, **macro([tap(65)]))]
    m.put(dict(macro([tap(65)]), times=7)); d = json.loads(m.path.read_text(encoding='utf-8'))['macros'][0]
    assert {k: d[k] for k in ('name', 'mode', 'gap', 'steps')} == macro([tap(65)]) and d['mode'] in ('once', 'hold', 'toggle')


def test_to_a_file_and_from_it(rig, tmp_path):
    m, w = rig
    with pytest.raises(ValueError): m.export_text()
    m.put(dict(macro([dict(do='text', text='Привет')], name='Раз'), times=4)); m.put(macro([tap(66)], 'hold', name='Два')); text = m.export_text()
    assert 'sign' not in text and 'id' not in json.loads(text)['macros'][0] and [x['name'] for x in json.loads(m.export_text(2))['macros']] == ['Два']
    with pytest.raises(ValueError): m.export_text(9)
    assert m.import_text(text) == dict(added=0, had=2) and len(m.list) == 2
    other = M.Macros(m.light, tmp_path / 'other.json', windows=w); assert other.import_text(text, taken=[0x87]) == dict(added=2, had=0)
    assert [(x['id'], x['sign'], x['name'], x['times']) for x in other.list] == [(1, 0x86, 'Раз', 4), (2, 0x85, 'Два', 1)] and M.Macros(m.light, tmp_path / 'other.json', windows=w).list == other.list
    # All or none: bad contents and too many of them change nothing.
    many = json.dumps(dict(format='aether-macros', schema=1, macros=[macro([tap(66)], name=str(i)) for i in range(10)])); before = json.dumps(m.list)
    for bad in ('', '{', '[]', 'null', '5', None, '{"format":"x"}', text.replace('"schema": 1', '"schema": 2'), text.replace('"hold"', '"forever"'), json.dumps(dict(format='aether-macros', schema=1, macros=[])), '[' * 100000, many):
        with pytest.raises(ValueError): m.import_text(bad)
        assert json.dumps(m.list) == before


@pytest.mark.parametrize('end', ['switch', 'stop', 'drop', 'put', 'quiet'])
def test_nothing_stays_pressed(rig, end):
    m, w = rig
    m.put(macro([key(0xA0, True), key(0x57, True), key(0x01, True), wait(60000)], 'toggle')); m.event(0x87, True); until(lambda: len(w.sent) == 3)
    start = time.monotonic()
    dict(switch=lambda: m.switch(False), stop=m.stop, drop=lambda: m.drop(1), put=lambda: m.put(macro([tap(0x41)]), 1), quiet=m.quiet)[end]()
    until(lambda: not m._runs); assert time.monotonic() - start < .5
    assert w.names() == ['+2a', '+11', (2, 0), (4, 0), '-11', '-2a']


def test_an_error_of_windows_ends_the_macro(rig):
    m, w = rig
    real, count = w.send, []

    def send(x):
        count.append(1)
        if len(count) == 2: raise OSError('refused')
        real(x)
    w.send = send; m.put(macro([key(0xA0, True), tap(0x41), tap(0x42)])); m.event(0x87, True); until(lambda: not m._runs)
    assert w.names() == ['+2a', '-2a']


@pytest.mark.parametrize('bad', [[], [dict(do='tap', key=0)], [dict(do='tap', key=0xF5)], [dict(do='tap', key=0x94)], [dict(do='down', key=0x07)], [wait(0)], [wait(60001)], [wait(True)],
                                 [dict(do='text', text='')], [dict(do='text', text='x' * 501)], [dict(do='text', text='a\0')], [dict(do='text', text='\ud800')], [dict(do='run', key=65)], [dict(do='tap', key=65, ms=5)],
                                 [tap(65)] * 301, [wait(60000)] * 11, 'x', [None]])
def test_bad_steps(rig, bad):
    m, _ = rig
    with pytest.raises(ValueError): m.put(macro(bad))
    assert m.list == [] and not m.path.exists()


def test_bad_head(rig):
    m, _ = rig
    for change in (dict(name=''), dict(name='x' * 41), dict(name='a\nb'), dict(name=5), dict(mode='forever'), dict(gap=5), dict(gap=True), dict(times=0), dict(times=1001), dict(times=True), dict(times='2'), dict(extra=1)):
        with pytest.raises(ValueError): m.put({**macro([tap(65)]), **change})
    with pytest.raises(ValueError): m.put(macro([tap(65)]), 7)
    with pytest.raises(ValueError): m.test(7)


def test_signs_and_file(rig, tmp_path):
    m, w = rig
    assert m.put(macro([tap(65)], name='One'), taken=[0x87]) == 1 and m.list[0]['sign'] == 0x86      # a key sends F24 for itself
    for i in range(10): m.put(macro([tap(66)], name=f'M{i}'))
    assert len({x['sign'] for x in m.list}) == 11 and {x['sign'] for x in m.list} == set(M.SIGNS)
    with pytest.raises(ValueError): m.put(macro([tap(65)]))
    m.drop(5); assert m.put(macro([tap(65)])) == 12 and len(m.list) == 11
    m.put(macro([wait(7)], 'toggle', name=' Two '), 1); m.switch(False)
    again = M.Macros(m.light, tmp_path / 'macros.json', windows=w)
    assert again.list == m.list and again.list[0]['name'] == 'Two' and again.on is False and again.list[0]['sign'] == 0x86
    again.event(0x86, True); assert not again._runs and not again.listening


def test_a_damaged_file_is_kept(rig, tmp_path):
    m, w = rig
    for text in ('{', '[]', json.dumps(dict(schema=1, on=True, macros=[dict(id=1, sign=0x41, **macro([tap(65)]))])), json.dumps(dict(schema=1, on=True, macros=[dict(id=1, sign=0x87, **macro([tap(0xF5)]))]))):
        p = tmp_path / 'other.json'; p.write_text(text); x = M.Macros(m.light, p, windows=w); assert x.list == []
    assert (tmp_path / 'other.bad.json').exists()


def test_nothing_of_a_macro_is_logged(rig, caplog):
    m, w = rig
    m.put(macro([dict(do='text', text='secret'), tap(0x41)], name='Hidden')); m.event(0x87, True); until(lambda: not m._runs)
    assert 'secret' not in caplog.text and 'Hidden' not in caplog.text


def test_what_windows_gets():
    x = M.as_input(0x2A, True); assert (x.type, x.key.scan, x.key.vk, x.key.flags) == (1, 0x37, 0, 9)            # Print Screen, extended
    x = M.as_input(0x13, False); assert (x.key.vk, x.key.scan, x.key.flags) == (0x13, 0, 2)                       # Pause has no plain scan code
    x = M.as_input(0xB9, True); assert (x.key.vk, x.key.flags) == (0xB7, 1)
    x = M.as_input(0x06, False); assert (x.type, x.mouse.flags, x.mouse.data) == (0, 0x100, 2)
    x = M.as_input(0x0A, True); assert (x.mouse.flags, ctypes.c_long(x.mouse.data).value) == (0x800, -120)
    if ctypes.sizeof(ctypes.c_void_p) == 8: assert ctypes.sizeof(M._Input) == 40


def test_the_sign_comes_from_this_keyboard_only():
    got = []; w = KeyWatch(lambda k: None); w.on_code = lambda code, down: got.append((code, down))
    w._name = lambda h: 'HID#VID_36B5&PID_2F8F' if h == 7 else ''
    scan = SCAN[0x87]
    for event in ((8, scan, True), (0, scan, True), (7, scan, True), (7, scan, True), (7, scan, False), (7, scan, False)): w.feed(event)
    assert got == [(0x87, True), (0x87, False)]


def test_api(tmp_path, monkeypatch):
    from boog75_web import Boog75Api
    a = Boog75Api(driver=SimpleNamespace()); a._macros.path = tmp_path / 'm.json'; a._macros.windows = Fake(); a._light._listen = lambda *x: True
    a._driver.keymap_seen = bytes([0x87, 0]) * 81
    r = a.macros_put(macro([tap(65)])); assert r['ok'] and r['number'] == 1 and r['macros']['macros'][0]['sign'] == 0x86
    a._driver.keymap_seen = bytes([0x86, 0]) * 81; assert a.macros_put(macro([tap(66)]), 1)['ok'] and a.macros_put(macro([tap(66)]))['macros']['macros'][1]['sign'] == 0x87
    assert not a.macros_put(macro([]))['ok'] and not a.macros_put('x')['ok'] and a.macros_test(1)['ok'] and a.macros_quiet()['ok'] and a.macros_switch(False)['macros']['on'] is False
    assert not a.macros_switch(1)['ok'] and [m['id'] for m in a.macros_drop(1)['macros']['macros']] == [2] and a.macros_status()['ok']
    t = a.macros_export(); assert t['ok'] and a.macros_import(t['text'])['had'] == 1 and not a.macros_import('x')['ok'] and not a.macros_export(77)['ok']
    a._macros.stop()


def test_a_macro_stands_in_for_what_the_firmware_loses(rig):
    """Sound and program keys of DKS and Mod Tap (26.12.2026): one macro for each key and way of holding, never a second equal one."""
    m, fake = rig
    assert LOST == set(dict(GROUPS)['media']) | set(dict(GROUPS)['apps']) and LOST < ADVANCED and LOUDER < LOST and len(LOST) == 17 and LOST <= M.PLAYABLE & TARGETS
    loud, first = m.stand_in(0xAF, True); tap, second = m.stand_in(0xAF, False); pause, third = m.stand_in(0xB3, True)
    assert len({loud, tap, pause}) == 3 and (first, second, third) == (1, 2, 3) and [x['mode'] for x in m.list] == ['hold', 'once', 'once'] and [x['name'] for x in m.list] == ['Volume +, while held', 'Volume +', 'Play / Pause']
    assert m.stand_in(0xAF, True) == (loud, None) and m.stand_in(0xAF) == (tap, None) and m.stand_in(0xB3) == (pause, None) and len(m.list) == 3
    assert m.stand_in(0xB9, taken=[s for s in M.SIGNS if s not in (loud, tap, pause)][:1])[0] == [s for s in M.SIGNS if s not in (loud, tap, pause)][1]
    m.put(dict(name='Mine', mode='once', gap=500, times=1, steps=[dict(do='tap', key=0xAD)])); assert m.stand_in(0xAD)[1] is None         # the person's own one is as good
    # Held: the volume goes on, and one press is never lost, also if the key is up again before the macro starts.
    fake.pressed.add(loud); m.event(loud, True); end = time.monotonic() + 3
    while len(fake.sent) < 6 and time.monotonic() < end: time.sleep(.005)
    fake.pressed.clear(); m.event(loud, False)
    while m.status()['running'] and time.monotonic() < end: time.sleep(.005)
    assert len(fake.sent) >= 6 and len(fake.sent) % 2 == 0 and {x[2] for x in fake.sent} == {0xAF}; fake.sent.clear()
    m.event(tap, True); m.event(tap, False)
    while (m.status()['running'] or not fake.sent) and time.monotonic() < end: time.sleep(.005)
    assert [x[2:] for x in fake.sent] == [(0xAF, 1), (0xAF, 3)], fake.sent
    while len(m.list) < len(M.SIGNS): m.put(dict(name='x', mode='once', gap=50, times=len(m.list) + 1, steps=[dict(do='tap', key=65)]))
    with pytest.raises(ValueError, match='room'): m.stand_in(0xB0)
