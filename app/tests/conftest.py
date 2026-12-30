"""Loaded by pytest before any test file: however pytest is started, no test may see the real profile, the settings of the owner or the keyboard.

24.12.2026: `python -m pytest tests/test_boog75_points.py` without the runner changed effects.json and firmware.json in the real %LOCALAPPDATA%."""
import atexit
import os
import shutil
import sys
import tempfile
import types

import pytest

if 'boog75-tests-' not in os.environ.get('LOCALAPPDATA', ''):          # tools/run_boog75_offline_tests.py has done the same already
    _home = tempfile.mkdtemp(prefix='boog75-tests-')
    atexit.register(shutil.rmtree, _home, ignore_errors=True)
    for _k in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA'):
        os.environ[_k] = _home
    os.environ.pop('BOOG75_ENABLE_WRITE', None)


def _denied(*args, **kwargs):
    raise AssertionError('Physical HID forbidden in offline tests')


if getattr(sys.modules.get('hid'), '__file__', None) or 'hid' not in sys.modules:
    _hid = types.ModuleType('hid')
    _hid.enumerate = _hid.device = _hid.Device = _denied
    sys.modules['hid'] = _hid


# Install before collection, including imports by value in boog75_web.
import boog75_update
from boog75_keys import KeyWatch
import boog75_macros
from boog75_screen import Desktop


def _start(watch):
    watch.ok = os.name == 'nt'
    return watch.ok


def _stop(watch):
    watch.ok = False
    watch._down.clear()
    watch._ours.clear()


def _forbid(name):
    def denied(*args, **kwargs):
        raise AssertionError(f'{name} forbidden in offline tests')
    return denied


_read_ids = boog75_update.usb_ids
boog75_update.usb_ids = lambda: None
KeyWatch.start = _start
KeyWatch.stop = _stop
KeyWatch._listen = _forbid('Raw Input')
boog75_macros._user32 = lambda: None
boog75_macros.Windows.send = _forbid('SendInput')
boog75_macros.Windows.held = _forbid('GetAsyncKeyState')
Desktop._open = _forbid('Desktop')


@pytest.fixture
def simulated_usb_ids(monkeypatch):
    """Exercise the real parser only with a synthetic Configuration Manager."""
    import ctypes
    from unittest.mock import Mock

    cm = Mock()
    monkeypatch.setattr(boog75_update, 'os', types.SimpleNamespace(name='nt'))
    monkeypatch.setattr(ctypes, 'WinDLL', lambda name: cm, raising=False)
    return _read_ids, cm


@pytest.fixture(autouse=True)
def offline_autostart(monkeypatch):
    """Only the tray sees this registry. No user startup entry, no real writes."""
    import boog75_tray as tray

    def open_key(root, path):
        assert root is registry.HKEY_CURRENT_USER and path == tray.RUN_KEY
        raise FileNotFoundError(path)

    def deny_write(*args, **kwargs):
        pytest.fail("Windows startup writes are forbidden in offline tests")

    registry = types.SimpleNamespace(
        HKEY_CURRENT_USER=object(), OpenKey=open_key, CreateKey=deny_write,
        SetValueEx=deny_write, DeleteValue=deny_write,
    )
    monkeypatch.setattr(tray, "winreg", registry)
    return registry
