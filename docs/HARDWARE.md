[Русский](HARDWARE.ru.md)

# BOOG75 HE · R139 / R140

> R140 speeds up scanning and lighting preparation, keeps reply 139 and adds 2 µs to MCU2 sensor setup. Hardware data covers D22. [build140.py](../firmware/build140.py) · [changes140.txt](../firmware/changes140.txt) · [R140](../README.md)

[Safety](SAFETY.md) · [Evidence](TESTING.md) · [Architecture](ARCHITECTURE.md)

**Scope.** 81 positions, KG767U-GR_V10_2023.11.01 (PCB V1.0), factory MCU1 V30 / protocol V11 / MCU2 V18. MCU1 handles input decisions, USB and RGB. MCU2 is understood to supply sensor readings. Its implementation is unverified and remains unchanged. The same USB IDs or a shared download listing cannot establish compatibility with another board.

V30 provides the baseline trigger table, mappings, advanced actions and stock lighting. R139 adds the accumulated MCU1 changes including host RGB frames, custom first press, Fine tuning, per-key Continuous RT control and CAL1 calibration. `firmware/Build-R139.bat` wraps `build139.py`, which checks the original V30 file and applies `changes139.txt` locally with an output hash check. R140 uses the matching `Build-R140.bat`, `build140.py` and `changes140.txt`. Both builders use the original V30 as input. The original image, complete firmware sources, hardware model and updater are outside this tree. A file match proves neither installed version nor board identity.

## Transport

Windows Plug and Play distinguishes normal 36B5:2F8F from loader 1A81:2070. After the update guard, require exactly one FF01/0001 vendor interface and compare the opened path. HID output includes a report ID byte plus 64 bytes. Normal packet byte sum modulo 256 is 0x55. Distinguish unsolicited Fn notices. Recheck version before mutation. A successful send alone cannot confirm the new state.

For PC effects keep Left-right wave selected and lighting on. Every 75 ms the host may send 81 RGB triples with CRC32 in five parts, a delta for up to 48 changes or a keepalive. Zero brightness can hide a valid session. On expiry R139 returns to white. Raw Input misses Fn alone. A tray session can keep running.

## Where state lives

- **Keyboard, persistent.** Press/Release, keymap, Fn layers, hardware actions such as DKS, Mod Tap and SOCD operate without Aether. Reset/update can erase settings. A pair cannot be read back reliably. Fn → Shift → Alt selects successive layers in that order. Releasing the last modifier exits the layer. Reserved keys and allowed outputs differ from base Remap.
- **Keyboard RAM.** First press for up to 80 keys excluding Fn, adaptive distances in three depth zones, bottom dead zone, disabling Continuous RT, calibrated spans and live RGB. After power loss first press follows Press and Continuous RT defaults on. Check auto-restore choices separately for points and calibration.
- **PC.** Under `%LOCALAPPDATA%\AetherHE-BOOG75`, `webview/` holds interface preferences, `points.json`, `distances.json`, `layers.json` and `effects.json` track different settings. `firmware.json` and `snapshot.json` support comparison. Keep full profiles, disabled actions, journals, `aether.log`, `typing.json` and `lonely.json` private. Profiles and backups also use `%USERPROFILE%\BOOG75-profiles` and `%USERPROFILE%\BOOG75-backups`. Portable builds also use local state.
- **Macros.** `macros.json` holds PC actions. Up to eleven assigned triggers can emit F14–F24 after exit. Windows privilege boundaries can block playback. Review imports for program launches and check game rules.

## Hall travel and Rapid Trigger

The magnet changes the field at the sensor. A common curve converts the signal into estimated travel. Rapid Trigger responds to movement after direction changes. Press and Release govern downward and upward movement. A separate first threshold can delay initial activation without increasing subsequent travel. Standard RT can return to the initial threshold on release while Continuous RT keeps tracking movement until the key returns to the top.

CAL1 requires a live reply of 139 from either R139 or R140. In `Measurement.feed`, rest, stable bottom hold, release and repeat provide two median estimates. Four samples must span at most six internal units. The two holds may differ by at most eight. Range and per-position checks follow. F11, Print, Win, both Alt and Fn are excluded. Only final spans and preferences persist in `calibration-r139.json`. The curve stays shared. Never transfer calibration between units.

At 0.1 mm small disturbances may cause extra input. Residual travel was observed once. Neighbour interactions in simulation and wake with held keys deserve separate tests. See [known issues](../README.md) for symptoms.
