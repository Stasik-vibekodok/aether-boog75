"""Regression checks with protocol doubles. No Windows or hardware operations."""
import json
import threading

import pytest

import boog75_light as light
from boog75_points import Points
from test_boog75_light import rig as lamp
from test_boog75_points import rig, sets, wish
from test_boog75_whole_profile import rig as whole


def test_reset_colours_uses_factory_values_for_each_layer(lamp):
    service = lamp.s
    service.set(scenes=['solid', 'trigger'])
    for name in ('solid', 'trigger'):
        factory = light.default_paint()[name]
        custom = dict(own=True, colours=['#123456'] * len(factory['colours']))
        service.set(paint={name: custom})
    for name in ('solid', 'trigger'):
        defaults = service.status()['usual_paint']
        assert defaults[name] == light.default_paint()[name]
        other = 'trigger' if name == 'solid' else 'solid'
        before = service.prefs.data['paint'][other]
        service.set(paint={name: defaults[name]})
        saved = light.Prefs(service.prefs.path).data['paint']
        assert saved[name] == light.default_paint()[name] and saved[other] == before


@pytest.mark.parametrize('event', ['edit', 'lock', 'swap', 'off', 'toggle', 'pause', 'control'])
def test_restore_stops_at_batch_boundary(rig, monkeypatch, event):
    a, p, f = rig.api, rig.p, rig.dev
    keys = list(range(10))
    assert a.points_set(keys, 4)['ok'] and a.points_auto(True)['ok']
    f.power_cycle()
    f.writes.clear()
    reached, proceed = threading.Event(), threading.Event()
    finished = []

    def pause(_):
        if threading.current_thread() is worker and len(sets(f)) == 8:
            reached.set()
            assert proceed.wait(5)

    monkeypatch.setattr('boog75_points.time.sleep', pause)
    worker = threading.Thread(target=lambda: finished.append(p.poll()))
    worker.start()
    try:
        assert reached.wait(5)
        if event == 'edit':
            assert a.points_set([9], 7)['points']['values'][9] == 7
        elif event == 'lock':
            rig.d._lock_writes('synthetic lock')
        elif event == 'swap':
            rig.d.disconnect()
            f.power_cycle()
            f.open()
        elif event in ('off', 'toggle'):
            assert a.points_auto(False)['ok']
            if event == 'toggle':
                assert a.points_auto(True)['ok']
        elif event == 'pause':
            p.paused = True
        n = len(sets(f))
    finally:
        proceed.set()
        worker.join(6)
    assert finished and not worker.is_alive()
    if event == 'control':
        assert f.points[:10] == [4] * 10
    else:
        assert len(sets(f)) == n
    if event == 'edit':
        assert f.points[9] == p.live[9] == json.loads(rig.path.read_text())['values'][9] == 7
        assert f.points[8] == 4
    if event in ('swap', 'toggle'):
        if event == 'swap':
            assert not any(f.points)
        assert p.poll() and f.points[:10] == [4] * 10


def test_lock_between_fine_batches_stops_before_ninth_number(rig, monkeypatch):
    rig.dev.firmware = 'R138'
    assert rig.api.fine_set(wish())['ok']
    rig.dev.power_cycle()
    rig.dev.writes.clear()

    def lock_after_eight(_):
        if len(sets(rig.dev)) == 8:
            rig.d._lock_writes('synthetic lock')

    monkeypatch.setattr('boog75_points.time.sleep', lock_after_eight)
    assert rig.p.poll(slept=True)
    assert [packet[10] for packet in sets(rig.dev)] == list(range(81, 89))
    assert rig.dev.numbers[-1] == 77 and not any(rig.dev.points)


def test_only_explicit_empty_profile_clears_live_points(rig):
    rig.dev.points[32] = 7
    assert rig.api.points_set([9], 4)['ok']
    assert rig.dev.points[32] == 7
    with rig.api._lock:
        rig.p.put([0] * 81, [], rig.p.fine)
    assert not any(rig.dev.points) and not any(rig.p.saved)


@pytest.mark.parametrize('operation', ['points', 'snapshot', 'preview'])
@pytest.mark.parametrize('saved', [False, True])
def test_inspection_preserves_live_ram(whole, tmp_path, operation, saved):
    f, d, a = whole
    if operation == 'preview':
        assert a.save_full_profile('Before', True)['ok']
    path = tmp_path / 'isolated.json'
    if saved:
        path.write_text(json.dumps(dict(values=[4] + [0]*80, auto=True)))
    a._points = Points(d, a._lock, path)
    f.points[32] = 7
    f.writes.clear()
    if operation == 'points':
        assert a.points_read()['points']['values'][32] == 7
    elif operation == 'snapshot':
        assert a.update_snapshot()['snapshot']['points'] == 1
    else:
        assert a.preview_full_profile('Before')['ok']
    assert f.points[32] == 7 and not sets(f)
    if saved:
        assert a._points.poll() and f.points[0] == 4
    else:
        assert not a._points.poll() and not sets(f)


@pytest.mark.parametrize('bad', [dict(half=None), dict(half=[1, 91]), dict(half=[True]),
                                 dict(half=[0]), dict(half=[1, 1]), dict(fine={}), dict(usual=None)])
def test_invalid_settings_never_auto_apply(rig, bad):
    doc = dict(values=[0, 1] + [0]*79, auto=True, half=[1], usual=[1], fine=wish())
    doc.update(bad)
    rig.path.write_text(json.dumps(doc))
    p = Points(rig.d, rig.api._lock, rig.path, clock=rig.clock)
    rig.dev.firmware = 'R138'
    rig.dev.points[1] = 7
    assert not p.poll() and not sets(rig.dev)
    assert p.read()['values'][1] == 7 and not sets(rig.dev)
    assert json.loads(rig.path.read_text()) == doc


def test_legacy_points_still_restore(rig):
    rig.path.write_text(json.dumps(dict(values=[0, 1] + [0]*79, auto=True)))
    p = Points(rig.d, rig.api._lock, rig.path, clock=rig.clock)
    assert p.poll() and rig.dev.points[1] == 1
