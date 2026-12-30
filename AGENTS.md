[Русский](AGENTS.ru.md)

# Aether HE BOOG75 · 2.19.2 · R139 / R140
Windows x64 configurator for the 81-key BOOG75 HE. Stable release. Work offline by default.

1. Read [safety](docs/SAFETY.md) first. Then find your row in [the change map](docs/CHANGES.md), follow [the architecture](docs/ARCHITECTURE.md) and check [decisions](docs/DECISIONS.md) before simplifying code.
2. Trace one feature from React `Boog75Preview` in `app/ui/runtime_src/src/app.jsx` through WebView2/pywebview to Python `Boog75Api` in `app/boog75_web.py`. Only the restricted `app/drivers/boog75.py` path should reach HID. Upstream Aula screens and version metadata can mislead.
3. Check local changes. Keep the diff focused. Preserve both languages, existing profiles, validation, write locks and explicit recovery. Treat page input as untrusted. Keep API internals private (`_`). Edit JSX/CSS sources, regenerate outputs together.
4. Follow [development](DEVELOPMENT.md) and [regression checks](docs/TESTING.md). For docs check paths, links and language parity. For code run the offline suite, rebuild changed UI first, for packaging build and self-test. Report exact passes, skips and gaps. Update both guides, map, tests and decision rationale when affected.

Get specific permission before normal launch, hardware access, changing USB traffic, installing, stopping a running copy, deleting data/features, publishing or releasing. Never automate flashing. Keep personal files outside Git.

## Before making changes

- Start from `main` and use a short-lived topic branch. Both firmwares share the configurator in `app/`. Their separate builders live in `firmware/`. Keep a single app release.
- Recommend R139 for normal use. R140 is experimental. Faster scanning runs on MCU1. Installing Aether does not change the scan rate. Hardware measurements cover D22. Final R140 was tested in simulation. Half a scan period is an estimate of scan wait only.
- Both firmwares report 139. Preserve the `R139 / R140` label and explicit user selection in `Firmware.heard`. SHA-256 identifies a selected HEX. It cannot prove installation. See [regression checks](docs/TESTING.md).
- Follow the [release checklist](DEVELOPMENT.md). Ship one installer, one portable ZIP, two independent builders and `SHA256SUMS.txt`.
