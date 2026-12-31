"""Offline regressions for audit 8dda664. No native input or device."""
import json
import os
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from boog75_points import Points
from test_boog75_points import sets
from test_boog75_whole_profile import MACRO, ok, review, rig, switch, wrote


def test_n01_external_edit_during_archive(rig, monkeypatch):
    b, d, a = rig
    path = a._points.path
    path.write_bytes(b'{')
    a = a.again()
    ok(a.points_read())
    fresh = json.dumps(dict(auto=False, values=[0] * 81)).encode()
    sync = os.fsync

    def replace_during_flush(fd):
        sync(fd)
        path.write_bytes(fresh)

    monkeypatch.setattr(os, 'fsync', replace_during_flush)
    b.writes.clear()
    assert not a.points_recover_file(True)['ok']
    assert path.read_bytes() == fresh and a._points.damaged and not b.writes
    assert any(p.read_bytes() == b'{' for p in path.parent.glob('points-bad-*.json'))


@pytest.mark.parametrize('base', [False, True])
def test_n02_fn_macro_moves_with_profile(rig, base):
    b, _, a = rig
    ok(a.save_full_profile('Empty', True))
    macro = ok(a.macros_put(MACRO))['macros']['macros'][0]
    sign = macro['sign']
    if base:
        ok(a.remap_key(12, 123, sign))
    ok(a.layers_write([[1, 20, sign]]))
    ok(a.save_full_profile('With', True))
    doc = json.loads(ok(a.export_profile('With'))['profile_text'])
    assert [x['sign'] for x in doc['pc']['macros']] == [sign]
    switch(a, 'Empty')
    ok(a.macros_drop(macro['id']))
    other = ok(a.macros_put(dict(MACRO, name='Other', steps=[dict(do='tap', key=75)])))
    assert other['macros']['macros'][0]['sign'] == sign
    switch(a, 'With')
    resolved = next(x['sign'] for x in a._macros.list if x['name'] == MACRO['name'])
    assert resolved != sign and a._layers.entries() == [[1, 20, resolved]]
    if base:
        assert b.map[24] == resolved
    assert review(a, 'With')['unchanged']


def test_n02_plain_fn_does_not_launch_existing_macro(rig):
    b, _, a = rig
    ok(a.save_full_profile('Blank', True))
    ok(a.layers_write([[1, 20, 135]]))
    ok(a.save_full_profile('Plain', True))
    switch(a, 'Blank')
    assert ok(a.macros_put(MACRO))['macros']['macros'][0]['sign'] == 135
    n = len(b.writes)
    assert not a.preview_full_profile('Plain')['ok']
    assert not wrote(b, n)


def test_n03_block_fn_before_profile_or_restore(rig):
    b, d, a = rig
    ok(a.save_full_profile('Clean', True))
    doc = json.loads(ok(a.export_profile('Clean'))['profile_text'])
    doc['name'] = 'Forbidden'
    doc['pc']['points']['values'][77] = 8
    assert not a.import_profile(json.dumps(doc))['ok']
    points = doc['pc']['points']
    with pytest.raises(ValueError):
        a._points.put(**points)
    path = a._points.path
    path.write_text(json.dumps(dict(values=points['values'], auto=True)))
    p = Points(d, a._lock, path)
    assert p.damaged and not p.poll()
    assert not sets(b)


def test_n04_partial_manual_group_stays_paused(rig, monkeypatch):
    b, d, a = rig
    ok(a.points_set([32, 75], 4))
    put = a._points._put

    def fail_second(k, v):
        if k == 75:
            raise IOError('missing reply')
        put(k, v)

    with monkeypatch.context() as m:
        m.setattr(a._points, '_put', fail_second)
        assert not a.points_set([32, 75], 7)['ok']
    b.writes.clear()
    for p in (a._points, Points(d, a._lock, a._points.path)):
        for i in range(30):
            p.poll(slept=i == 1)
        assert p.incomplete and not p.auto
    assert not sets(b) and [b.points[32], b.points[75]] == [7, 4]
    ok(a.points_auto(True))
    assert a._points.poll() and b.points[32] == 4


