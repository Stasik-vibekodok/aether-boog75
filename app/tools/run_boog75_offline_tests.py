"""Run all BOOG75 pytest suites without any physical HID access (also build gate)."""
import glob
import os
from pathlib import Path
import sys
import tempfile
import types

ROOT=Path(__file__).resolve().parents[1]

def main():
    with tempfile.TemporaryDirectory(prefix='boog75-tests-') as home:
        for k in ('HOME','USERPROFILE','APPDATA','LOCALAPPDATA'):
            os.environ[k]=home
        os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
        os.environ.pop('BOOG75_ENABLE_WRITE',None)
        h=types.ModuleType('hid')
        def denied(*args,**kwargs):
            raise AssertionError('Physical HID forbidden in offline tests')
        h.enumerate=h.device=h.Device=denied
        sys.modules['hid']=h
        os.chdir(ROOT)
        sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
        import pytest
        return pytest.main(['-q',*sorted(glob.glob('tests/test_boog75*.py'))])

if __name__=='__main__':
    raise SystemExit(main())
