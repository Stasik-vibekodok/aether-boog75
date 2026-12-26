"""Real captured stock RGB power frames, replayed ONLY into an offline fake device."""
import json
from pathlib import Path
import pytest
from drivers.boog75 import Boog75Driver, decode_rgb, rgb_packet
from boog75_web import Boog75Api
from test_boog75_v19 import FullDev

capture=json.loads((Path(__file__).parent/'fixtures/boog75-rgb-power-capture.json').read_text())
OFF=bytes.fromhex(capture['off']); ON=bytes.fromhex(capture['on'])

@pytest.mark.parametrize('frame',[OFF,ON])
def test_captured_packet_roundtrip(frame):
    raw=frame[4:30]
    assert rgb_packet(0x18,raw)[1:]==frame
    assert sum(frame)%256==0x55
    assert decode_rgb(raw)['effect']==1

def test_capture_power_cycle_guard_and_backup(tmp_path,monkeypatch):
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
    f=FullDev(); f.rgb=ON[4:30]; d=Boog75Driver(None,f); d.connect=lambda:{}
    api=Boog75Api(d)
    for start,target in [(ON,OFF),(OFF,ON)]:
        n=len(f.writes)
        result=api.apply_rgb(decode_rgb(target[4:30]))
        assert result['ok'],result
        assert result['rgb']==decode_rgb(target[4:30])
        assert Path(result['backup']).read_bytes()==start[4:30]
        assert [bytes(w[1:]) for w in f.writes[n:] if w[2]==0x18]==[target]
        assert api.read_rgb()['rgb']==decode_rgb(target[4:30])
    n=len(f.writes)
    assert api.apply_rgb(decode_rgb(ON[4:30]))['ok']
    assert all(w[2]!=0x18 for w in f.writes[n:])

def test_unsupported_current_effect_blocks_captured_preset(tmp_path,monkeypatch):
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    f=FullDev();f.rgb=ON[4:5]+bytes([12])+ON[6:30]
    d=Boog75Driver(None,f);d.connect=lambda:{}
    result=Boog75Api(d).apply_rgb(decode_rgb(ON[4:30]))
    assert not result['ok'] and all(w[2]!=0x18 for w in f.writes)
