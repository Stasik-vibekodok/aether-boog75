"""Remap 2.1.0: every key but Fn, every assignment that the model has confirmed, several keys in one write. No hardware."""
import json
from pathlib import Path

import pytest
import boog75_codes as T
from boog75_socd import ELIGIBLE, PLAIN_CODES
from boog75_dks import OUTPUTS, TARGETS
from drivers.boog75 import can_remap
from test_boog75_v19 import fullrig, ok, bind      # noqa: F401
from test_boog75_v16 import dks, mt, pair

PLAIN = bytes(v for c in PLAIN_CODES for v in (c, 0))


@pytest.fixture
def rig(fullrig):       # noqa: F811
    f, d, a, _ = fullrig
    f.map = PLAIN
    return f, d, a


def maps(f): return [p for p in f.writes if p[2] == 0x5A]


def test_names_and_groups():
    from boog75_macros import PLAYABLE
    codes = [o['code'] for o in T.options()]
    assert len(codes) == len(set(codes)) and set(codes) == T.TARGETS and all(o['label'] and o['ru'] and len(o['cap']) <= 8 for o in T.options())
    # Settings in Flash, the second chip, Fn and references are not offered (docs/SAFETY.md).
    assert not T.TARGETS & {0x94, 0x95, 0x96, 0x97, 0x98, 0x9B, 0x9C, *range(0xC7, 0xD0), 0xDA, 0xF2, 0xF3, 0xF5, 0xFA}
    assert T.TARGETS >= set(PLAIN_CODES) - {0xF5} and T.OFF not in PLAYABLE and len(T.CODE) == len(T.SCAN)


def test_advanced_keys_send_all_that_remap_offers_but_the_mouse():
    mouse = {1, 2, 4, 5, 6, 7, 0x0A, 0x0B, 0x0C}
    assert set(OUTPUTS) == T.TARGETS - mouse - {0} == T.ADVANCED and len(OUTPUTS) == 133
    assert set(TARGETS) == set(ELIGIBLE) == set(range(81)) - {T.FN}
    # What 2.6.0 and older offered is still there, so their assignments stay.
    assert set(OUTPUTS) >= {*range(0x30, 0x3A), *range(0x41, 0x5B), *range(0xBA, 0xC1), *range(0xDB, 0xDF), 8, 9, 13, 32, 37, 38, 39, 40, 160, 161, 162, 163}
    assert [o['code'] for o in T.options(T.ADVANCED)] == [o['code'] for o in T.options() if o['group'] not in ('mouse', 'off')]


def test_packets_of_every_assignment():
    from boog75_bindings import slot_packet
    from drivers.boog75 import validate_outgoing
    table = bytes((2, 2, 10, 3)) * 81
    for i, code in enumerate(OUTPUTS):
        other = OUTPUTS[(i + 1) % len(OUTPUTS)]
        mt = slot_packet(dict(kind='mt', slot=3, target=47, hold=code, tap=other, duration=200), table); validate_outgoing(mt); assert mt[13:17] == bytes((code, 0, other, 0))
        dks = slot_packet(dict(kind='dks', slot=14, target=47, depths=[10, 30, 30, 10], actions=[dict(code=code, spans=[[0, 3]]), dict(code=other, spans=[[1, 1]]), *[dict(code=0, spans=[])] * 2]), table)
        validate_outgoing(dks); assert dks[15] == code and dks[19] == other


def test_a_sign_used_by_an_advanced_key_is_no_sign_of_a_new_macro(rig, monkeypatch, tmp_path):
    import boog75_web as W
    _, _, a = rig; a._macros.path, a._macros.list = tmp_path / 'm.json', []; records = [dict(kind='dks', actions=[dict(code=0x87, spans=[]), dict(code=0, spans=[])]), dict(kind='mt', hold=0x86, tap=0x41), dict(kind='socd', pair=[1, 2])]
    class Journal:
        def __init__(self, driver): pass
        def status(self): return dict(records=records, off=[])
    monkeypatch.setattr(W, 'Bindings', Journal); assert a._signs_taken() == [0x87, 0x86]
    n = ok(a.macros_put(dict(name='x', mode='once', gap=50, times=1, steps=[dict(do='tap', key=1)])))['macros']['macros'][0]; assert n['sign'] == 0x85 and a._signs_taken() == [0x87, 0x86]
    records[1]['hold'] = 0x85; assert a._signs_taken() == [0x87]          # its own macro on Mod Tap
    monkeypatch.setattr(Journal, 'status', lambda self: 1 / 0); assert a._signs_taken() == []


