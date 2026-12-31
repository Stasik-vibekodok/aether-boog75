[Русский](ARCHITECTURE.ru.md)

# From the window to a key

> One configurator in `app/`. Firmware builders [R139](../firmware/build139.py) · [R140](../firmware/build140.py)

[Development](../DEVELOPMENT.md) · [Hardware](HARDWARE.md) · [Change map](CHANGES.md)

Before manual or profile point writes, `Points` creates and flushes `points.json.pending`. It removes the marker after replacing the local copy. A remaining marker blocks unattended restore on startup. Profile review uses live Fine and CRT bits and tracks the saved target separately. `Prefs.update` checks the original light settings under its lock before writing.

```text
/
├─ app/
│  ├─ boog75_web.py                 Windows / Boog75Api
│  ├─ boog75_*.py, apv1_codec.py    services / codecs
│  ├─ drivers/ + data/              HID / board registry
│  ├─ ui/
│  │  ├─ assets/ + layouts/         PNG, ICO / key maps
│  │  ├─ runtime_src/
│  │  │  ├─ src/components/         JSX
│  │  │  ├─ workspaces/ + vendor/   shared UI / React, Babel, Tailwind
│  │  │  ├─ fonts/                  WOFF2
│  │  │  └─ build/                  generated JS
│  │  └─ index_runtime.html         WebView2
│  ├─ tools/ + tests/fixtures/      utilities / test data
│  └─ BUILD-*.bat + *.iss           PyInstaller / Inno Setup
├─ docs/                            EN + RU
└─ firmware/                        R139 and R140 patch builders
```

## Startup and lifetime

```mermaid
flowchart TD
  M[boog75_web.main] -->|self-test| T[Package checks and return]
  M -->|normal| I[SingleInstance and OnePerPc]
  I --> A[Boog75Api]
  A --> W[WebView2 + React]
  A --> U[Updates]
  U --> B[LightService / Points / Lonely / Macros]
  W <-->|pywebview| A
  A --> D[Boog75Driver]
  B --> D
  D --> H[AulaDevice / hidapi]
  H --> K[MCU1]
```

1. Normal startup enables rotating logs, then checks `single_instance.py` for a running window and `boog75_once.py` across Windows sessions. `boards.py` loads the registry from `data/board_registry.json`. `drivers/__init__.py` selects the driver, with shared machinery in `base.py`.
2. The API builds services, loads `ui/layouts/boog75.json` and labels from `boog75-vk.json` plus `boog75_codes.py`. The local HTML fragment `#boog75-preview` selects the **live** BOOG75 view inside the app. `boog75_sight.py` tracks visibility. `boog75_tray.py` handles autostart, hide, restore and Exit. Refresh the cached menu after changes.
3. The WebView callback starts the tray and update watcher before optional lighting, Points, lonely-press diagnostics and macro listening. These are background services in the app. Closing the window can leave them active. Exit stops watchers, returns lighting, closes the link and releases instance locks.

## One read

```mermaid
sequenceDiagram
  participant UI as Boog75Preview
  participant API as Boog75Api
  participant D as Boog75Driver
  participant K as HID
  UI->>API: window.pywebview.api.read()
  API->>D: connect()
  alt Updates blocks access
    D-->>API: reason
  else allowed
    D->>K: match interface and open
    D->>K: validated requests
    K-->>D: reports
    D-->>API: decoded state
  end
  API-->>UI: result or error
```

In `src/app.jsx`, follow `pywebviewready`, `invoke` and `call`. Startup auto-read allows up to three attempts within a 15 s window. Manual action cancels retries. Handle failed promises and negative results before displaying success. `disconnect` yields lighting and pauses Points. Physical replug is different. `boog75_update.py` observes Plug and Play, blocks access during preparation/loader presence and invokes `_keyboard_away` / `_keyboard_updated`. Recheck firmware and compare snapshots before selective restore.

On removal _keyboard_away notifies lighting and closes the stale handle under both locks. After an update _keyboard_updated marks layer reset. On another read the driver runs read_make_break, then the API checks the Bindings journal and calls come_back on lighting. safety_status reports local state without USB.

