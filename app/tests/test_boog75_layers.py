"""The keys with Fn (2.16.0): what may be written, what is remembered, Undo, a lost answer, a reset, a firmware update and a profile."""
import json
import pytest
from boog75_codes import EMPTY, LAYER_HELD, LAYER_TARGETS, LAYERS, NAMES, TARGETS, layer_ok
from boog75_layers import Layers
from drivers.boog75 import layer_packet, validate_outgoing
from test_boog75_update import pad, bus  # noqa: F401  the whole keyboard behind the API


def sent(dev): return [(p[5], p[6], p[7]) for p in dev.writes if p[2] == 0x1C]


def test_only_what_the_maker_allows():
    assert all(len(m) == 81 for m in LAYERS.values()) and set(c for m in LAYERS.values() for c in m) | LAYER_TARGETS <= set(NAMES)
    assert LAYER_TARGETS - TARGETS == {0xC7, 0xCC, 0xCD, 0xFA} and not LAYER_TARGETS & {0xF3, 0xF4, 0xF5, 0x94, 0x95, 0xCE, 0xCF, 0xDA, 0x98}
    assert all(77 in k and {59, 70} <= k for k in LAYER_HELD.values()) and {74, 76} <= LAYER_HELD[2] & LAYER_HELD[3] and not {74, 76} & LAYER_HELD[1]
    assert layer_ok(1, 42, 0x94) and not layer_ok(1, 41, 0x94) and layer_ok(2, 20, EMPTY) and not layer_ok(1, 20, EMPTY)      # the maker's own code only on its key
    p = layer_packet(2, 20, 0x5A); assert p[:9] == bytes((0, 0, 0x1C, 0, 4, 2, 20, 0x5A, 0)) and validate_outgoing(p) == p
    for bad in ((0, 20, 0x5A), (4, 20, 0x5A), (1, 77, 0x5A), (1, 81, 0x5A), (1, 0, 0x5A), (2, 74, 0x5A), (1, 20, 0xF5), (1, 20, 0xDA), (1, 20, 0xF4), (True, 20, 0x5A)):
        with pytest.raises(ValueError): layer_packet(*bad)
    for at, value in ((5, 0), (6, 77), (7, 0xDA), (8, 1), (9, 1), (4, 8)):
        q = bytearray(p); q[at] = value; q[-1] = (0x55 - sum(q[1:-1])) & 255
        with pytest.raises(ValueError): validate_outgoing(bytes(q))


def test_write_remember_undo(pad):
    api, dev = pad.api, pad.dev; s = api.layers_read()['layers']; assert not dev.writes and not s['undo'] and [k['code'] for k in s['maps'][1]] == list(LAYERS[1])
    r = api.layers_write([[1, 20, 0x5A], [2, 21, 0xAF], [1, 41, 0x2A]]); assert r['ok'], r
    assert sent(dev) == [(1, 20, 0x5A), (1, 41, 0x2A), (2, 21, 0xAF)] and not [p for p in dev.writes if p[2] == 0x5A]
    assert r['layers']['maps'][1][20] == dict(index=20, code=0x5A, plain=0x35, own=0x35, unsure=False) and r['layers']['undo']
    assert Layers(pad.d, pad.folder / 'layers.json').entries() == [[1, 20, 0x5A], [1, 41, 0x2A], [2, 21, 0xAF]]
    r = api.layers_write([[1, 20, 0x35]]); assert api._layers.entries() == [[1, 41, 0x2A], [2, 21, 0xAF]]
    r = api.layers_undo(); assert r['ok'] and dev.fn[1, 20] == 0x5A and api._layers.code(1, 20) == 0x5A and not r['layers']['undo'] and not api.layers_undo()['ok']
    n = len(dev.writes)
    for bad in ('x', [[1, 77, 0x41]], [[1, 20, 0x41], [1, 20, 0x42]], [[1, 20, 0x41], [1, 21, 0xF5]], [[1, 20]]): assert not api.layers_write(bad)['ok']
    assert not [p for p in dev.writes[n:] if p[2] == 0x1C], 'one wrong key, and none of them is written'
    (pad.folder / 'layers.json').write_text('{"keys": 1}'); assert Layers(pad.d, pad.folder / 'layers.json').entries() == []


def test_a_lost_answer_is_not_repeated(pad, monkeypatch):
    api, dev = pad.api, pad.dev; dev.silent = 1; now = [0.]
    monkeypatch.setattr('drivers.boog75.time.monotonic', lambda: now.__setitem__(0, now[0] + .5) or now[0])
    r = api.layers_write([[1, 20, 0x41], [1, 21, 0x42], [1, 22, 0x43]]); assert not r['ok'] and 'did not confirm' in r['error']
    assert sent(dev) == [(1, 20, 0x41), (1, 21, 0x42)]; m = r['layers']['maps'][1]; assert [m[k]['unsure'] for k in (20, 21, 22)] == [False, True, False] and m[20]['code'] == 0x41 and m[21]['code'] == 0x36
    dev.silent = None; assert api.layers_write([[1, 21, 0x42]])['ok'] and api._layers.entries() == [[1, 20, 0x41], [1, 21, 0x42]] and not api._layers.unsure and not api.safety_status()['locked']


