"""conftest.py at work: the settings of the owner and the keyboard are out of reach of every test."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import hid
import pytest

import boog75_light
from boog75_keys import KeyWatch
from boog75_macros import Windows
from boog75_screen import Desktop
from boog75_update import usb_ids
from boog75_web import usb_ids as web_ids


@pytest.fixture
def native_tripwire(monkeypatch):
    import ctypes
    import threading

    def forbidden(*args, **kwargs):
        pytest.fail("Reached native library or listener thread")

    monkeypatch.setattr(ctypes, 'WinDLL', forbidden, raising=False)
    monkeypatch.setattr(threading.Thread, 'start', forbidden)


def test_offline_pnp_at_collection(native_tripwire):
    assert usb_ids() is None
    assert web_ids() is None


def test_offline_raw_input(native_tripwire):
    watch = KeyWatch(lambda key: pytest.fail("unexpected key"))
    assert watch.start() == watch.ok == (os.name == 'nt')
    assert watch._thread is None
    watch.stop()
    assert not watch.ok


def test_offline_macro_input(native_tripwire):
    windows = Windows()
    with pytest.raises(AssertionError, match='SendInput'):
        windows.send([])
    with pytest.raises(AssertionError, match='GetAsyncKeyState'):
        windows.held(0)


def test_offline_desktop(native_tripwire):
    with pytest.raises(AssertionError, match='Desktop'):
        Desktop()


def test_the_profile_is_a_temporary_one():
    folder = boog75_light.default_folder()
    assert 'boog75-tests-' in str(folder) and all('boog75-tests-' in os.environ[k] for k in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA'))
    assert 'boog75-tests-' in str(Path.home())


def test_there_is_no_usb():
    for call in (hid.enumerate, hid.device, hid.Device):
        with pytest.raises(AssertionError):
            call()


def test_autostart_is_isolated(offline_autostart, monkeypatch):
    import boog75_tray as tray

    # Even a regression re-importing winreg inside set_autostart must never
    # reach the user's Run key when this test exercises both write paths.
    monkeypatch.setitem(sys.modules, 'winreg', None)
    assert tray.winreg is offline_autostart
    monkeypatch.setattr(tray, 'os', SimpleNamespace(name='nt'))
    assert tray.get_autostart() == dict(supported=True, enabled=False)
    for on in (True, False):
        with pytest.raises(pytest.fail.Exception, match="startup writes"):
            tray.set_autostart(on)


def test_autostart_access_denied_is_not_reported_as_disabled(offline_autostart, monkeypatch):
    import boog75_tray as tray
    from boog75_web import Boog75Api

    def denied(*args):
        raise PermissionError("registry denied")

    monkeypatch.setattr(tray, 'os', SimpleNamespace(name='nt'))
    monkeypatch.setattr(offline_autostart, 'OpenKey', denied)
    with pytest.raises(PermissionError, match="registry denied"):
        tray.get_autostart()
    api = Boog75Api(driver=SimpleNamespace())
    assert api.light_status() == {'ok': False, 'error': 'registry denied'}