## Module index

Python names below expand to `app/boog75_NAME.py`, JSX names to `app/ui/runtime_src/src/components/boog75-NAME.jsx` unless a path is given.

| API / JSX | Python | Responsibility |
|---|---|---|
| read, apply / presets | distances, drivers/boog75.py | On failure, apply reports the trigger write outcome in the outcome field. Compare requested Press/Release with the actual trigger table. |
| points_read, snapshot, profile preview | Points.read | Inspect RAM without APV1 SET. A pending restore still runs on the next eligible poll. |
| points_set, fine_set, crt_set / fine, crt | points, app/apv1_codec.py | Encode first press, adaptive zones, bottom dead zone and Continuous RT. Reapply eligible RAM preferences when auto is enabled. |
| retry_local_save | distances, firmware | Retry local persistence from memory. safety_status exposes unsaved flags. No keyboard traffic. |
| calibration | calibration | Measurement state machine, staged spans and restore via Points polling. |
| remap_keys, layers_write / remap | codes, layers | Action catalogue, base keymap and local record of Fn writes. |
| bindings_apply | bindings, dks, extra, socd | Managed slots and journal, depth actions, Mod Tap / Toggle, opposing-key policy. |
| macros_put / macros | macros, keys | F14–F24 markers, Raw Input observation and Windows SendInput playback. |
| preview_full_profile, apply_full_profile | profiles, full_profiles, profile_pc, macros | Local presets and import/export. Full changes validate PC data, preview differences, require a token and confirmation, checkpoint transitions for recovery. |
| read / Boog75Preview | app.jsx | A read retry belongs to one update. Manual commands, a new update or unmounting cancel its timer. |
| key_depth, disconnect / Boog75Depth, Boog75Live | web, light | Both views stop polling. LightService blocks late polls and press-triggered reads until read succeeds. |
| light_set, light_frame / light, depth, areas | light, shows, stock, screen | Session and mixing, frame functions, stock simulations, separate Desktop Duplication sampling. Preview uses confirmed frames or a demo. |
| usb_trace_report, diagnostic_snapshot | web, usb.shareable | Sanitize nested data in a separate copy. The UI receives the file location separately in usb_path. |
| safety_status, update_prepare / firmware | firmware, update, usb | File recognition, snapshots, USB presence and vendor report diagnostics. |
| typing_add, lonely_status / lonely | typing, lonely | Aggregate counters and optional isolated key events. |

`boog75-board.jsx` draws the BOOG75 layout. Inspect the selected branch in `app.jsx` before editing shared `keyboard.jsx`, `desktop.jsx`, `sections.jsx`, `wizard.jsx`, `board-submit.jsx`, generic components or workspaces. `build_runtime.py` orders scripts, `compile.cjs` transforms JSX. Layout data is embedded for preview and loaded separately by Python.

Inherited `boot.py`, `version.py`, `device_state.py`, `protocol*.py`, other drivers and `data/boards.json` cover upstream diagnostics, metadata, state and protocols. Check imports before removing shared code. `tools/validate_keymap.py` is packaged. Treat diagnostic tools as hardware-capable.


boog75-backdrop.jsx limits window background animation frequency. boog75-areas.jsx maps screen regions to keys.

## Tools and test data

In app/tools, run_boog75_offline_tests.py runs the offline suite. boog75_analyze_trace.py analyses recorded traffic and boog75_language.py examines Windows language switching. The boog75_log, boog75_curve, boog75_noise, boog75_slow and boog75_all measurement tools are outside the offline workflow. The app/tests folder contains conftest.py, feature tests and v* regression suites for earlier versions. The fixtures folder provides read, RGB, DKS and key-pair examples. Create synthetic data for new tests.

## First press state

Points.live tracks the device, saved is the intended PC copy and unsaved marks a failed local write. A background restore publishes a revision through safety_status without querying the device. The UI retains eligibility from the last explicit read. Profile review includes the automatic restore target and referenced local macros. The request epoch prevents late status replies from undoing a manual disconnect.