@pytest.mark.parametrize('partial', [False, True])
def test_n05_restart_after_confirmation_and_disk_failure(rig, monkeypatch, partial):
    b, d, a = rig
    ok(a.points_set([32, 75], 7))
    ok(a.save_full_profile('Seven', True))
    ok(a.points_set([32, 75], 4))
    path = a._points.path
    real, put = os.replace, a._points._put

    def replace(src, dst):
        if Path(dst) == path:
            raise OSError('disk')
        real(src, dst)

    def lose(k, v):
        if k == 75:
            raise IOError('lost')
        put(k, v)

    with monkeypatch.context() as m:
        m.setattr(os, 'replace', replace)
        if partial:
            m.setattr(a._points, '_put', lose)
            switch(a, 'Seven')
        else:
            ok(a.points_set([32], 7))
        assert a._points.unsaved
    b.writes.clear()
    restarted = Points(d, a._lock, path)
    restarted.poll(slept=True)
    assert not sets(b) and b.points[32] == 7 and not restarted.auto
    assert restarted.incomplete
    ok(a.retry_local_save())
    assert not b.writes
    fresh = Points(d, a._lock, path)
    assert fresh.incomplete == partial and fresh.auto != partial


@pytest.mark.parametrize('extra', [
    '"auto":true,"auto":false',
    '"auto":false,"auto":true',
    '"auto":"false","incomplete":true',
    '"auto":true,"ext":{"a":1,"a":2}',
])
def test_n06_ambiguous_json_stays_blocked(rig, extra):
    b, d, a = rig
    path = a._points.path
    raw = '{"values":' + json.dumps([7] + [0] * 80) + ',' + extra + '}'
    path.write_text(raw)
    p = Points(d, a._lock, path)
    assert p.damaged and not p.poll() and not sets(b)
    with pytest.raises(ValueError):
        p.set_auto(True)
    assert path.read_text() == raw


@pytest.mark.parametrize('kind', ['bottom', 'adaptive', 'crt'])
@pytest.mark.parametrize('automatic', [False, True])
def test_n07_profile_repairs_missing_bits(rig, kind, automatic):
    b, d, a = rig
    if kind == 'crt':
        ok(a.crt_set([75], False))
    else:
        f = a._points.fine
        ok(a.fine_set({**f, kind: dict(f[kind], on=True, keys=[75])}))
    ok(a.points_auto(automatic))
    target = b.points[75]
    ok(a.save_full_profile('Mode', True))
    assert review(a, 'Mode')['unchanged']
    d.disconnect()
    b.power_cycle()
    ok(a.read())
    ok(a.points_read())
    assert not review(a, 'Mode')['unchanged']
    assert 'Mode' not in ok(a.match_full_profiles())['matching_profiles']
    switch(a, 'Mode')
    assert target != 0 and b.points[75] == target and review(a, 'Mode')['unchanged']
    assert a._points.auto == automatic


def test_n08_partial_rgb_comparison(rig):
    b, d, a = rig
    ok(a.update_snapshot())
    assert ok(a.update_compare())['changes']['same']
    ok(a.apply_rgb({'brightness': 3 if b.rgb[0] != 3 else 2}))
    with patch.object(d, '_read_rgb', side_effect=OSError('no RGB')):
        changes = ok(a.update_compare())['changes']
        assert not changes['same'] and changes['rgb_silent'] and 'light' not in changes['parts']
        ok(a.apply([32], .6, None))
        changes = ok(a.update_compare())['changes']
        assert changes['triggers'] and changes['rgb_silent']
    fresh = ok(a.update_compare())['changes']
    assert fresh['light'] and not fresh['rgb_silent']


def test_n09_off_even_if_disk_fails_and_retry(rig, monkeypatch):
    _, _, a = rig
    light = a._light
    monkeypatch.setattr(light, 'start_thread', lambda: None)
    light.set(enabled=True)
    lease = light.session = Mock()
    with patch.object(light.prefs, '_save', side_effect=OSError('disk')):
        assert not a.light_set({'enabled': False})['ok']
        assert not light.prefs.data['enabled'] and light.session is None
        lease.close.assert_called_once()
        assert light.status()['off_unsaved'] and light.state == 'off'
        assert not a.light_set({'enabled': False})['ok']
    status = ok(a.light_set({'enabled': False}))['light']
    assert not status['off_unsaved'] and not status['enabled']
    assert not a.again()._light.prefs.data['enabled']


def test_n10_shutdown_after_disconnect_cleans_up_on_disk_error(rig, monkeypatch):
    _, d, a = rig
    light = a._light
    monkeypatch.setattr(light, 'start_thread', lambda: None)
    light.set(enabled=True)
    ok(a.disconnect())
    assert light._aside
    light._wake.clear()
    with patch.object(light.prefs, '_save', side_effect=OSError('disk')), \
            patch.object(light.screen, 'close') as close, patch.object(d, 'disconnect') as end:
        a._shutdown()
        close.assert_called_once()
        end.assert_called_once()
    assert light._quit and light._wake.is_set()


