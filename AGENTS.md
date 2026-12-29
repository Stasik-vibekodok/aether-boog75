[Русский](AGENTS.ru.md)

# Aether HE BOOG75 · 2.19.0-r140.1 · R140
Windows x64 configurator for the 81-key BOOG75 HE. Experimental low-latency branch. Work offline by default.

1. Read [safety](docs/SAFETY.md) first. Then find your row in [the change map](docs/CHANGES.md), follow [the architecture](docs/ARCHITECTURE.md) and check [decisions](docs/DECISIONS.md) before simplifying code.
2. Trace one feature from React `Boog75Preview` in `app/ui/runtime_src/src/app.jsx` through WebView2/pywebview to Python `Boog75Api` in `app/boog75_web.py`. Only the restricted `app/drivers/boog75.py` path should reach HID. Upstream Aula screens and version metadata can mislead.
3. Check local changes. Keep the diff focused. Preserve both languages, existing profiles, validation, write locks and explicit recovery. Treat page input as untrusted. Keep API internals private (`_`). Edit JSX/CSS sources, regenerate outputs together.
4. Follow [development](DEVELOPMENT.md) and [regression checks](docs/TESTING.md). For docs check paths, links and language parity. For code run the offline suite, rebuild changed UI first, for packaging build and self-test. Report exact passes, skips and gaps. Update both guides, map, tests and decision rationale when affected.

Get specific permission before normal launch, hardware access, changing USB traffic, installing, stopping a running copy, deleting data/features, publishing or releasing. Never automate flashing. Keep personal files outside Git.