def test_beside_an_advanced_key(pad):
    """The command takes the mark of DKS, Mod Tap or Toggle Key off the same key: the map without Fn goes out once more, unchanged."""
    api, dev = pad.api, pad.dev; r = api.bindings_apply('mt', dict(target=32, hold=160, tap=70, duration=200), None, True, True); assert r['ok'], r
    was, n = dev.map, len(dev.writes); assert api.layers_write([[1, 20, 0x41]])['ok'] and not [p for p in dev.writes[n:] if p[2] == 0x5A]
    n = len(dev.writes); assert api.layers_write([[1, 32, 0x41], [1, 33, 0x42]])['ok']; got = [p[2] for p in dev.writes[n:] if p[2] in (0x1C, 0x5A)]
    assert got == [0x1C, 0x1C, 0x5A, 0x5A, 0x5A] and dev.map == was and not pad.d.rgb_write_fault
    assert api.bindings_apply('mt', dict(target=33, hold=160, tap=71, duration=200), None, True, True)['ok'], 'the counter goes on after the layers'


def test_update_and_reset(pad):
    api, dev = pad.api, pad.dev; assert api.read()['ok'] and api.apply([32], '0.1', '0.2')['ok'] and api.layers_write([[1, 20, 0x5A], [3, 5, 0x70]])['ok'] and api.update_prepare()['ok']
    pad.flash(); assert api.read()['ok']; s = api.layers_read()['layers']; assert s['lost'] == 2 and s['maps'][1][20]['code'] == 0x35
    c = api.update_compare()['changes']; assert 'layers' in c['parts'] and c['layers'] == [dict(layer=1, index=20, before=['5', '5'], after=['Z', 'Z']), dict(layer=3, index=5, before=['Nothing', 'Ничего'], after=['F1', 'F1'])]
    dev.fn.clear(); r = api.update_restore('layers'); assert r['ok'] and 'layers' not in r['changes']['parts'] and dev.fn == {(1, 20): 0x5A, (3, 5): 0x70} and not api.layers_read()['layers']['lost']
    # Fn + Esc for five seconds: everything is as the maker sets it, and nobody was away for an update.
    assert api.firmware_say('R138')['ok'] and api.update_restore('triggers')['ok'] and api.read()['ok']; api.safety_status()
    from test_boog75_update import FACTORY
    dev.raw[:] = FACTORY; assert api.read()['ok']; api.safety_status(); assert api.layers_read()['layers']['lost'] == 2 and not api.safety_status()['firmware']['ask']
    dev.fn.clear(); assert api.layers_back(True)['ok'] and dev.fn == {(1, 20): 0x5A, (3, 5): 0x70} and api.layers_read()['layers']['lost'] == 0
    assert api.read()['ok']; api.safety_status(); assert api._layers.entries() == [[1, 20, 0x5A], [3, 5, 0x70]], 'the same reset is told once'
    api._layers.was_reset(); n = len(dev.writes); assert api.layers_back(False)['ok'] and len(dev.writes) == n and not api._layers.entries()


def test_in_a_profile(pad):
    api, dev = pad.api, pad.dev; ok = lambda r: r if r['ok'] else pytest.fail(str(r)); ok(api.read()); ok(api.layers_write([[1, 20, 0x5A]])); ok(api.save_full_profile('One', True))
    ok(api.layers_write([[1, 20, 0x35], [2, 21, 0x41]])); assert ok(api.match_full_profiles())['matching_profiles'] == []
    p = ok(api.preview_full_profile('One'))['profile_preview']; assert [(x['layer'], x['index'], x['after'][0]) for x in p['pc']['layers']] == [(1, 20, 'Z'), (2, 21, 'Nothing')] and not p['unchanged']
    r = ok(api.apply_full_profile('One', p['token'], True)); assert not r.get('warning') and r['layers']['maps'][1][20]['code'] == 0x5A and dev.fn[2, 21] == EMPTY and ok(api.match_full_profiles())['matching_profiles'] == ['One']
    # One of 2.15.0 has no layers: they stay as they are.
    doc = json.loads(api.export_profile('One')['profile_text']); del doc['pc']['layers']; doc['name'] = 'Old'; ok(api.import_profile(json.dumps(doc)))
    ok(api.layers_write([[3, 5, 0x70]])); p = ok(api.preview_full_profile('Old'))['profile_preview']; assert p['pc']['layers'] == [] and p['unchanged']
    doc['pc']['layers'] = [[1, 77, 0x41]]; doc['name'] = 'Bad'; assert not api.import_profile(json.dumps(doc))['ok']


def test_a_macro_does_not_take_the_sign_of_a_layer(pad):
    api = pad.api; assert api.layers_write([[1, 20, 0x87]])['ok']
    assert api.macros_put(dict(name='M', mode='once', times=1, gap=20, steps=[dict(do='tap', key=65)]))['macros']['macros'][0]['sign'] == 0x86