def test_n11_failed_read_still_offers_disconnect():
    # The timer itself is exercised by test_boog75_update_retry. Check its UI path too.
    src = (Path(__file__).resolve().parents[1] / 'ui/runtime_src/src/app.jsx').read_text(encoding='utf-8')
    row = next(line for line in src.splitlines() if "onClick={()=>call('disconnect')}" in line)
    assert "(connected||retryPending)&&<button" in row and "disabled={busy}" in row


@pytest.mark.parametrize('secret', [
    'user.name=Person_Test', r'domain\Person_Test', r'folder\Person_Test\file', 'USER.NAME : Person_Test',
])
def test_n12_redact_nested_keys_and_values(rig, secret):
    from boog75_usb import shareable
    source = {'trace': [{secret: 1, 'error': secret}, {'user.name': 'Person_Test'}], 'op': 'READ'}
    out = shareable(source)
    assert 'Person_Test' not in json.dumps(out) and out['op'] == 'READ'
    assert source['trace'][0]['error'] == secret
    _, d, a = rig
    d.usb_trace.event('check', {**source, 'control': ['read timeout', 8817]})
    report = ok(a.usb_trace_report())
    with patch.object(d, 'read_version', side_effect=OSError(secret)):
        diag = ok(a.diagnostic_snapshot())
    for text in report['usb_text'], Path(report['usb_path']).read_text(encoding='utf-8'), diag['diagnostic_text']:
        assert 'Person_Test' not in text
    assert all(item in report['usb_text'] for item in ['read timeout', '8817'])


@pytest.mark.parametrize('during', [False, True])
def test_n13_newer_light_edit_wins(rig, during):
    b, _, a = rig
    ok(a.points_set([75], 7))
    ok(a.light_set({'level': 40}))
    ok(a.save_full_profile('Plan', True))
    ok(a.points_set([75], 4))
    ok(a.light_set({'level': 60}))
    token = review(a, 'Plan')['token']
    n = len(b.writes)
    if during:
        put = a._points._put

        def concurrent(k, value):
            if k == 75:
                ok(a.light_set({'level': 80}))
            return put(k, value)

        with patch.object(a._points, '_put', concurrent):
            result = ok(a.apply_full_profile('Plan', token, True))
        assert b.points[75] == 7 and 'Light' in result.get('warning', '')
    else:
        ok(a.light_set({'level': 80}))
        assert not a.apply_full_profile('Plan', token, True)['ok']
        assert not wrote(b, n) and b.points[75] == 4
    assert a._light.prefs.data['level'] == 80 and a.again()._light.prefs.data['level'] == 80


def test_n14_dormant_target_replaced_only_on_confirmation(rig):
    b, d, a = rig
    ok(a.save_full_profile('Zero', True))
    ok(a.points_set([75], 7))
    ok(a.points_auto(False))
    d.disconnect()
    b.power_cycle()
    ok(a.read())
    view = review(a, 'Zero')
    assert not view['unchanged'] and view['pc']['replace_saved']
    assert a._points.saved[75] == 7 and b.points[75] == 0
    assert 'Zero' not in ok(a.match_full_profiles())['matching_profiles']
    switch(a, 'Zero')
    fresh = Points(d, a._lock, a._points.path)
    assert not fresh.auto and fresh.saved[75] == 0
    b.writes.clear()
    fresh.set_auto(True)
    fresh.poll(slept=True)
    assert not sets(b) and b.points[75] == 0



@pytest.mark.parametrize('phase', ['claim', 'publish'])
def test_n01_external_change_at_last_rename(rig, monkeypatch, phase):
    b, _, a = rig
    path = a._points.path
    path.write_bytes(b'{')
    a = a.again()
    new = b'{"written":"by another program"}'
    if phase == 'claim':
        original = os.replace

        def move(src, dst):
            if Path(src) == path:
                path.write_bytes(new)
            original(src, dst)

        monkeypatch.setattr(os, 'replace', move)
    else:
        operation = 'rename' if os.name == 'nt' else 'link'
        original = getattr(os, operation)

        def publish(src, dst):
            path.write_bytes(new)
            original(src, dst)

        monkeypatch.setattr(os, operation, publish)
    n = len(b.writes)
    assert not a.points_recover_file(True)['ok']
    assert a._points.damaged and path.read_bytes() == new and len(b.writes) == n
    assert any(p.read_bytes() == b'{' for p in path.parent.glob('points-bad-*.json'))


