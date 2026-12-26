"""Loaded by pytest before any test file: however pytest is started, no test may see the real profile, the settings of the owner or the keyboard.

24.12.2026: `python -m pytest tests/test_boog75_points.py` without the runner changed effects.json and firmware.json in the real %LOCALAPPDATA%."""
import atexit
import os
import shutil
import sys
import tempfile
import types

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
