"""Preset regressions: the new UI sends ordinary Make/Break pairs only."""
from pathlib import Path
import pytest
from drivers.boog75 import edit_table, decode_table

PRESETS = [('FPS balanced','0.5','0.2'),('FPS sensitive','0.2','0.1'),('Everyday','1.5','0.5'),('Baseline','1.0','0.3')]

@pytest.mark.parametrize('name,make,release',PRESETS)
def test_preset_preserves_other_bytes(name,make,release):
    source=(Path(__file__).resolve().parents[1]/'ui/runtime_src/src/app.jsx').read_text(encoding="utf-8")
    assert f"name:'{name}',make:'{make}',release:'{release}'" in source
    original=bytes(v for i in range(81) for v in (i,2,10,3))
    indices=[32,46,47,48]
    changed=edit_table(original,indices,make,release)
    assert changed[::4]==original[::4] and changed[1::4]==original[1::4]
    for k in decode_table(changed):
        assert (k['make'],k['break'])==((float(make),float(release)) if k['index'] in indices else (1.0,0.3))

@pytest.mark.parametrize('make,release',[(p[1],p[2]) for p in PRESETS])
def test_preset_cannot_write_unknown_mode(make,release):
    original=bytearray(v for i in range(81) for v in (i,2,10,3))
    original[4*32+1]=5
    with pytest.raises(IOError): edit_table(bytes(original),[32,46,47,48],make,release)
