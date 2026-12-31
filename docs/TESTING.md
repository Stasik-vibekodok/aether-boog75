[Русский](TESTING.ru.md)

# Evidence and regression checks

> [R139](../firmware/build139.py) · [R140](../firmware/build140.py) · Verify both HEX digests against the [reference table](SAFETY.md#sha-256). Both builders must reject modified V30 inputs and refuse to overwrite existing output.

**2.19.1 Universal · Windows · 1173 passed, 0 skipped.** The extracted portable app passed its self-test. Both builders reproduced the expected HEX files from V30 and the app recognized both. Installation and physical device operation were not exercised.

## Regression checks for 2.19.4

[Checks N01–N14](../app/tests/test_boog75_audit_2193.py) exercise competing file replacements, Fn macro transfer, forbidden Fn points, missing acknowledgements, duplicate JSON fields, lost mode bits, missing RGB replies, effect shutdown and exit during disk errors. Verify retry cancellation, report redaction, a light edit between review and write, and a dormant restore target. In randomized scenarios, check the pause after an interruption and explicitly resume restore. Include seeds 16, 27 and 45. Check Adaptive when returning to 0.15 mm and drop the first three replies on reconnect. Persistent silence must not cause unbounded retries.

## Regression checks for 2.19.3

The offline runner includes [D01–D12](../app/tests/test_boog75_recheck.py). Exercise both restore orders, malformed files and recovery, 0.15 input, shared macro edits, delayed status, cached refresh and incomplete comparisons. Fail atomic replacements, repeat the same light setting and retry first press, Fine and CRT without device traffic. Cancel listeners and probes on disconnect. Check nested report fields and interrupt a profile before and after one key.

## Automated · no device

Use [step 3](../DEVELOPMENT.md). `app/tools/run_boog75_offline_tests.py` redirects home and app folders to a temporary location, disables pytest plugin autoload, clears BOOG75_ENABLE_WRITE and replaces HID enumeration and device constructors with failing stubs. It discovers `app/tests/test_boog75*.py`. Keep new tests under this pattern and use synthetic inputs. The runner cannot protect against arbitrary native code or subprocesses. Review those first.

The count applies to `v2.19.1`. Investigate skips in each new run. The package self-test checks imports, layout, HTML and icon. It does not exercise rendering or USB.

The `test_boog75_ui_build.py` test copies the UI sources and layout to a temporary folder without the generated HTML or compiled JS in build. It checks compilation and six embedded fonts. The test skips when Node.js is missing from PATH. For UI changes install Node.js 20 and confirm the test ran.

### File recognition without firmware images

For reply 139, verify the shared `R139 / R140` label, manual choice across restart and reread, reset after a detected update and transition to R138 on reply 138. File checks must not identify the installed version. See `test_shared_reply_preserves_user_choice_until_update` and `test_legacy_auto_label_and_checked_file_are_not_proof`.

In `app/tests/test_boog75_update.py`, `test_a_chosen_file` covers R140, R139, R138, R137, R136, DW01 and all five prohibited versions R124, R127, R130, R131 and R132. It first checks fixed public SHA-256 digests, names, verdicts and stop decisions against the application catalogue. A separate test compares the entire catalogue with the [safety table](SAFETY.md#sha-256).

The test then passes inert Base64-encoded text through `update_file`. A temporary copy of the catalogue associates the text digest with the verified entry. The application decodes the input, computes SHA-256 and makes the decision. Assertions cover the basename, size, version selection, stop flag and absence of device writes. Renaming does not change identification. Changing one byte yields unknown. Outside the temporary mapping the original text is also unrecognised.

The public run verifies application logic. It cannot certify absent image contents or firmware safety. For the original eight cases, if the legacy local directory exists, the test additionally requires exactly one HEX matching the expected digest and checks it through the normal application catalogue. Keep images out of Git.

### Windows system adapters

Before collection, `app/tests/conftest.py` substitutes the PnP source, simulates Raw Input start and stop without a thread and blocks SendInput, GetAsyncKeyState and Desktop capture. Tests in `test_boog75_isolation.py` also intercept DLL loading and thread startup. USB list parsing and language changes use synthetic data. Live Windows integration requires separate verification.

### Windows registry isolation

Twenty lighting and full-profile tests previously failed in a Windows sandbox. After an effect change, `light_set` calls `light_status`, which also queries startup status. Redirecting profile folders leaves the registry accessible through its normal API. When Windows denied reading the Run key (WinError 5), the response contained an error. Accessing the missing `light` field could mask it with a KeyError.

The automatic `offline_autostart` fixture in `app/tests/conftest.py` substitutes only the tray module’s winreg reference. Each test starts with a simulated missing startup entry and writes are forbidden. Lighting, profile and driver checks still run. In the application a permission denial remains an error.

For tray changes check `test_boog75_isolation.py` and menu synchronisation in `test_boog75_light.py` as part of the standard suite. Model successful toggles with test-local state. Do not change registry permissions, elevate tests to administrator or disable HID protection.

### Checking restoration and colour reset

The `restore_safety` tests cover APV1 batch interruptions, read-only inspection, malformed preferences and palette persistence. In both languages also reset a base and an effect immediately after picking a colour and after autosave. Reload preferences and check that linked effects keep their own settings when another layer is reset.

## Simulation and regression matrix

- `test_boog75_advanced_targets.py` covers all 80 keys across five modes, both pair positions, Fn rejection and remap protection with simulated hardware.

Test suffixes below follow `test_boog75_`. Exercise negative paths with fakes and fixtures. The firmware execution model used in earlier research is unavailable here. Fn layer writes have simulation evidence only.

| Area | Suites | Check before merge |
| --- | --- | --- |
| UI | preview, v191 | Browser preview, RU/EN, narrow window, no bridge |
| Tray and isolation | isolation, light, frozen | Missing startup entry, permission denial, blocked writes, menu synchronisation |
| File recognition | update | Digest, blocked selection, changed byte, no device writes |
| Trigger writes | apply_outcome | Preflight refusal, loss after blocks 1, 3 and 6, short writes, verified recovery and failure after verification. Check the message and reread in both languages. |
| Local data and calibration | audit_08_10 | File replacement failure, retry without USB, firmware provenance and reconnect. Blur during start or sampling must yield one cancel and no save. |
| Depth, distances, diagnostics | audit_11_13 | Single timer after depth recovery. Type and paste 0,7, cancel review and reject 0,15. Check both JSON exports with synthetic paths in nested errors. |
| USB | update, isolation, safety, hardened | Wrong interface, loader, timeout, no extra write |
| Reconnect after update | update_retry | Simulate timers and late replies in Node.js. In the UI, force the old callback after manual disconnect and verify zero read and points_read calls. |
| Depth | depth_disconnect | Verify zero key_depth calls in both views and a closed simulated link after disconnect. Try a failed reconnect followed by a successful one. |
| RGB | light, shows, screen, lighting_pro | Delta, dropped frame, Fn, unplug and replug |
| RT | points, distances, rt_toggle, trigger_modes | First press vs repeat, limits, loss of RAM |
| CAL1 | calibration | Unsupported version, two holds, outliers, reset, Quick settings layout parity, save badges, input lock while measuring |
| Remap / Fn | remap, layers, resync | Reserved keys, lost acknowledgement, reset |
| Macros / profiles | macros, whole_profile, profile_confirmation | Marker conflicts, changed steps after preview, file replacement during apply, partial failure |
| Packaging | frozen, EXE, ZIP, Setup | Inspect _internal, icons, notices, source and version |

## Hardware · owner only with approval

Follow [safety](SAFETY.md). Define expected state and a stop condition before each test. For a separately authorised lighting check, note the active effect, sleep and wake Windows without holding keys, then compare without restarting. Record observations without raw input. Never include flashing in routine regression.

Previously verified on hardware: Windows EXE, Fine tuning, Russian UI and owner-confirmed lighting resume after sleep. Installation, upgrade and removal were also checked previously. This does not establish recovery after failed flashing, other units, ISO, Windows 10, full-screen game capture or latency.
