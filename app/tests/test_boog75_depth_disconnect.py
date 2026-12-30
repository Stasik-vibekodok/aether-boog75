"""A05. Manual disconnect must outlast the depth screen and pending key events."""
import pytest

from boog75_web import Boog75Api
from test_boog75_light import rig


@pytest.fixture
def screen(rig, monkeypatch):
    api = Boog75Api(rig.d)
    api._light = rig.s
    monkeypatch.setattr(rig.d, 'read_make_break', lambda: [])
    monkeypatch.setattr(api._distances, 'start', lambda: None)
    return api


@pytest.mark.parametrize('delay', [0, .2, 2])
def test_late_depth_poll_cannot_reopen_link(screen, rig, delay):
    assert screen.key_depth()['ok']  # first visit can find the keyboard
    assert screen.disconnect()['ok'] and not rig.d.is_open()
    n = len(rig.dev.log)
    rig.clock.now += delay
    result = screen.key_depth()
    assert not rig.d.is_open() and len(rig.dev.log) == n
    assert not result['ok'] and result['kind'] == 'offline'
    assert 'screen' not in rig.s._wanted


def test_queued_press_cannot_reopen_link(screen, rig):
    assert screen.key_depth()['ok']
    rig.s._pressed(47)
    assert rig.s._hit.is_set()
    assert screen.disconnect()['ok']
    n = len(rig.dev.log)
    rig.s._look_now()
    assert not rig.d.is_open() and len(rig.dev.log) == n


def test_disconnect_while_poll_waits_for_transport(screen, rig, monkeypatch):
    read = rig.s._read_depth
    closed = []

    def delayed():
        assert screen.disconnect()['ok']
        closed.append(len(rig.dev.log))
        read()

    monkeypatch.setattr(rig.s, '_read_depth', delayed)
    result = screen.key_depth()
    assert not rig.d.is_open() and closed == [len(rig.dev.log)]
    assert not result['ok'] and result['kind'] == 'offline'


def test_disconnect_before_opening_depth(screen, rig):
    assert screen.disconnect()['ok']
    n = len(rig.dev.log)
    assert not screen.key_depth()['ok']
    assert not rig.d.is_open() and len(rig.dev.log) == n


def test_failed_reconnect_keeps_depth_paused(screen, rig, monkeypatch):
    assert screen.disconnect()['ok']
    with monkeypatch.context() as m:
        def fail():
            raise IOError('absent')
        m.setattr(rig.d, 'connect', fail)
        assert not screen.read()['ok']
    assert not screen.key_depth()['ok'] and not rig.d.is_open()
    assert screen.read()['ok'] and screen.key_depth()['ok']


def test_successful_read_restores_fresh_depth(screen, rig):
    rig.dev.depth[47] = 5
    assert screen.key_depth()['depths'][47] == 5
    assert screen.disconnect()['ok']
    rig.dev.depth[47] = 12
    assert screen.read()['ok']
    assert screen.key_depth()['depths'][47] == 12


def test_first_visit_still_reads_depth(screen, rig):
    rig.d.disconnect()
    assert screen.key_depth()['ok'] and rig.d.is_open()
