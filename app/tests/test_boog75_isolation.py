"""conftest.py at work: the settings of the owner and the keyboard are out of reach of every test."""
import os
from pathlib import Path

import hid
import pytest

import boog75_light


def test_the_profile_is_a_temporary_one():
    folder = boog75_light.default_folder()
    assert 'boog75-tests-' in str(folder) and all('boog75-tests-' in os.environ[k] for k in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA'))
    assert 'boog75-tests-' in str(Path.home())


def test_there_is_no_usb():
    for call in (hid.enumerate, hid.device):
        with pytest.raises(AssertionError):
            call()