def test_every_key_but_fn(rig):
    f, d, a = rig
    r = ok(a.read_keymap())
    assert r['remap_indices'] == [i for i in range(81) if i != 77] and not r['remap_undo'] and r['remap_taken'] == {}
    assert next(k for k in r['keymap'] if k['index'] == 14)['plain'] == 0x24
    r = ok(a.remap_key(14, 0x24, 0x2A))                         # Home becomes Print Screen
    home = r['keymap'][14]
    assert (home['label'], home['cap'], home['changed']) == ('Print Screen', 'PrtSc', True) and f.map[28:30] == b'\x2a\0' and r['remap_undo']
    assert not a.remap_key(77, 0xF5, 0x41)['ok'] and not a.remap_key(12, 0x7B, 0xF5)['ok'] and f.map[154:156] == b'\xf5\0'
    assert ok(a.undo_remap())['keymap'][14]['code'] == 0x24 and f.map == PLAIN


def test_several_keys_in_one_write(rig):
    f, d, a = rig
    n = len(maps(f))
    ok(a.remap_keys([[59, 0xA0, 0xA2], [70, PLAIN_CODES[70], 0xAF], [0, 0x1B, 0]]))
    assert len(maps(f)) == n + 3 and f.map[118] == 0xA2 and f.map[140] == 0xAF and f.map[0] == 0
    ok(a.undo_remap())
    assert f.map == PLAIN
    n = len(f.writes)
    for bad in ([], [[12, 0x7B, 0x2A], [12, 0x7B, 0x2D]], [[12, 0x7B, 0x2A], [13, 0x41, 0x2D]], [[12, 0x7B, 0x94]], [[12, 0x7B]], [[12, 0x7B, True]], 'x', [[77, 0xF5, 0]]):
        assert not a.remap_keys(bad)['ok'], bad
    assert all(p[2] != 0x5A for p in f.writes[n:]) and f.map == PLAIN


def test_undo_takes_back_only_what_it_knows(rig):
    f, d, a = rig
    ok(a.remap_key(12, 0x7B, 0x2A)); ok(a.remap_keys([[1, 0x70, 0xAD], [2, 0x71, 0xAE]]))
    ok(a.undo_remap()); assert f.map[2] == 0x70 and f.map[24] == 0x2A
    ok(a.undo_remap()); assert f.map == PLAIN
    assert not a.undo_remap()['ok']
    ok(a.remap_key(12, 0x7B, 0x2A)); f.map = f.map[:4] + b'\x41\0' + f.map[6:]            # another program
    assert not ok(a.read_keymap())['remap_undo'] and not a.undo_remap()['ok']


def test_a_backup_of_the_old_program_can_be_taken_back(rig):
    f, d, a = rig
    folder = Path.home() / 'BOOG75-backups'; folder.mkdir(exist_ok=True)
    after = PLAIN[:24] + b'\x7a\0' + PLAIN[26:]; f.map = after
    (folder / 'keymap-old.json').write_text(json.dumps(dict(schema=1, before=PLAIN.hex(), after=after.hex(), index=12)))
    assert ok(a.undo_remap())['keymap'][12]['code'] == 0x7B


def test_with_advanced_keys_the_other_keys_stay_free(rig):
    f, d, a = rig
    bind(a, 'dks', dks()); bind(a, 'socd', pair())
    r = ok(a.read_keymap())
    assert set(r['remap_taken']) == {32, 46, 48} and not {32, 46, 48, 77} & set(r['remap_indices']) and 59 in r['remap_indices']
    before = f.map
    r = ok(a.remap_keys([[59, 0xA0, 0x2A], [12, 0x7B, 0xAF]]))
    assert f.map[118] == 0x2A and f.map[64:66] == before[64:66] and r['remap_undo']
    for taken in ([32, 0xDA, 0x41], [32, 0x57, 0x41], [46, 0x41, 0x42]):
        assert not a.remap_keys([taken])['ok'], taken
    ok(a.undo_remap()); assert f.map == before
    # The journal knows it, so the Advanced Keys can still be changed and removed.
    ok(a.remap_key(59, 0xA0, 0x2A)); bind(a, 'mt', mt())
    for r in ok(a.bindings_status())['managed']['records']:
        ok(a.bindings_remove(r['id'], True))
    assert f.map == PLAIN[:118] + b'\x2a\0' + PLAIN[120:]


def test_a_remapped_key_cannot_get_an_advanced_key(rig):
    f, d, a = rig
    ok(a.remap_key(32, 0x57, 0x2A))
    assert not a.bindings_apply('dks', dks(), None, True, True)['ok']


def test_effects_find_a_remapped_key_by_any_symbol():
    from boog75_keys import OTHER
    from boog75_light import sources
    raw = bytearray(PLAIN); raw[28] = 0x2A; raw[2] = 0x2A
    assert sources(OTHER + 0x2A, bytes(raw)) == [1, 14] and sources(OTHER + 0x2A, PLAIN) == [] and sources(OTHER + 0x2A) == []


def test_rule():
    assert can_remap(0, b'\x1b\0', b'\x2a\0') and not can_remap(77, b'\xf5\0', b'\x41\0') and not can_remap(5, b'\x74\1', b'\x41\0')
    assert not can_remap(5, b'\xda\0', b'\x41\0') and not can_remap(5, b'\x74\0', b'\x98\0')
