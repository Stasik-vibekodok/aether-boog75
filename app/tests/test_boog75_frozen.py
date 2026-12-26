import sys
import boog75_tray as tray

def test_packaged_startup(monkeypatch):
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', r'C:\Program Files\Aether\AetherHE-BOOG75.exe')
    assert tray.autostart_command() == r'"C:\Program Files\Aether\AetherHE-BOOG75.exe" --autostart'
