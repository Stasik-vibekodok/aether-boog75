"""Own points of the first press: protocol, choice of keys, sending after power-on. Never hardware."""
import json, threading
from types import SimpleNamespace
import pytest
from apv1_codec import NAME, checksum, decode, encode, request, valid_wide
from boog75_distances import Distances
from boog75_points import Points
from boog75_web import Boog75Api
from drivers.boog75 import Boog75Driver
from test_boog75_preview import ORIGINAL
from test_boog75_light import SEEDS
from test_boog75_v12 import SocdDev


class PointDev(SocdDev):
    """R126 by default, R125 is silent to 0.1 mm, R132 (and so up to R137) knows more, R138 the choice of Continuous RT and its own number. firmware='R122' is silent to APV1, 'stock' is not of the R1xx family."""
    dead_events = 0

    def __init__(self):
        super().__init__()
        self.points, self.firmware, self.opened, self.here, self.numbers = [0] * 81, 'R126', True, True, [77] * 9
        self.lose, self.wrong, self.noise = 0, False, []

    def is_open(self): return self.opened
    def present(self): return self.here
    def open(self): self.opened = True
    def close(self): self.opened, self.rx = False, []
    def power_cycle(self): self.points, self.numbers = [0] * 81, [77] * 9      # the numbers hold anything

    def write(self, p):
        q = bytes(p[1:])
        if q[1] == 2 and q[12] == 0xA4:
            self.writes.append(p)
            r = bytearray(q)
            r[3:12] = bytes((8, 0x30, 0, 0x44, 0, 0, 0x11, 8, 1))
            if self.firmware != 'stock':
                for i in range(16, 20): r[i] ^= 255
            r[63] = checksum(r); self.rx.append(bytes(r)); return 65
        if q[1] != 0x36: return super().write(p)
        self.writes.append(p)
        op, key, value = q[8:11]
        new = self.firmware in ('R132', 'R138'); assert key != NAME or not op
        assert self.firmware == 'R138' or key > 80 or value & 63 < 41, 'only R138 may get the byte of an ordinary key'
        assert q == request(op, key, value, int.from_bytes(q[11:15], 'little'), new or key > 80)
        assert new or key < 81 or op == 0, 'only a question may be new to older firmware'
        if key == NAME and self.firmware != 'R138': return 65
        if self.firmware not in ('R125', 'R126', 'R132', 'R138') or self.firmware == 'R125' and value == 1 or key > 80 and not new: return 65
        if self.lose: self.lose -= 1; return 65
        place, at = (self.points, key) if key < 81 else ([138], 0) if key == NAME else (self.numbers, key - 81)
        if op: place[at] = value
        self.rx += self.noise
        r = bytearray(q); r[2] = 0xA1; r[10] = 9 if op and self.wrong else place[at]; r[63] = checksum(r)
        self.rx.append(bytes(r)); return 65


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setattr('drivers.boog75.Path.home', lambda: tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep', lambda _: None)
    monkeypatch.setattr('boog75_points.time.sleep', lambda _: None)
    dev = PointDev(); d = Boog75Driver(None, dev); d.connect = dev.open
    clock = SimpleNamespace(now=0.)
    def tick(): clock.now += .01; return clock.now
    api = Boog75Api(d)
    api._points = Points(d, api._lock, tmp_path / 'points.json', clock=tick); api._distances = Distances(d, tmp_path / 'distances.json')
    return SimpleNamespace(dev=dev, d=d, api=api, p=api._points, path=tmp_path / 'points.json', clock=tick)


def sets(dev): return [p for p in dev.writes if p[2] == 0x36 and p[9] == 1]


def test_read_changes_nothing_and_needs_no_consent(rig):
    r = rig.api.points_read()
    assert r['ok'] and r['points']['state'] == 'ready' and r['points']['values'] == [0] * 81
    assert r['points']['eligible'] == [k for k in range(81) if k != 77]
    assert not sets(rig.dev) and not rig.path.exists()


def test_set_remove_and_file(rig):
    r = rig.api.points_set([32, 46, 48], 20)['points']
    assert r['done'] == 3 and r['skipped'] == [] and [rig.dev.points[k] for k in (32, 46, 48)] == [20] * 3
    assert len(sets(rig.dev)) == 3 and json.loads(rig.path.read_text())['values'] == rig.dev.points
    assert rig.api.points_set([32], 0)['ok'] and rig.dev.points[32] == 0 and rig.dev.points[46] == 20
    # No other settings command, the tables are as before.
    assert bytes(rig.dev.raw) == ORIGINAL and not any(p[2] in (0x70, 0x5a, 0x60, 0x34, 0x18) for p in rig.dev.writes)


@pytest.mark.parametrize('keys,value', [([], 20), ([32, 32], 20), ([True], 20), ([81], 20), ([-1], 20), ('32', 20),
                                        ([32], -1), ([32], 35), ([32], True), ([32], 2.0), ([77], 20)])
def test_bad_input_sends_nothing(rig, keys, value):
    assert not rig.api.points_set(keys, value)['ok'] and not sets(rig.dev)


def test_only_keys_that_cannot_have_a_point_are_skipped(rig):
    rig.dev.raw[4*31+1] = 1                                                # RT off
    m = bytearray(rig.dev.map); m[2*32] = 0xDA; m[2*28] = 40; rig.dev.map = bytes(m)    # DKS on one, another symbol on the other
    r = rig.api.points_set([28, 31, 32, 77], 15)['points']
    assert r['skipped'] == [31, 32, 77] and rig.dev.points[28] == 15 and sum(rig.dev.points) == 15
    rig.dev.points[32] = 9; rig.p.live[32] = 9
    assert rig.api.points_set([32], 0)['ok'] and rig.dev.points[32] == 0   # taking away is always possible


@pytest.mark.parametrize('firmware', ['R122', 'stock'])
def test_other_firmware_is_told_and_can_be_changed_without_restart(rig, firmware):
    rig.dev.firmware = firmware
    r = rig.api.points_read(); assert r['ok'] and r['points']['state'] == 'absent'
    if firmware == 'stock': assert not any(p[2] == 0x36 for p in rig.dev.writes)
    assert not rig.api.points_set([32], 20)['ok'] and not sets(rig.dev) and not rig.path.exists()
    rig.dev.firmware = 'R125'
    assert rig.api.points_set([32], 20)['ok'] and rig.dev.points[32] == 20


def test_a_tenth_of_a_millimetre_needs_r126(rig):
    assert rig.api.points_set([32, 46], 1)['ok'] and rig.dev.points[32] == 1
    # Back on R125: 0.2 mm in the keyboard, 0.1 mm still in the file, and no endless attempts.
    rig.dev.firmware = 'R125'; rig.dev.power_cycle()
    assert rig.p.poll(slept=True) and [rig.dev.points[k] for k in (32, 46)] == [2, 2] and rig.p.saved[32] == 1 and not rig.p.poll()
    r = rig.api.points_set([33], 1); assert not r['ok'] and 'R126' in r['error'] and rig.dev.points[33] == 0
    assert rig.api.points_set([33], 2)['ok'] and rig.dev.points[33] == 2


def test_lost_replies_and_notices(rig):
    rig.api.points_read()
    rig.dev.noise = [bytes((4, 0x94, 1, 3)) + bytes(60)]                   # Fn and a light key at the same moment
    rig.dev.lose = 1
    assert rig.api.points_set([32], 20)['ok'] and rig.dev.points[32] == 20
    rig.dev.lose = 99
    assert not rig.api.points_set([33], 20)['ok'] and rig.p.live is None
    assert json.loads(rig.path.read_text())['values'][33] == 0             # the file knows only what was confirmed


def test_wrong_answer_is_an_error(rig):
    rig.api.points_read(); rig.dev.wrong = True
    assert not rig.api.points_set([32], 20)['ok'] and not rig.path.exists()


def test_sent_again_after_power_on_once(rig):
    rig.api.points_set([32, 46], 20)
    assert not rig.p.poll()                                                # still the same connection
    rig.dev.here = False; assert not rig.p.poll()
    rig.dev.power_cycle(); rig.dev.close(); rig.dev.here = True; before = len(sets(rig.dev))
    assert rig.p.poll() and [rig.dev.points[k] for k in (32, 46)] == [20, 20]
    assert len(sets(rig.dev)) == before + 2 and not rig.p.poll() and len(sets(rig.dev)) == before + 2
    rig.dev.power_cycle(); assert rig.p.poll(slept=True) and rig.dev.points[32] == 20


def test_a_new_program_start_uses_the_file(rig):
    rig.api.points_set([32], 20); rig.dev.power_cycle()
    p = Points(rig.d, threading.RLock(), rig.path, clock=rig.clock)
    assert p.saved[32] == 20 and p.poll() and rig.dev.points[32] == 20


def test_auto_can_be_switched_off(rig):
    rig.api.points_set([32], 20); assert rig.api.points_auto(False) == {'ok': True, 'auto': False}
    rig.dev.power_cycle(); n = len(rig.dev.writes); assert not rig.p.poll(slept=True) and len(rig.dev.writes) == n
    assert rig.api.points_read()['points']['values'][32] == 0
    assert rig.api.points_auto(True)['auto'] and rig.p.poll() and rig.dev.points[32] == 20
    assert not rig.api.points_auto(1)['ok']


def test_nothing_is_sent_without_saved_points_or_after_disconnect(rig):
    assert not rig.p.poll() and not rig.dev.writes
    rig.api.points_set([32], 20); rig.api.disconnect(); n = len(rig.dev.writes)
    assert not rig.p.poll() and not rig.p.poll(slept=True) and len(rig.dev.writes) == n and not rig.dev.opened


def test_write_lock_is_respected(rig):
    rig.api.points_set([32], 20); rig.dev.power_cycle(); n = len(sets(rig.dev)); rig.d._lock_writes('test')
    assert not rig.api.points_set([33], 20)['ok']; rig.p.poll(slept=True)
    assert len(sets(rig.dev)) == n and rig.dev.points == [0] * 81


@pytest.mark.parametrize('text', ['', '{}', '[]', '{"values":[1],"auto":true}', json.dumps({'values': [99] * 81, 'auto': True}),
                                  json.dumps({'values': [20] * 81, 'auto': 1})])
def test_damaged_file_means_no_points(rig, text):
    rig.path.write_text(text)
    p = Points(rig.d, threading.RLock(), rig.path); assert p.saved == [0] * 81 and p.auto


def test_rt_mode_can_be_changed_beside_points(rig):
    rig.api.points_set([32], 20)
    # Mode changes need a journal of advanced keys, present and empty.
    r = rig.api.bindings_apply('toggle', {'target': 49}, None, True); assert r['ok'], r
    assert rig.api.bindings_remove(r['managed']['records'][0]['id'], True)['ok']
    r = rig.api.apply([32], '1.0', '0.5', 1, True)
    assert r['ok'], r
    assert 32 not in rig.api.points_read()['points']['eligible'] and rig.api.points_set([32], 0)['ok']


def test_a_point_set_while_saved_ones_are_sent_is_kept(rig):
    rig.api.points_set([32, 46], 20); rig.dev.power_cycle(); once = []
    def between(pause):                                                    # the window gets its turn between two groups of keys
        if len(sets(rig.dev)) >= 3 and not once:
            once.append(1); assert rig.api.points_set([5], 12)['ok']
    import boog75_points
    boog75_points.time.sleep = between
    assert rig.p.poll(slept=True) and once
    assert rig.dev.points[5] == 12 and rig.api.points_set([60], 9)['ok']
    assert [rig.p.saved[k] for k in (5, 32, 46, 60)] == [12, 20, 20, 9] == [rig.dev.points[k] for k in (5, 32, 46, 60)]


def test_a_quick_replug_is_a_new_connection_even_at_the_same_address(rig):
    # Python often gives a new handle the address of the old one, so id() alone does not tell them apart.
    rig.api.points_set([32], 20); assert not rig.p.poll()
    rig.d.disconnect(); rig.dev.power_cycle(); rig.d.connect()             # between two polls, nobody saw it missing
    assert rig.p.poll() and rig.dev.points[32] == 20 and not rig.p.poll()

@pytest.mark.parametrize('seed', SEEDS)
def test_points_survive_random_trouble(rig, seed):
    """Power cycles, lost replies and changes from the window, also between two groups of keys. In the end the
    keyboard, the file and the window agree, and a key holds what the person set last."""
    import random, boog75_points
    r = random.Random(seed); want = [0] * 81; busy = [False]
    def edit():
        keys, v = r.sample([k for k in range(81) if k != 77], r.randint(1, 5)), r.choice((0, r.randint(1, 34)))
        if rig.api.points_set(keys, v)['ok']:
            for k in keys: want[k] = v
        else: unsure.update(keys)
    def between(pause):
        if not busy[0] and r.random() < .15:
            busy[0] = True; edit(); busy[0] = False
    boog75_points.time.sleep = between; unsure = set()
    for _ in range(120):
        x = r.random()
        if x < .15: rig.dev.power_cycle(); rig.d.disconnect()
        elif x < .2: rig.dev.power_cycle(); rig.d.disconnect(); rig.dev.here = False
        elif x < .3: rig.dev.here = True
        elif x < .4: rig.dev.lose = r.randint(1, 3)
        elif x < .7 and rig.dev.here: edit()
        elif x < .75 and rig.dev.here: rig.api.points_read()
        # After an uncertain edit, explicitly accept the saved target before continuing.
        if rig.p.incomplete:
            assert not rig.p.auto and not rig.p.poll()
            assert rig.api.points_auto(True)['ok']
        try: rig.p.poll()
        except OSError: rig.p.seen = None
    rig.dev.here, rig.dev.lose, busy[0] = True, 0, True
    for _ in range(3): rig.p.poll()
    shown = rig.api.points_read()['points']['values']
    assert rig.dev.points == rig.p.saved == shown == json.loads(rig.path.read_text())['values']
    assert all(shown[k] == want[k] for k in range(81) if k not in unsure)

def test_a_quick_replug_is_noticed_while_nothing_else_uses_the_keyboard(rig):
    # The old handle stays open, only its reads and writes fail. No effect runs that would notice it.
    rig.api.points_set([32], 20); assert not rig.p.poll(); n = len(rig.dev.writes); read, close = rig.dev.read_soft, rig.dev.close
    assert not rig.p.poll() and len(rig.dev.writes) == n                   # looking costs no packet
    def dead(*a): raise IOError('HID read failed')
    def drop(): rig.dev.read_soft = read; close()
    rig.dev.power_cycle(); rig.dev.read_soft, rig.dev.close = dead, drop
    assert rig.p.poll() and rig.dev.points[32] == 20 and not rig.p.poll()


# ---- the settings of R132
def wish(on=True, keys=(32, 46), low=(46,), bottom=True):
    return {'adaptive': {'on': on, 'keys': list(keys), 'zones': [12, 28], 'distances': [[8, 6], [3, 2], [1, 1]]}, 'bottom': {'on': bottom, 'keys': list(low), 'depth': 4}}


def test_r132_takes_the_middle_point_and_older_firmware_gets_the_nearest(rig):
    r = rig.api.points_set([75], 35); assert not r['ok'] and 'R134' in r['error'] and not sets(rig.dev)
    rig.dev.firmware = 'R132'; rig.d.disconnect()
    assert rig.api.points_set([75], 35)['points']['values'][75] == 35 and rig.dev.points[75] == 35
    d = json.loads(rig.path.read_text()); assert d['values'][75] == 1 and d['half'] == [75]      # 1.30.0 reads it as 0.1
    assert Points(rig.d, threading.RLock(), rig.path).saved[75] == 35
    for firmware, value in (('R126', 1), ('R125', 2)):
        rig.dev.firmware = firmware; rig.dev.power_cycle(); assert rig.p.poll(slept=True) and rig.dev.points[75] == value
        assert rig.api.points_set([32], 20)['ok'] and rig.p.saved[75] == 35                      # the wish stays in the file
    rig.dev.firmware = 'R132'; rig.dev.power_cycle(); assert rig.p.poll(slept=True) and rig.dev.points[75] == 35


def test_fine_settings_need_r132_and_say_so(rig):
    r = rig.api.points_read()['points']; assert r['fine']['state'] == 'absent' and not r['fine']['adaptive']['on']
    r = rig.api.fine_set(wish()); assert not r['ok'] and 'R134' in r['error'] and not sets(rig.dev) and not rig.path.exists()


def test_fine_settings_numbers_first_then_keys(rig):
    rig.dev.firmware = 'R132'; assert rig.api.points_read()['points']['fine']['state'] == 'ready' and not sets(rig.dev)
    rig.api.points_set([32], 20); n = len(sets(rig.dev)); r = rig.api.fine_set(wish())['points']
    assert rig.dev.points[32] == 20 | 0x40 and rig.dev.points[46] == 0xC0 and rig.dev.numbers == [12, 28, 8, 6, 3, 2, 1, 1, 4]
    assert [p[10] > 80 for p in sets(rig.dev)[n:]] == [True] * 9 + [False] * 2 and r['values'][32] == 20 and r['fine']['adaptive']['zones'] == [12, 28]
    assert rig.api.points_set([46], 9)['ok'] and rig.dev.points[46] == 9 | 0xC0                   # a new point keeps the bits
    n = len(sets(rig.dev)); new = wish(keys=(46, 47)); new['adaptive']['zones'] = [15, 28]; assert rig.api.fine_set(new)['ok']
    assert [p[10] for p in sets(rig.dev)[n:]] == [32, 81, 47] and rig.dev.points[32] == 20         # out, number, in
    assert rig.api.fine_set(wish(False, bottom=False))['ok'] and [rig.dev.points[k] for k in (32, 46, 47)] == [20, 9, 0]
    assert bytes(rig.dev.raw) == ORIGINAL


def test_fine_settings_come_back_after_power_on(rig):
    rig.dev.firmware = 'R132'; rig.api.fine_set(wish()); rig.dev.power_cycle(); assert rig.p.poll(slept=True)
    assert rig.dev.points[32] == 0x40 and rig.dev.numbers == [12, 28, 8, 6, 3, 2, 1, 1, 4] and not rig.p.poll()
    p = Points(rig.d, threading.RLock(), rig.path, clock=rig.clock); rig.dev.power_cycle(); assert p.poll() and rig.dev.points[46] == 0xC0
    rig.dev.firmware = 'R126'; rig.dev.power_cycle(); n = len(sets(rig.dev)); rig.p.poll(slept=True); assert len(sets(rig.dev)) == n
    # Own points alone may be taken away: the bits are not touched without automatic sending either.
    rig.dev.firmware = 'R132'; rig.api.points_auto(False); rig.dev.power_cycle(); rig.d.disconnect(); assert rig.api.points_set([32], 5)['ok'] and rig.dev.points[32] == 5


@pytest.mark.parametrize('spoil', [lambda f: f.pop('bottom'), lambda f: f['adaptive'].update(zones=[28, 12]), lambda f: f['adaptive'].update(zones=[5]), lambda f: f['adaptive'].update(keys=[77]),
                                   lambda f: f['adaptive'].update(keys=[1, 1]), lambda f: f['adaptive'].update(distances=[[0, 1]] * 3), lambda f: f['adaptive'].update(distances=[[1, 41]] * 3),
                                   lambda f: f['bottom'].update(depth=21), lambda f: f['bottom'].update(on=1), lambda f: f['bottom'].update(depth=True)])
def test_bad_fine_settings_send_nothing(rig, spoil):
    rig.dev.firmware = 'R132'; f = wish(); spoil(f); assert not rig.api.fine_set(f)['ok'] and not sets(rig.dev)
    rig.path.write_text(json.dumps({'values': [3] * 81, 'auto': True, 'fine': f})); p = Points(rig.d, threading.RLock(), rig.path); assert not p.fine['adaptive']['on']


def test_lost_replies_while_fine_settings_are_written(rig):
    rig.dev.firmware = 'R132'; rig.api.points_read(); rig.dev.lose = 1; assert rig.api.fine_set(wish())['ok'] and rig.dev.points[46] == 0xC0
    rig.dev.lose = 99; assert not rig.api.fine_set(wish(False))['ok'] and rig.p.live is None and rig.p.fine['adaptive']['on']


# ---- the choice of R138: Continuous Rapid Trigger or the ordinary one
def test_the_byte_of_a_key():
    every = {encode(p, b, u) for p in range(36) for b in (0, 0x40, 0x80, 0xC0) for u in (False, True)}
    assert len(every) == 36 * 4 + 35 * 2 and every == {v for v in range(256) if valid_wide(5, v)}
    for p in range(36):
        for b in (0, 0x40, 0x80, 0xC0):
            assert decode(encode(p, b, False)) == (p, b, False) and decode(encode(p, b, True)) == ((p, b, False) if p == 35 else (p, b & 0x80, True))
    assert valid_wide(NAME, 0) and not valid_wide(NAME, 1) and not any(valid_wide(k, 0) for k in (90, 154, 156, 255, -1)) and not any(valid_wide(85, v) for v in (41, 64, 255))
    with pytest.raises(ValueError): request(1, NAME, 0, 5, True)


def new(rig): rig.dev.firmware = 'R138'; rig.d.disconnect(); return rig.api.points_read()['points']


def test_older_firmware_has_no_choice_and_gets_nothing(rig):
    for firmware, asked in (('R126', 0), ('R132', 2)):
        rig.dev.firmware = firmware; rig.d.disconnect(); n = len(rig.dev.writes); r = rig.api.points_read()['points']
        assert r['crt'] == dict(state='absent', off=[], number=None) and sum(p[2] == 0x36 and p[10] == NAME for p in rig.dev.writes[n:]) == asked
        r = rig.api.crt_set([32], False); assert not r['ok'] and 'R138' in r['error'] and not sets(rig.dev) and not rig.path.exists()
    # Nobody waits for this answer without a reason: at power-on it is asked only when a key needs it.
    rig.api.points_set([32], 20); rig.dev.power_cycle(); n = len(rig.dev.writes); assert rig.p.poll(slept=True) and not any(p[2] == 0x36 and p[10] == NAME for p in rig.dev.writes[n:])


def test_the_choice_keeps_everything_else_of_a_key(rig):
    r = new(rig); assert r['crt'] == dict(state='ready', off=[], number=138) and not sets(rig.dev) and rig.api._firmware.name == 'R138'
    rig.api.points_set([32, 33], 20); rig.api.points_set([34], 30); rig.api.fine_set(wish(keys=(32,), low=(33, 34)))
    r = rig.api.crt_set([32, 33, 34, 35, 77], False)['points']; assert r['done'] == 4 and r['skipped'] == [77] and r['crt']['off'] == [32, 33, 34, 35]
    assert [rig.dev.points[k] for k in (32, 33, 34, 35)] == [encode(20, 0, True), encode(20, 0x80, True), encode(30, 0x80, True), encode(0, 0, True)]
    assert [r['values'][k] for k in (32, 33, 34, 35)] == [20, 20, 30, 0] and json.loads(rig.path.read_text())['usual'] == [32, 33, 34, 35] and json.loads(rig.path.read_text())['values'][34] == 30
    rig.api.points_set([33, 34], 5); assert rig.dev.points[33] == rig.dev.points[34] == encode(5, 0x80, True)
    # 0.15 mm has no ordinary form. The wish stays and counts again with the next point.
    rig.api.points_set([33], 35); assert rig.dev.points[33] == 35 | 0x80 and rig.p.usual == [32, 33, 34, 35]; rig.api.points_set([33], 6); assert rig.dev.points[33] == encode(6, 0x80, True)
    # Fine settings go beside it, but not Adaptive. It comes back with Continuous.
    rig.api.fine_set(wish(keys=(32, 40), low=(34,))); assert [rig.dev.points[k] for k in (32, 33, 34, 40)] == [encode(20, 0, True), encode(6, 0, True), encode(5, 0x80, True), 0x40]
    n = len(sets(rig.dev)); r = rig.api.crt_set([32, 33, 34], True)['points']; assert r['crt']['off'] == [35] and [rig.dev.points[k] for k in (32, 33, 34)] == [20 | 0x40, 6, 5 | 0x80] and len(sets(rig.dev)) == n + 3
    n = len(sets(rig.dev)); assert rig.api.crt_set([32], True)['ok'] and len(sets(rig.dev)) == n and bytes(rig.dev.raw) == ORIGINAL


def test_the_choice_comes_back_after_power_on_and_waits_out_older_firmware(rig):
    new(rig); rig.api.crt_set([32, 46], False); assert not rig.p.poll(); rig.dev.power_cycle(); assert rig.p.poll(slept=True) and [rig.dev.points[k] for k in (32, 46)] == [41, 41] and not rig.p.poll()
    p = Points(rig.d, threading.RLock(), rig.path, clock=rig.clock); assert p.usual == [32, 46]; rig.dev.power_cycle(); assert p.poll() and rig.dev.points[46] == 41
    rig.dev.firmware = 'R132'; rig.dev.power_cycle(); n = len(sets(rig.dev)); assert rig.p.poll(slept=True) and len(sets(rig.dev)) == n and rig.p.usual == [32, 46]
    rig.dev.firmware = 'R138'; rig.dev.power_cycle(); assert rig.p.poll(slept=True) and rig.dev.points[32] == 41
    # Without automatic sending the keyboard starts with Continuous, and the window says what was wished only after it is set again.
    rig.api.points_auto(False); rig.dev.power_cycle(); rig.d.disconnect(); assert rig.api.points_set([32], 5)['ok'] and rig.dev.points[32] == 5


def test_a_program_start_reads_a_keyboard_with_ordinary_keys(rig):
    new(rig); rig.api.points_set([0], 30); rig.api.crt_set([0, 32], False); rig.path.unlink(); rig.api._points = Points(rig.d, rig.api._lock, rig.path, clock=rig.clock); rig.api._points.auto = False
    r = rig.api.points_read(); assert r['ok'] and r['points']['values'][0] == 30 and rig.dev.points[32] == 41


@pytest.mark.parametrize('other', ['stock', 'R122', 'R125', 'R137'])
def test_the_number_does_not_outlive_the_firmware(rig, other):
    r = new(rig); assert r['crt']['number'] == 138
    rig.dev.firmware = other; rig.dev.power_cycle(); rig.d.disconnect(); r = rig.api.points_read()['points']
    assert r['crt']['number'] is None and rig.api._points.number is None and r['crt']['state'] == 'absent'


@pytest.mark.parametrize('keys,on', [([], False), ([32, 32], False), ([True], False), ([81], False), ([-1], True), ('32', True), ([32], 1), ([32], None), ([77], False)])
def test_a_bad_choice_sends_nothing(rig, keys, on):
    new(rig); assert not rig.api.crt_set(keys, on)['ok'] and not sets(rig.dev) and not rig.path.exists()


def test_a_damaged_list_of_ordinary_keys(rig):
    for usual, good in (([5, 5, 77, 81, -1, True, 'x', 9], [5, 9]), (None, []), (7, [])):
        rig.path.write_text(json.dumps({'values': [3] * 81, 'auto': True, 'usual': usual})); p = Points(rig.d, threading.RLock(), rig.path); assert p.usual == good and p.saved[0] == 3


@pytest.mark.parametrize('seed', SEEDS)
def test_the_choice_survives_random_trouble(rig, seed):
    """As above, with firmware R138: points, the choice and Adaptive are changed while replies are lost and the keyboard comes and goes."""
    import random
    r = random.Random(seed); new(rig); point, usual, bad = [0] * 81, set(), set()
    for _ in range(150):
        x = r.random(); keys = r.sample([k for k in range(81) if k != 77], r.randint(1, 5))
        if x < .12: rig.dev.power_cycle(); rig.d.disconnect()
        elif x < .2: rig.dev.lose = r.randint(1, 3)
        elif x < .45:
            v = r.choice((0, 35, r.randint(1, 34)))
            if rig.api.points_set(keys, v)['ok']:
                for k in keys: point[k] = v
            else: bad.update(keys)
        elif x < .75:
            on = r.random() < .5
            if rig.api.crt_set(keys, on)['ok']: usual = usual - set(keys) if on else usual | set(keys)
            else: bad.update(keys)
        elif x < .85: rig.api.fine_set(wish(r.random() < .5, keys=keys, low=keys[:2]))
        elif x < .9: rig.api.points_read()
        # After an uncertain edit, explicitly accept the saved target before continuing.
        if rig.p.incomplete:
            assert not rig.p.auto and not rig.p.poll()
            assert rig.api.points_auto(True)['ok']
        try: rig.p.poll()
        except OSError: rig.p.seen = None
    rig.dev.lose = 0
    for _ in range(3): rig.p.poll()
    shown = rig.api.points_read()['points']; assert shown['crt']['state'] == 'ready' and shown['values'] == rig.p.saved
    assert rig.dev.points == [encode(v, rig.p._bits(k), k in rig.p.usual) for k, v in enumerate(rig.p.saved)] == rig.p.live
    assert all(rig.p.saved[k] == point[k] and (k in rig.p.usual) == (k in usual) for k in range(81) if k not in bad)
