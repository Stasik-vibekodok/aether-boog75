import pytest
from drivers.boog75 import rgb_packet, decode_rgb, Boog75Driver
from test_boog75_v3 import RGB, RGBDev

@pytest.mark.parametrize('effect',range(7,16))
def test_unsupported(effect):
    raw=RGB[:1]+bytes([effect])+RGB[2:]
    assert decode_rgb(raw)['effect']==effect
    with pytest.raises(ValueError): rgb_packet(0x18,raw)
    f=RGBDev();d=Boog75Driver(None,f)
    with pytest.raises(ValueError): d.set_rgb({'effect':effect})
    f.rgb=raw
    with pytest.raises(ValueError): d.set_rgb({'brightness':2})
    assert all(p[2]==0x19 for p in f.writes)
