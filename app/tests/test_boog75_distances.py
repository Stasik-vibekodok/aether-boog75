"""Press and Release against what was set: a reset of the keyboard, the way back, and the time R134 is careful. Never hardware."""
import json
import pytest
import boog75_keys as K
from boog75_distances import Distances
from boog75_usb import UsbTrace
from test_boog75_points import rig, sets, wish  # noqa: F401  rig is a fixture
from boog75_points import Points

FACTORY = bytes(v for i in range(81) for v in (i, 2, 10, 10))


@pytest.fixture
def pad(rig, tmp_path):
    rig.file = tmp_path / 'distances.json'
    rig.api._distances = rig.t = Distances(rig.d, rig.file)
    rig.dev.raw[:] = FACTORY
    return rig


def lost(pad): return [k['index'] for k in pad.api.safety_status()['table']['lost']]
def reset(pad): pad.dev.raw[:] = FACTORY


def test_the_first_reading_is_only_remembered(pad):
    assert pad.api.safety_status()['table'] == dict(lost=[], reset=False, old=False, broken=None, unsaved=False) and not pad.file.exists()
    assert pad.api.read()['ok'] and lost(pad) == [] and bytes.fromhex(json.loads(pad.file.read_text())['table']) == FACTORY


def test_a_reset_is_told_and_nothing_is_written_until_asked(pad):
    pad.api.read(); assert pad.api.apply([32, 46], '0.1', '0.2')['ok'] and pad.api.apply([5], '4.0', '4.0')['ok'] and lost(pad) == []
    reset(pad); n = len(pad.dev.writes); assert pad.api.read()['ok']
    r = pad.api.safety_status()['table']; assert r['reset'] and r['lost'] == [dict(index=5, mode=2, make=4.0, release=4.0), *(dict(index=k, mode=2, make=.1, release=.2) for k in (32, 46))]
    assert not any(p[2] == 0x70 for p in pad.dev.writes[n:]) and bytes(pad.dev.raw) == FACTORY
    # A new program start knows it too.
    pad.api._distances = Distances(pad.d, pad.file); assert lost(pad) == [5, 32, 46]
    r = pad.api.distances_restore(); assert r['ok'], r
    assert bytes(pad.dev.raw[4*32:4*32+4]) == bytes((32, 2, 1, 2)) and bytes(pad.dev.raw[20:24]) == bytes((5, 2, 40, 40)) and sum(a != b for a, b in zip(pad.dev.raw, FACTORY)) == 6
    assert lost(pad) == [] and r['backup'] and len(r['keys']) == 81


def test_leaving_it_as_it_is(pad):
    pad.api.read(); pad.api.apply([32], '0.1', '0.2'); reset(pad); pad.api.read(); assert lost(pad) == [32]
    n = len(pad.dev.writes); assert pad.api.distances_keep() == {'ok': True} and lost(pad) == [] and len(pad.dev.writes) == n
    assert Distances(pad.d, pad.file).want == FACTORY


def test_one_new_value_does_not_forget_the_other_keys(pad):
    pad.api.read(); pad.api.apply([32, 46, 47], '0.1', '0.2'); reset(pad); pad.api.read()
    assert pad.api.apply([46], '0.5', '0.5')['ok'] and lost(pad) == [32, 47] and not pad.api.safety_status()['table']['reset']
    assert pad.api.apply([47], '1.0', '1.0')['ok'] and lost(pad) == [32]          # chosen on purpose, though the keyboard had it already
    assert pad.api.distances_restore()['ok'] and [bytes(pad.dev.raw[4*k+2:4*k+4]) for k in (32, 46, 47)] == [b'\x01\x02', b'\x05\x05', b'\x0a\x0a']


def test_a_change_from_outside_is_not_called_a_reset(pad):
    pad.api.read(); pad.dev.raw[4*32+2] = 7; pad.api.read(); r = pad.api.safety_status()['table']
    assert [k['index'] for k in r['lost']] == [32] and not r['reset']


def test_rt_off_comes_back_and_keys_with_own_distances_are_left_out(pad):
    pad.dev.raw[4*31+1:4*31+4] = bytes((1, 20, 10)); pad.api.read(); reset(pad); pad.dev.raw[4*40+1] = 5; pad.api.read(); assert lost(pad) == [31]
    pad.dev.raw[4*40+1] = 2; pad.api.read(); assert pad.api.distances_restore()['ok'] and bytes(pad.dev.raw[4*31:4*31+4]) == bytes((31, 1, 20, 10))


def test_a_profile_is_what_the_person_wants(pad, tmp_path):
    from boog75_profiles import Profiles
    pad.api._profiles = Profiles(tmp_path / 'profiles'); pad.api.read(); assert pad.api.save_profile('flat')['ok']
    pad.api.apply([32], '0.1', '0.2'); reset(pad); pad.api.read(); assert lost(pad) == [32]
    assert pad.api.load_profile('flat')['ok'] and lost(pad) == []


def test_a_write_that_was_taken_back_changes_nothing(pad):
    pad.api.read(); pad.api.apply([32], '0.1', '0.2'); reset(pad); pad.api.read(); want = pad.t.want
    a, b, c = FACTORY, bytearray(FACTORY), bytearray(FACTORY); b[4*32+2] = 9; c[4*33+2] = 9; b, c = bytes(b), bytes(c)
    pad.t.wrote(a, b); pad.t.wrote(b, c); assert pad.t.want != want
    pad.t.wrote(c, b); pad.t.wrote(b, a); assert pad.t.want == want == Distances(pad.d, pad.file).want


