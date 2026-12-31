[Русский](DECISIONS.ru.md)

# Decisions still in force · 2.19.4

> Keep reply 139 for CAL1. Identify the R140 file by SHA-256 because the device response is ambiguous. [build140.py](../firmware/build140.py) · [changes140.txt](../firmware/changes140.txt) · [R140](../README.md)

All rows are active. Evidence names refer to offline suites in [testing](TESTING.md). They establish software behaviour within their fixtures. Revisit a row when its underlying assumption changes and record the replacement evidence.

| Problem | Decision and reason | Risk if removed | Evidence |
| --- | --- | --- | --- |
| Uncertain write | Flush a marker before writing first press settings. Allow local save retries without device traffic. | An old copy could replace new values after restart | audit_2193 N04–N06 |
| Profile transfer | Resolve each macro sign consistently for base and Fn layers. Recheck initial light values under lock. | Wrong macro or loss of a newer edit | audit_2193 N02, N13 |
| Restore RAM | Validate the complete file before automatic writes. Check the session, edits and write permissions under the gate before each batch. | Stale writes after reconnect or an edit, loss of 0.15 mm | restore_safety |
| Advanced Keys targets | Use the factory map excluding Fn for all five modes. The old capture remapped F13 and backslash. | Overwriting remaps or blocking valid keys | advanced_targets |
| Loader contention | Updates asks Windows PnP first because even filtered HID enumeration can open unrelated devices. | Background access during update | update |
| Delayed read | Check retry identity when the first read returns and again when the timer fires. Its callback may already be queued. | Reconnecting after a manual disconnect | update_retry |
| Paths in diagnostics | Omit path fields and replace whole strings containing absolute paths because filenames may contain spaces. | Usernames in support reports | audit_11_13 |
| Manual disconnect | Only an explicit disconnect pauses depth polling, preserving keyboard discovery on first visit. | Depth polling reopens the connection | depth_disconnect |
| Concurrent RGB and settings | Take API gate before driver transaction. Skip late frames. Release lighting before settings, require confirmation before writing. | Deadlock or interleaved replies | light |
| Fn changes during streaming | is_notice recognises only the exact 04 94–97 shape without the usual checksum. Back off on refusal. Never replay a lost frame blindly. | Flicker or accepting corrupt data | light |
| Firmware provenance | Distinguish device reports, manual choices and legacy labels. A checked HEX only suggests a choice. | Incorrect attribution of snapshots and typing counts | audit_08_10, update |
| Uncertain write | Once the first 0x70 transfer starts, the outcome remains unknown until the new or restored table is verified. _guarded_restore rereads state. A third state locks writes because rollback could overwrite another change. | Destructive recovery | hardened, safety_audit, apply_outcome |
| Unreadable Fn assignments | Keep factory defaults plus confirmed writes. Separate unsure from lost after reset. | False readback and wrong restore | layers |
| Different sensor ranges | Select one physical index on the shared board. Require reply 139, two stable holds and bounds. Save spans only. Keep shared curve. | False activation from outliers | calibration |
| Old preferences | Keep 0.15 mm in half alongside legacy values. Preserve removed layers effect data via Prefs._kept and map obsolete selection to flow. | Loss of points or colours during migration | points, light + code review |
| Bridge exposure | pywebview exposes public members. Keep driver and locks behind underscore names and validate arguments again in Python. | Bypass of API restrictions | safety_audit + Boog75Api review |
| Limited macro triggers | F13 is present on the board. Reserve F14–F24 for markers and check existing uses before assignment. | Collision with a real key and unexpected input after exit | macros, SIGNS |
| Partial profile writes | Preflight and token tie confirmation to the previewed state. The token covers normalized actions of macros to add. Apply uses the validated document without reopening the file. The journal checkpoints a multi-step operation. | Applying a stale plan or losing recovery progress | whole_profile, profile_confirmation |
| Reconnection | Startup retries reads only. User action cancels remaining attempts. Explicit disconnect makes lighting yield and pauses Points. | Background services immediately restoring an unwanted connection | code review of Boog75Preview, disconnect, light |
| Clean checkout | Embed fonts from fonts/ by placeholder name in head_inner.html. The legacy index.html manifest is unnecessary. Generated HTML is output only. | A missing bundle breaks compilation and stale outputs can hide missing sources | ui_build |
| Offline adapters | Replace PnP and Raw Input before collection. Block macro I/O and desktop capture. | HID stubs alone allow system queries and listener threads through imported references | isolation, update, language, light |
| Startup isolation | Profile variables cannot isolate the Windows registry. Substitute winreg only in the tray module during tests and preserve API error handling. | Real startup settings can affect lighting and profile tests or be changed by them | isolation, light, whole_profile |
| Public checkout without images | Check reference digests separately from synthetic input through the API. Scope the temporary catalogue copy to the test. Retain local image checks. | Mocking SHA-256 or the API response would hide recognition and selection errors | update, test_a_chosen_file |
| Shared reply 139 | `Firmware.heard` preserves a manual R139 or R140 choice. After a detected update show both until confirmed. | Incorrect snapshots and typing statistics | update |
| Partial writes | Publish the profile's restore target after acknowledgement. On interruption, persist the previous target with auto off. Archive damaged input before local recovery. | Unannounced later writes or loss of the original | test_boog75_recheck.py |