def test_n03_fn_in_snapshot_is_rejected(rig):
    b, _, a = rig
    ok(a.update_snapshot())
    snap = a._snapshot()
    doc = snap.load()
    doc['points']['live'][77] = 8
    snap.path.write_text(json.dumps(doc))
    assert snap.load() is None and not sets(b)


def test_n05_no_manual_write_without_durable_marker(rig):
    b, d, a = rig
    ok(a.points_set([75], 4))
    b.writes.clear()
    with patch.object(os, 'fsync', side_effect=OSError('disk full')):
        assert not a.points_set([75], 7)['ok']
    assert not sets(b) and b.points[75] == 4
    fresh = Points(d, a._lock, a._points.path)
    assert fresh.incomplete and not fresh.auto


def test_n05_crash_between_two_commands(rig):
    b, d, a = rig
    ok(a.points_set([32, 75], 4))
    put = a._points._put

    def halt(k, v):
        if k == 75:
            raise SystemExit
        put(k, v)

    with patch.object(a._points, '_put', halt), pytest.raises(SystemExit):
        a.points_set([32, 75], 7)
    b.writes.clear()
    restarted = Points(d, a._lock, a._points.path)
    assert not restarted.poll(slept=True) and restarted.incomplete and not restarted.auto
    assert not sets(b) and [b.points[k] for k in (32, 75)] == [7, 4]



def test_n07_half_step_restores_adaptive_after_ordinary_trigger(rig):
    b, d, a = rig
    fine = a._points.fine
    ok(a.fine_set({**fine, 'adaptive': dict(fine['adaptive'], on=True, keys=[21]),
                   'bottom': dict(fine['bottom'], on=True, keys=[21])}))
    ok(a.crt_set([21], False))
    assert b.points[21] == 128 + 41
    # At 0.15 mm ordinary and continuous share a wire code. Adaptive is representable again.
    result = ok(a.points_set([21], 35))['points']
    assert b.points[21] == 128 + 64 + 35
    assert result['fine']['adaptive']['keys'] == [21] and result['crt']['off'] == [21]
    ok(a.save_full_profile('Half', True))
    d.disconnect()
    b.power_cycle()
    a._points.poll(slept=True)
    assert b.points[21] == 227 and review(a, 'Half')['unchanged']
    ok(a.points_set([21], 7))
    assert b.points[21] == 128 + 41 + 7



@pytest.mark.parametrize('next_step', ['edit', 'poll', 'delayed_read', 'second_session'])
def test_silent_reconnect_does_not_consume_restore(rig, next_step):
    b, d, a = rig
    ok(a.points_set([32], 7))
    d.disconnect()
    b.power_cycle()
    b.writes.clear()
    b.lose = 3
    a._points.poll()
    assert not sets(b) and a._points.saved[32] == 7
    if next_step == 'second_session':
        d.disconnect()
        b.power_cycle()
        b.lose = 3
        a._points.poll()
        assert not sets(b)
    if next_step == 'delayed_read':
        b.lose = 3
        a._points.poll()
        assert not sets(b)
    if next_step in ('edit', 'delayed_read'):
        assert ok(a.points_read())['points']['values'][32] == 0 and not sets(b)
        ok(a.points_set([75], 8))
        assert a._points.saved[75] == b.points[75] == 8
    else:
        a._points.poll()
    assert b.points[32] == a._points.saved[32] == 7
    assert json.loads(a._points.path.read_text())['values'][32] == 7


def test_silent_reconnect_is_bounded_and_respects_opt_out(rig):
    b, d, a = rig
    ok(a.points_set([32], 7))
    d.disconnect()
    b.power_cycle()
    b.writes.clear()
    b.lose = 12
    a._points.poll()
    a._points.poll()
    count = len(b.writes)
    for _ in range(30):
        a._points.poll()
    assert len(b.writes) == count and not sets(b)
    b.lose = 0
    ok(a.points_read())
    d.disconnect()
    b.power_cycle()
    b.lose = 3
    a._points.poll()
    ok(a.points_auto(False))
    a._points.poll()
    assert not sets(b) and b.points[32] == 0

