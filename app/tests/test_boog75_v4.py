from unittest.mock import patch
from pathlib import Path
import pytest
from test_boog75_preview import ORIGINAL
from test_boog75_v3 import RGBDev, RGB
from drivers.boog75 import Boog75Driver, command_packet, edit_rgb, edit_table
from boog75_web import Boog75Api
from boog75_profiles import Profiles

VERSION=bytes.fromhex('00 02 00 08 30 00 44 00 00 11 08 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 bd')
class DiagnosticDev(RGBDev):
    def __init__(self):
        super().__init__(); self.map=bytes(v for i in range(81) for v in (i+27, i%4)); self.bad_map=False
    def write(self,p):
        if p[2] not in (2,0x5b): return super().write(p)
        assert len(p)==65 and sum(p[1:])%256==0x55
        self.writes.append(p)
        if p[2]==2: self.rx.append(VERSION)
        else:
            seq=p[5]; chunk=self.map[(seq-0x30)*58:(seq-0x30+1)*58]; r=bytearray(64); r[1]=0x5b; r[3]=len(chunk)+1; r[4]=seq; r[5:5+len(chunk)]=chunk; r[-1]=(0x55-sum(r[:-1]))&255
            if self.bad_map: r[-1]^=1
            self.rx.append(bytes(r))
        return 65

@pytest.fixture
def setup(tmp_path,monkeypatch):
    fake=DiagnosticDev(); d=Boog75Driver(None,fake); d.connect=lambda:{}
    api=Boog75Api(d); api._profiles=Profiles(tmp_path/'profiles')
    monkeypatch.setattr('drivers.boog75.Path.home',lambda:tmp_path)
    monkeypatch.setattr('drivers.boog75.time.sleep',lambda _:None)
    return fake,d,api

def test_diagnostics(setup):
    f,d,a=setup
    assert a.diagnostics()['version']==dict(firmware='V30',protocol='V11',mcu2='V18')
    assert f.writes[0]==bytes.fromhex('00 00 02')+bytes(61)+bytes([0x53])
    r=a.read_keymap(); assert r['ok'] and len(r['keymap'])==81
    assert r['keymap'][0]==dict(index=0,code=27,parameter=0,label='Esc',cap='Esc',plain=27,changed=False)
    assert r['keymap'][-1]['code']==107
    assert [p[2] for p in f.writes]==[2,0x5b,0x5b,0x5b]
    assert [p[5] for p in f.writes[1:]]==[0x30,0x31,0x32]
    f.bad_map=True; assert not a.read_keymap()['ok']
    with pytest.raises(ValueError): command_packet(0x5a,b'0')

def test_combined_profile(setup):
    f,d,a=setup
    assert a.save_profile('Old')['ok']; assert a.save_profile('Full',True)['ok']
    assert a.list_profiles()['profile_details']==[{'name':'Full','rgb':True},{'name':'Old','rgb':False}]
    f.raw[:]=edit_table(ORIGINAL,[0],1.2,.4); f.rgb=edit_rgb(RGB,{'brightness':5})
    assert a.load_profile('Old')['ok']; assert f.rgb[2]==5
    f.raw[:]=edit_table(ORIGINAL,[0],1.2,.4)
    r=a.load_profile('Full'); assert r['ok'] and bytes(f.raw)==ORIGINAL and f.rgb==RGB
    assert Path(r['backup']).exists() and Path(r['rgb_backup']).exists()

def test_combined_rollback(setup):
    f,d,a=setup
    new=edit_table(ORIGINAL,[0],1.2,.4); rgb=edit_rgb(RGB,{'brightness':5})
    a._profiles.save('Full',new,rgb); f.fail_rgb=True
    r=a.load_profile('Full'); assert not r['ok'] and 'restored' in r['error']
    assert bytes(f.raw)==ORIGINAL and f.rgb==RGB

def test_preflight(setup):
    f,d,a=setup
    a._profiles.save('Full',edit_table(ORIGINAL,[0],1.2,.4),RGB); f.bad=True
    assert not a.load_profile('Full')['ok']; assert set(p[2] for p in f.writes)=={0x71,0x19}

def test_corrupt_combined(setup):
    f,d,a=setup
    a._profiles.save('Full',ORIGINAL,RGB); p=a._profiles.path('Full'); p.write_text(p.read_text().replace(RGB.hex(),'00'))
    assert a.list_profiles()['profiles']==[]; assert not a.load_profile('Full')['ok']; assert f.writes==[]
