"""A04. Confirm only the macro actions reviewed for the full profile."""
import json

import pytest

from test_boog75_whole_profile import MACRO, ok, review, rig, switch, wrote


@pytest.fixture
def missing_macro(rig):
    dev, _, api = rig
    ok(api.save_full_profile('Plain', True))
    macro = ok(api.macros_put(MACRO))['macros']['macros'][0]
    ok(api.remap_keys([[12, 123, macro['sign']]]))
    ok(api.save_full_profile('With macro', True))
    switch(api, 'Plain')
    ok(api.macros_drop(macro['id']))
    preview = review(api, 'With macro')
    assert preview['pc']['macros'] == ['greeting']
    return dev, api, api._profiles.path('With macro'), preview['token']


@pytest.mark.parametrize('change', [
    dict(steps=[dict(do='tap', key=73)]), dict(gap=99), dict(times=3),
    dict(mode='hold'), dict(name='renamed'),
])
def test_stale_macro_plan_is_rejected_before_any_write(missing_macro, change, monkeypatch):
    dev, api, path, token = missing_macro
    doc = json.loads(path.read_text(encoding='utf-8'))
    doc['pc']['macros'][0].update(change)
    path.write_text(json.dumps(doc), encoding='utf-8')
    stores = []
    store = api._macros._store

    def track(before):
        stores.append(True)
        return store(before)

    monkeypatch.setattr(api._macros, '_store', track)
    n = len(dev.writes)
    result = api.apply_full_profile('With macro', token, True)
    assert not result['ok'] and 'review again' in result['error']
    assert not stores and not api._macros.status()['macros'] and not wrote(dev, n)
    assert not result['profile_recovery']['pending']
    switch(api, 'With macro')
    added, = api._macros.status()['macros']
    assert all(added[k] == v for k, v in change.items())


@pytest.mark.parametrize('rewrite', [False, True])
def test_same_normalized_macro_is_accepted(missing_macro, rewrite):
    dev, api, path, token = missing_macro
    if rewrite:
        doc = json.loads(path.read_text(encoding='utf-8'))
        doc['pc']['macros'][0].pop('times')  # legacy default is one
        path.write_text(json.dumps(doc, indent=3, sort_keys=True), encoding='utf-8')
    ok(api.apply_full_profile('With macro', token, True))
    added, = api._macros.status()['macros']
    assert added['steps'] == MACRO['steps'] and dev.map[24] == added['sign']


def test_apply_uses_one_validated_document(missing_macro, monkeypatch):
    dev, api, path, token = missing_macro
    document = api._profiles.document
    reads = []

    def replace_after_read(name):
        original = document(name)
        reads.append(name)
        changed = json.loads(path.read_text(encoding='utf-8'))
        changed['pc']['macros'][0]['steps'][0]['key'] = 73
        path.write_text(json.dumps(changed), encoding='utf-8')
        return original

    monkeypatch.setattr(api._profiles, 'document', replace_after_read)
    ok(api.apply_full_profile('With macro', token, True))
    added, = api._macros.status()['macros']
    assert added['steps'] == MACRO['steps'] and dev.map[24] == added['sign']
    assert reads == ['With macro']


def test_local_macro_claims_sign_before_commit(missing_macro, monkeypatch):
    dev, api, _, token = missing_macro
    bring = api._macros.bring

    def occupy_sign(plan):
        api._macros.put(dict(MACRO, name='local'))
        return bring(plan)

    monkeypatch.setattr(api._macros, 'bring', occupy_sign)
    n = len(dev.writes)
    result = api.apply_full_profile('With macro', token, True)
    assert not result['ok'] and 'review again' in result['error']
    assert [m['name'] for m in api._macros.status()['macros']] == ['local']
    assert not wrote(dev, n)


def test_existing_local_macro_is_not_replaced_by_profile(missing_macro):
    dev, api, path, _ = missing_macro
    local = ok(api.macros_put(dict(MACRO, gap=50)))['macros']['macros'][0]
    preview = review(api, 'With macro')
    assert preview['pc']['macros'] == []
    doc = json.loads(path.read_text(encoding='utf-8'))
    doc['pc']['macros'][0]['steps'][0]['key'] = 73
    path.write_text(json.dumps(doc), encoding='utf-8')
    ok(api.apply_full_profile('With macro', preview['token'], True))
    assert api._macros.status()['macros'] == [local] and dev.map[24] == local['sign']
