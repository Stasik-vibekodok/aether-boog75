[Русский](CHANGES.ru.md)

# What to change where

> One configurator in `app/`. Firmware builders [R139](../firmware/build139.py) · [R140](../firmware/build140.py)

Paths start in `app/`. UI paths start in `ui/runtime_src/`, component names expand to `src/components/boog75-NAME.jsx`. Python and test stems expand to `boog75_NAME.py` and `tests/test_boog75_NAME.py`. Follow [build steps](../DEVELOPMENT.md) and [test levels](TESTING.md).

| Task | Start | Dependencies | Tests and risk |
| --- | --- | --- | --- |
| 2.19.3 follow-up audit | points, web, profile_pc, firmware, light, usb | app.jsx, boog75-light.jsx, boog75-firmware.jsx | audit_2193, update_retry · restart, Fn macros, concurrent edits and partial comparisons |
| Advanced Keys targets | socd.ELIGIBLE, dks.TARGETS | codes.FN, bindings, web | advanced_targets · exclude Fn and preserve Remap |
| UI build and fonts | build_runtime.py, compile.cjs, head_inner.html | fonts/, vendor/, ../layouts/boog75.json | ui_build · verify a clean build and offline assets |
| Page | src/app.jsx → Boog75Preview, tab, setTab | src/components/, build_runtime.py, web | preview · reset stale confirmations |
| Style | head_inner.html, src/app.jsx | vendor/theme.jsx, board | preview · clipping at 1000×650, both languages |
| New effect | shows, light (Python + JSX) | register name, period, defaults, preview and translations | shows, light · 81 colours, loop boundary |
| Existing effect | light.render, shows, stock | Prefs, LayerArt, screen | from_base, press_light · preserve saved IDs and cadence |
| PC preference | web, owning service, src/app.jsx | profile_pc, defaults and validation | whole_profile · old and malformed JSON |
| Retry after update | app.jsx, Boog75Preview | update.state, update.times, call | update_retry · stale timer and normal reconnect |
| Pause depth readings | app.jsx, boog75-depth.jsx | web.disconnect, light.step_aside, light.come_back | depth_disconnect · both views and a queued press |
| Reset layer colours | light.default_paint, LightService.status | boog75-light.jsx, Prefs | restore_safety · check pending picker changes and linked colours in both languages |
| Local copies and firmware labels | distances, firmware, web | retry_local_save, app.jsx, boog75-firmware.jsx | audit_08_10 · disk failure and missing reply |
| Depth, distance input and reports | app.jsx, boog75-depth.jsx | drivers/boog75.raw_mm, usb.shareable, web | audit_11_13 · rejected request, decimal comma and paths |
| Rapid Trigger | distances, points, fine, crt | web.apply, apv1_codec.py, drivers/boog75.py | trigger_modes, rt_toggle, points, apply_outcome · separate RAM and permanent writes |
| Macros | macros (Python + JSX) | keys, bindings, codes, profile_pc | macros · avoid duplicate markers and unintended launch |
| Calibration | calibration, web.calibration, src/app.jsx, board | points, apv1_codec.py | calibration, audit_08_10 · stale samples, reconnect, wrong firmware |
| Translation | src/app.jsx → BOOG75_RU, boog75Status | component tx, tray, BOOG75-INSTALLER.iss | review RU/EN errors and fallback text |
| Offline Windows adapters | tests/conftest.py before collection | tests/test_boog75_isolation.py | update, language, light · synthetic input only |
| Windows startup | tray, web.light_autostart | tests/conftest.py, offline_autostart | isolation, light, frozen · keep the user registry untouched |
| Icon | ui/assets/logo.ico, ui/assets/logo.png | tray, web, BUILD-BOOG75-EXE.bat, BOOG75-INSTALLER.iss | frozen + EXE self-test · shortcuts and tray |
| Firmware recognition | firmware (Python + JSX), update | ../docs/SAFETY.md, tests/test_boog75_update.py, web, drivers/boog75.py | update, safety · stop on unknown even if only warned, require evidence per capability |
| Installer | BOOG75-INSTALLER.iss | BUILD-BOOG75-INSTALLER.bat, release notes | compile · preserve AppId, paths, user settings |
| Fn, Remap | remap, layers, codes | web.layers_write, drivers/boog75.py | layers, remap · unknown after missed reply |
| Full profile | profiles, full_profiles, profile_pc | bindings, macros.plan, web.apply_full_profile | whole_profile, profile_confirmation, resync · partial apply and rollback |
| Reply 139 and manual selection | firmware.Firmware.heard, boog75-firmware.jsx | web._heard, firmware.json | update · checking a file does not prove installation |
| Recovery and explicit disconnect | points, profile_pc, web, macros, lonely, light | app.jsx, boog75-firmware.jsx, firmware, usb | test_boog75_recheck.py · D01–D12 |
