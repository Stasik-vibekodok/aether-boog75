"""Regressions from the independent 2.19.2 audit. Only protocol doubles."""
import json
import os
import threading
from pathlib import Path

import pytest

from boog75_points import Points
from test_boog75_audit_11_13 import SRC, run_js
from test_boog75_points import sets
from test_boog75_whole_profile import MACRO, ok, review, rig, switch, wrote


@pytest.mark.parametrize('poll_first', [True, False])
def test_d01_profile_supersedes_restore_even_when_ram_matches(rig, poll_first):
    dev, d, api = rig
    ok(api.apply([32], .6, None))
    ok(api.save_full_profile('Zero', True))
    ok(api.apply([32], .9, None))
    ok(api.points_set([75], 7))
    d.disconnect()
    dev.power_cycle()
    ok(api.read())
    ok(api.points_read())
    if poll_first:
        api._points.poll()
    assert review(api, 'Zero')['pc']['replace_saved']
    result = switch(api, 'Zero')
    dev.writes.clear()
    api._points.poll()
    assert result['points']['values'][75] == dev.points[75] == 0
    assert not sets(dev) and not api._points.saved[75]
    assert 'Zero' in ok(api.match_full_profiles())['matching_profiles']


@pytest.mark.parametrize('bad', [dict(half=None), dict(usual=[77]), dict(fine={}), None])
def test_d02_explicit_archive_before_edit(rig, bad):
    dev, d, api = rig
    ok(api.points_set([75, 32], 7))
    path = api._points.path
    raw = b'{"values":' if bad is None else json.dumps({**json.loads(path.read_bytes()), **bad}).encode()
    path.write_bytes(raw)
    dev.power_cycle()
    api._points = p = Points(d, api._lock, path)
    dev.writes.clear()
    assert ok(api.points_read())['points']['damaged'] and api.safety_status()['points_damaged']
    assert not p.poll() and not api.points_set([46], 9)['ok']
    assert not api.points_auto(True)['ok'] and not api.points_recover_file(1)['ok']
    assert path.read_bytes() == raw and not sets(dev)
    path.write_bytes(b'changed outside')
    assert not api.points_recover_file(True)['ok'] and path.read_bytes() == b'changed outside'
    path.write_bytes(raw)
    n = len(dev.writes)
    backup = ok(api.points_recover_file(True))['backup']
    assert path.with_name(backup).read_bytes() == raw and len(dev.writes) == n
    assert not p.damaged and not p.auto and not api.safety_status()['points_damaged']
    ok(api.points_set([46], 9))
    assert path.with_name(backup).read_bytes() == raw


def test_d03_editor_round_trip(rig):
    src = (SRC / 'app.jsx').read_text(encoding='utf8')
    funcs = src[src.index('const firstPressText='):src.index('function Boog75Points(')]
    run_js(funcs + """
const assert=require('node:assert/strict');
for(let n=1;n<=35;n++)assert.equal(firstPressCode(firstPressText(n),true),n);
for(const v of ['0.15','0,15']){
  assert.equal(firstPressCode(v,true),35);
  assert.equal(firstPressCode(v,false),null);
}
for(const v of ['0.16','3.5','15','0,1.5','0','','1e0'])assert.equal(firstPressCode(v,true),null);
""")
    assert 'setValue(firstPressText(same))' in src and "call('points_set',fit,code)" in src
    dev, _, api = rig
    ok(api.points_set([75], 35))
    ok(api.save_full_profile('half', True))
    assert api._profiles.pc('half')['points']['values'][75] == dev.points[75] == 35


@pytest.mark.parametrize('change', [dict(steps=[dict(do='tap', key=73)]), dict(gap=60), dict(times=3)])
def test_d04_reject_changed_shared_macro(rig, change):
    dev, _, api = rig
    ok(api.save_full_profile('base', True))
    m = ok(api.macros_put(MACRO))['macros']['macros'][0]
    ok(api.remap_keys([[12, 123, m['sign']]]))
    ok(api.save_full_profile('with', True))
    switch(api, 'base')
    token = review(api, 'with')['token']
    n = len(dev.writes)
    ok(api.macros_put(dict(MACRO, **change), m['id']))
    result = api.apply_full_profile('with', token, True)
    assert not result['ok'] and 'review again' in result['error'] and not wrote(dev, n)
    switch(api, 'with')
    assert dev.map[24] == m['sign'] and all(api._macros.list[0][k] == v for k, v in change.items())


