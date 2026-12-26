from pathlib import Path
from unittest.mock import patch
import pytest
from test_boog75_preview import FakeDev, ORIGINAL
from drivers.boog75 import Boog75Driver, rgb_packet, decode_rgb, edit_rgb
from boog75_profiles import Profiles
from boog75_web import Boog75Api
RGB=bytes([1,1,9,1,0]+[255,0,0]*7)

class RGBDev(FakeDev):
    def __init__(self):
        super().__init__(); self.rgb=RGB; self.bad=False; self.fail_rgb=False
    def write(self,p):
        if p[2] not in (0x18,0x19): return super().write(p)
        assert len(p)==65 and sum(p[1:])%256==0x55
        self.writes.append(p)
        if p[2]==0x19:
            r=bytearray(64); r[1]=0x19; r[3]=25 if self.bad else 26; r[4:30]=self.rgb; r[-1]=(0x55-sum(r[:-1]))&255; self.rx.append(bytes(r))
        else:
            assert p[4]==26; self.rgb=p[5:31]
            if self.fail_rgb: self.fail_rgb=False; self.rgb=RGB
        return 65

def test_rgb_packet():
    p=rgb_packet(0x19); assert p[:5]==bytes([0,0,0x19,0,0]) and p[-1]==0x3c
    p=rgb_packet(0x18,RGB); assert p[:5]==bytes([0,0,0x18,0,26]) and p[5:31]==RGB and sum(p[1:])%256==0x55
    assert decode_rgb(RGB)['speed']==2
    assert edit_rgb(RGB,{'brightness':7,'speed':3})==RGB[:2]+bytes([7,0])+RGB[4:]

@pytest.mark.parametrize('changes',[{'brightness':10},{'on':True},{'colors':['#ffffff']},{'effect':16},{'unknown':1}])
def test_rgb_invalid(changes):
    with pytest.raises(ValueError): edit_rgb(RGB,changes)

def test_rgb_rollback(tmp_path):
    fake=RGBDev(); d=Boog75Driver(None,fake)
    with patch('drivers.boog75.Path.home',return_value=tmp_path),patch('drivers.boog75.time.sleep'):
        assert d.read_rgb()['brightness']==9
        result=d.set_rgb({'brightness':7})
        assert result['rgb']['brightness']==7 and Path(result['backup']).read_bytes()==RGB
        before=fake.rgb; fake.fail_rgb=True
        n=len(fake.writes)
        with pytest.raises(IOError,match='Write Lock'): d.set_rgb({'brightness':6})
        assert fake.rgb==RGB and fake.rgb!=before and d.safety_status()['locked']
        assert sum(p[2]==0x18 for p in fake.writes[n:])==1
        fake.bad=True; n=len(fake.writes)
        # A fresh simulated process still rejects malformed readback before any write.
        d=Boog75Driver(None,fake)
        with pytest.raises(IOError,match='writes disabled'): d.set_rgb({'brightness':5})
        assert [p[2] for p in fake.writes[n:]]==[0x19]

def test_profiles(tmp_path):
    fake=FakeDev(); d=Boog75Driver(None,fake); d.connect=lambda:{}
    api=Boog75Api(d); api._profiles=Profiles(tmp_path/'profiles')
    assert api.save_profile('Gaming')['profiles']==['Gaming']
    assert api._profiles.load('Gaming')==ORIGINAL
    fake.raw[2]=12; fake.raw[3]=2
    with patch('drivers.boog75.Path.home',return_value=tmp_path),patch('drivers.boog75.time.sleep'):
        result=api.load_profile('Gaming'); assert result['ok'] and bytes(fake.raw)==ORIGINAL
        assert Path(result['backup']).read_bytes()[:4]==bytes([0,2,12,2])
        fake.raw[1]=5; n=len(fake.writes)
        assert not api.load_profile('Gaming')['ok']
        assert all(p[2]==0x71 for p in fake.writes[n:])
    api._profiles.save('../test', ORIGINAL)
    assert api._profiles.path('../test').parent==tmp_path/'profiles'
    assert api._profiles.names()==['../test','Gaming']

def test_profiles_corrupt(tmp_path):
    p=Profiles(tmp_path); p.save('X',ORIGINAL); p.path('X').write_text('{}')
    assert p.names()==[]
    with pytest.raises(ValueError): p.load('X')