def test_write_lock_and_silence(pad):
    pad.api.read(); pad.api.apply([32], '0.1', '0.2'); reset(pad); pad.api.read(); pad.d._lock_writes('test'); n = len(pad.dev.writes)
    assert not pad.api.distances_restore()['ok'] and not any(p[2] == 0x70 for p in pad.dev.writes[n:]) and lost(pad) == [32]


def test_the_window_is_told_that_the_keyboard_was_away(pad):
    pad.api.read(); assert not pad.api.safety_status()['table']['old']
    pad.d.disconnect(); pad.d.connect(); assert pad.api.safety_status()['table']['old']
    pad.api.read(); assert not pad.api.safety_status()['table']['old']


@pytest.mark.parametrize('text', ['', '{}', '[]', '{"table": 5}', '{"table": "00"}', json.dumps({'table': bytes(324).hex()})])
def test_a_damaged_file_is_as_none(pad, text):
    pad.file.write_text(text); assert Distances(pad.d, pad.file).want is None


def test_a_file_that_cannot_be_saved_is_no_failed_write(pad, monkeypatch):
    pad.api.read(); monkeypatch.setattr('boog75_distances.os.replace', lambda *a: (_ for _ in ()).throw(PermissionError('busy')))
    assert pad.api.apply([32], '0.1', '0.2')['ok'] and lost(pad) == [] and not list(pad.file.parent.glob('*.tmp'))


# ---- the first questions: own points, the settings of R132
def test_two_lost_replies_do_not_hide_the_settings(rig):
    rig.dev.firmware = 'R132'; rig.dev.lose = 2; r = rig.api.points_read()['points']; assert r['state'] == 'ready'
    ask = rig.p._ask
    def second(op, key, value=0):           # the first question is answered, two about the settings are lost
        if key == 81 and rig.p.wide is None and not once: once.append(1); rig.dev.lose = 2
        return ask(op, key, value)
    rig.d.disconnect(); once = []; rig.p._ask = second; r = rig.api.points_read()['points']; assert once
    assert r['state'] == 'ready' and r['fine']['state'] == 'ready' and not sets(rig.dev)


def test_older_firmware_is_asked_three_times_in_a_connection_and_the_light_gets_its_turns(rig):
    asked = lambda: sum(p[2] == 0x36 and p[10] > 80 for p in rig.dev.writes)
    rig.api.points_set([32], 20); assert asked() == 3 and rig.p.wide is False
    rig.dev.power_cycle(); rig.p.seen = None; turns = []
    class Gate:
        def __enter__(self): turns.append(0)
        def __exit__(self, *a): turns[-1] = asked() - sum(turns[:-1]) - before
    before = asked(); rig.p.gate = Gate(); assert rig.p.poll() and asked() == before     # the same connection
    rig.d.disconnect(); rig.dev.power_cycle(); assert rig.p.poll() and asked() == before + 3 and max(turns) == 1


def test_esc_with_adaptive_is_read_after_a_program_start(rig):
    # Key 0 is asked before the program knows that the byte of a key may carry two bits more.
    rig.dev.firmware = 'R132'; assert rig.api.fine_set(wish(keys=(0, 32), low=(0,)))['ok']
    rig.api._points = Points(rig.d, rig.api._lock, rig.path, clock=rig.clock); r = rig.api.points_read(); assert r['ok'], r
    assert r['points']['fine']['state'] == 'ready' and rig.dev.points[0] == 0xC0


# ---- the USB trace
def test_own_points_are_in_the_trace_and_depth_is_not(rig):
    rig.dev.firmware = 'R132'; rig.api.points_set([32], 20); seen = [bytes.fromhex(f['hex']) for f in rig.d.usb_trace.frames if f['hex'].startswith('00 36')]
    assert {(p[2], p[8], p[9], p[10]) for p in seen} >= {(0, 1, 32, 20), (0xA1, 1, 32, 20), (0, 0, 81, 0)} and all(p[4:8] == b'APV1' for p in seen)
    t = UsbTrace(); from boog75_light import depth_query
    q = bytearray(depth_query(1)); t.record('TX', bytes(q)); q[2] = 0xA1; t.record('RX', bytes(q)); t.record('RX', b'\x00\x36'); assert not t.frames


# ---- R134 is careful after a pause
def test_careful_as_the_firmware():
    now = [100.]; w = K.KeyWatch(lambda k: None, clock=lambda: now[0]); w._is_ours = lambda h: True
    assert w.careful() is None                                              # not listening
    w.ok = True; assert w.careful() is None                                 # what was before is not known
    now[0] += 14; assert w.careful() is None
    now[0] += .2; assert w.careful() is True
    w.feed((1, 0x1E, True)); assert w.careful() is True; now[0] += 1; w.feed((1, 0x1E, False)); now[0] += 3.1; assert w.careful() is True
    now[0] += .2; assert w.careful() is False
    w.feed((1, 0x1F, True)); now[0] += 30; assert w.careful() is False      # a held key is no rest
    w.feed((1, 0x1F, False)); now[0] += 13; assert w.careful() is False; w.feed((1, 0x1E, True)); w.feed((1, 0x1E, False)); assert w.careful() is False
    now[0] += 14.2; assert w.careful() is True


def test_the_window_asks_for_it_without_usb(rig):
    n = len(rig.dev.writes); rig.api._light.keys.careful = lambda: True
    assert rig.api.first_press() == {'ok': True, 'careful': True} and len(rig.dev.writes) == n