def test_d05_status_is_single_flight_and_discards_old_responses():
    src = (SRC / 'app.jsx').read_text(encoding='utf8')
    effect = src[src.index('// The keyboard may be replugged'):src.index('// The keyboard is away for an update')]
    assert 'safetyEpoch.current++' in src[src.index('const invoke = async'):src.index('// A manual action')]
    run_js("""
const assert=require('node:assert/strict');
let tick,stop,resolve,n=0,got=[];
const useEffect=f=>stop=f(),setInterval=f=>tick=f,clearInterval=()=>{};
const asked={current:true},safetyEpoch={current:0},running={current:false},document={hidden:false};
const window={pywebview:{api:{safety_status:()=>{n++;return new Promise(r=>resolve=r)}}}};
const takeSafety=r=>got.push(r.times);
""" + effect + """
async function test(){
  let old=tick();
  for(let i=0;i<6;i++)await tick();
  assert.equal(n,1);
  safetyEpoch.current++;
  resolve({ok:true,times:0});await old;
  assert.deepEqual(got,[]);
  let next=tick();resolve({ok:true,times:1});await next;
  let last=tick();stop();resolve({ok:true,times:2});await last;
  assert.deepEqual(got,[1]);
}
test().catch(e=>{console.error(e);process.exitCode=1});
""")


def test_d06_status_publishes_restored_values_without_traffic(rig):
    dev, d, api = rig
    ok(api.points_set([75], 7))
    d.disconnect()
    dev.power_cycle()
    ok(api.read())
    before = ok(api.points_read())['points']
    assert before['restore_pending'] and before['values'][75] == 0
    assert ok(api.save_full_profile('Now', True))['before_restore']
    assert api._profiles.pc('Now')['points']['values'][75] == 0
    assert api._points.poll()
    dev.writes.clear()
    after = ok(api.safety_status())['points_refresh']
    assert after['revision'] > before['revision'] and not after['restore_pending']
    assert after['values'][75] == 7 and 'eligible' not in after and not dev.writes
    ok(api.disconnect())
    assert ok(api.safety_status())['points_refresh'] is None


@pytest.mark.parametrize('unsupported', [True, False])
@pytest.mark.parametrize('point', [0, 7])
def test_d07_partial_comparison_is_not_a_match(rig, unsupported, point):
    dev, d, api = rig
    ok(api.points_set([32], point))
    ok(api.save_full_profile('Known', True))
    ok(api.update_snapshot())
    assert ok(api.update_compare())['changes']['same']
    assert review(api, 'Known')['unchanged']
    d.disconnect()
    if unsupported:
        dev.firmware = 'R122'
    else:
        dev.lose = 1000
    api._points.WAIT_S = .003
    ok(api.read())
    ok(api.points_read())
    preview = review(api, 'Known')
    assert preview['pc']['no_points'] and not preview['unchanged']
    assert 'Known' not in ok(api.match_full_profiles())['matching_profiles']
    delta = ok(api.update_compare())['changes']
    assert delta['points_silent'] and not delta['same']


def fail_replace(monkeypatch, path):
    original = os.replace

    def replace(source, dest):
        if Path(dest) == path:
            raise OSError('disk full')
        return original(source, dest)

    monkeypatch.setattr(os, 'replace', replace)


def test_d08_identical_light_retry_reaches_disk(rig, monkeypatch):
    _, _, api = rig
    prefs = api._light.prefs
    ok(api.light_set(dict(level=40)))
    original = prefs.path.read_bytes()
    with monkeypatch.context() as m:
        fail_replace(m, prefs.path)
        assert not api.light_set(dict(level=60))['ok']
        assert prefs.data['level'] == 40 and prefs.path.read_bytes() == original
    ok(api.light_set(dict(level=60)))
    assert type(prefs)(prefs.path).data['level'] == prefs.data['level'] == 60


@pytest.mark.parametrize('enabled', [True, False])
def test_d09_disconnect_pauses_listeners_and_playback(rig, monkeypatch, enabled):
    dev, d, api = rig
    macros, lonely = api._macros, api._lonely
    starts = []
    monkeypatch.setattr(macros, '_begin', starts.append)
    macro = ok(api.macros_put(MACRO))['macros']['macros'][0]
    lonely.start()
    code, event = macros.light.keys.on_code, lonely.light.watcher
    cancel = threading.Event()
    macros._runs[macro['id']] = threading.current_thread(), cancel
    ok(api.disconnect())
    assert cancel.is_set()
    macros._runs.clear()
    ok(api.macros_switch(enabled))
    ok(api.lonely_set(enabled))
    ok(api.macros_put(MACRO, macro['id']))
    code(macro['sign'], True)
    event(True, 32)
    assert not api.macros_test(macro['id'])['ok'] and not starts and lonely._last == float('inf')
    api._light._listen(True, 'effect')  # a delayed worker iteration
    assert not macros.listening and not lonely.listening and not api._light._wanted
    with monkeypatch.context() as m:
        m.setattr(d, 'connect', lambda: (_ for _ in ()).throw(IOError('offline')))
        assert not api.read()['ok'] and not api._light._wanted
    ok(api.read())
    assert bool(macros.light.keys.on_code) == bool(lonely.light.watcher) == enabled
    if enabled:
        macros.light.keys.on_code(macro['sign'], True)
        assert len(starts) == 1


