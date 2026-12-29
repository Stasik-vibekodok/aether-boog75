[Русский](CONTRIBUTING.ru.md)

# First contribution

Start with a fork or fresh clone of main and a topic branch. Open the folder containing [AGENTS](AGENTS.md) in your editor. A useful first request is

> Read AGENTS.md. Find the Quick settings heading in the BOOG75 view. Show the English and Russian strings and the tests that use them. Propose a shorter label. Stay offline and leave USB and settings untouched.

R139 and R140 are firmware versions for the same keyboard. Test app changes against the shared code on `main`. Start with the [change map](docs/CHANGES.md).

- Describe expected and observed behaviour, Windows and app versions, firmware if already known, and minimal steps using simulated data. For an unsafe write, stop and describe the last confirmed state privately.
- Follow [the build guide](DEVELOPMENT.md). Include a regression case that would catch the original bug. Keep formatting churn separate. Preserve notices, provenance and distribution terms.
- Review staged files individually. Exclude release output, caches, captures, real profiles and logs. In the pull request list scope, risks, undo steps, checks and skips, and distinguish simulation from hardware. For UI include both languages using synthetic data. Disclose AI assistance and review its output yourself.
