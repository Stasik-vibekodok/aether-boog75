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