def test_d09_disconnect_cancels_pending_probe(rig, monkeypatch):
    dev, d, api = rig
    ok(api.points_set([75], 7))
    d.disconnect()
    dev.power_cycle()
    original = api._points._answers

    def delayed(*args):
        ok(api.disconnect())
        dev.writes.clear()
        return original(*args)

    monkeypatch.setattr(api._points, '_answers', delayed)
    api._points.poll()
    assert not dev.writes and not dev.is_open()


@pytest.mark.parametrize('mode', ['point', 'fine', 'crt', 'profile'])
def test_d10_confirmed_settings_survive_local_failure(rig, monkeypatch, mode):
    dev, d, api = rig
    p = api._points
    if mode == 'profile':
        ok(api.points_set([75], 7))
        ok(api.save_full_profile('Seven', True))
    ok(api.points_set([75], 4))
    original = p.path.read_bytes()
    with monkeypatch.context() as m:
        fail_replace(m, p.path)
        if mode == 'fine':
            result = ok(api.fine_set({**p.fine, 'bottom': dict(p.fine['bottom'], on=True, keys=[75])}))
        elif mode == 'crt':
            result = ok(api.crt_set([75], False))
        elif mode == 'profile':
            result = switch(api, 'Seven')
        else:
            result = ok(api.points_set([75], 7))
        assert result['points']['unsaved'] and 'first press' in result['warning']
        assert api.safety_status()['points_unsaved'] and p.path.read_bytes() == original
        assert dev.points[75] != 4 and p.saved[75] == result['points']['values'][75]
        desired = list(dev.points)
        dev.writes.clear()
        assert 'warning' in ok(api.retry_local_save()) and not dev.writes
    assert 'warning' not in ok(api.retry_local_save()) and not dev.writes
    assert not api.safety_status()['points_unsaved']
    d.disconnect()
    dev.power_cycle()
    assert Points(d, api._lock, p.path).poll()
    assert dev.points == desired


@pytest.mark.parametrize('identity', [r'\Users\Person_Test\file.txt', 'user=Person_Test', 'Login: Person_Test'])
def test_d11_reports_remove_nested_identity_and_root_relative_path(rig, monkeypatch, identity):
    _, d, api = rig
    nested = {identity: 'private', 'user_name': 'Person_Test', 'notes': [identity, 'read timeout']}
    d.usb_trace.event('diagnostic', nested)
    usb = ok(api.usb_trace_report())
    monkeypatch.setattr(d, 'read_version', lambda: (_ for _ in ()).throw(IOError(identity)))
    diag = ok(api.diagnostic_snapshot())
    for text in (usb['usb_text'], diag['diagnostic_text'], Path(usb['usb_path']).read_text(encoding='utf8')):
        assert 'Person_Test' not in text
    assert 'read timeout' in usb['usb_text'] and nested['notes'][0] == identity
    assert identity in d.usb_trace.events[-1]['error']


@pytest.mark.parametrize('partial', [True, False])
def test_d12_failed_switch_cannot_retry_in_background(rig, monkeypatch, partial):
    dev, d, api = rig
    p = api._points
    ok(api.points_set([32, 75], 7))
    ok(api.save_full_profile('Seven', True))
    ok(api.points_set([32, 75], 4))
    put = p._put

    def fail(key, value):
        if key == 75 or not partial:
            raise IOError('no answer')
        put(key, value)

    with monkeypatch.context() as m:
        m.setattr(p, '_put', fail)
        result = switch(api, 'Seven')
    assert 'no answer' in result['warning'] and result['points_incomplete']
    assert dev.points[75] == 4 and dev.points[32] == (7 if partial else 4)
    assert api.safety_status()['points_incomplete']
    dev.writes.clear()
    restarted = Points(d, api._lock, p.path)
    assert restarted.saved[75] == 4 and restarted.incomplete and not restarted.auto
    assert not p.poll() and not restarted.poll(slept=True) and not dev.writes
    assert 'Seven' not in ok(api.match_full_profiles())['matching_profiles']
    assert not switch(api, 'Seven')['points']['incomplete']
    assert dev.points[32] == dev.points[75] == p.saved[75] == 7 and not p.auto
    assert ok(api.points_auto(True))['auto']
