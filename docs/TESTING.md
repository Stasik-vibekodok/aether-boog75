[Русский](TESTING.ru.md)

# Evidence and regression checks

## Automated · no device

Use [step 3](../DEVELOPMENT.md). `app/tools/run_boog75_offline_tests.py` redirects home and app folders to a temporary location, disables pytest plugin autoload, clears BOOG75_ENABLE_WRITE and replaces HID enumeration and device constructors with failing stubs. It discovers `app/tests/test_boog75*.py`. Keep new tests under this pattern and use synthetic inputs. The runner cannot protect against arbitrary native code or subprocesses. Review those first.

2.18.2 results in both a restricted Windows sandbox and a regular Windows environment with Python 3.12.4 and Node 20.16.0: **1129 passed, 8 skipped**. Eight file recognition cases in test_boog75_update lack private images. Leave them skipped. Do not assume other skips are expected. Verify package imports, layout, HTML and icon with the build's self-test. It does not exercise rendering or real USB.

The `test_boog75_ui_build.py` test copies the UI sources and layout to a temporary folder without the generated HTML or compiled JS in build. It checks compilation and six embedded fonts. The test skips when Node.js is missing from PATH. For UI changes install Node.js 20 and confirm the test ran.

### Windows registry isolation

Twenty lighting and full-profile tests previously failed in a Windows sandbox. After an effect change, `light_set` calls `light_status`, which also queries startup status. Redirecting profile folders leaves the registry accessible through its normal API. When Windows denied reading the Run key (WinError 5), the response contained an error. Accessing the missing `light` field could mask it with a KeyError.

The automatic `offline_autostart` fixture in `app/tests/conftest.py` substitutes only the tray module’s winreg reference. Each test starts with a simulated missing startup entry and writes are forbidden. Lighting, profile and driver checks still run. In the application a permission denial remains an error.

For tray changes check `test_boog75_isolation.py` and menu synchronisation in `test_boog75_light.py` as part of the standard suite. Model successful toggles with test-local state. Do not change registry permissions, elevate tests to administrator or disable HID protection.

## Simulation and regression matrix

Test suffixes below follow `test_boog75_`. Exercise negative paths with fakes and fixtures. The firmware execution model used in earlier research is unavailable here. Fn layer writes have simulation evidence only.

| Area | Suites | Check before merge |
| --- | --- | --- |
| UI | preview, v191 | Browser preview, RU/EN, narrow window, no bridge |
| Tray and isolation | isolation, light, frozen | Missing startup entry, permission denial, blocked writes, menu synchronisation |
| USB | update, isolation, safety, hardened | Wrong interface, loader, timeout, no extra write |
| RGB | light, shows, screen, lighting_pro | Delta, dropped frame, Fn, unplug and replug |
| RT | points, distances, rt_toggle, trigger_modes | First press vs repeat, limits, loss of RAM |
| CAL1 | calibration | Unsupported version, two holds, outliers, reset |
| Remap / Fn | remap, layers, resync | Reserved keys, lost acknowledgement, reset |
| Macros / profiles | macros, whole_profile | Marker conflicts, stale preview, partial failure |
| Packaging | frozen, EXE, ZIP, Setup | Inspect _internal, icons, notices, source and version |

## Hardware · owner only with approval

Follow [safety](SAFETY.md). Define expected state and a stop condition before each test. For a separately authorised lighting check, note the active effect, sleep and wake Windows without holding keys, then compare without restarting. Record observations without raw input. Never include flashing in routine regression.

Previously verified on hardware: Windows EXE, Fine tuning, Russian UI and owner-confirmed lighting resume after sleep. Installation, upgrade and removal were also checked previously. This does not establish recovery after failed flashing, other units, ISO, Windows 10, full-screen game capture or latency.
