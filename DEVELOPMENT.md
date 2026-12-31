[Русский](DEVELOPMENT.ru.md)

# Windows development · 2.19.4

Read [safety](docs/SAFETY.md) before running anything. The following PowerShell blocks build files and test offline. Stop on any failure. Use a fresh directory because PyInstaller replaces its output.

Keep the offline regression file [test_boog75_recheck.py](app/tests/test_boog75_recheck.py) in the test copy. Rebuild the runtime before checking delayed bridge responses and local recovery with a simulated API.

Run [N01–N14](app/tests/test_boog75_audit_2193.py) with temporary data. To simulate a restart, keep the whole preferences directory including `points.json.pending`. Also exercise cancellation in the built HTML with a simulated API.

## 1. Environment

Use Windows x64. Install Git for Windows, 64-bit Python 3.12 with the py launcher and Node.js 20 on PATH. Reopen PowerShell. For the installed UI ensure Edge WebView2 Runtime is present. Install Inno Setup 7 in a standard location for Setup. Downloading the GitHub source ZIP and extracting it also works for building. In that case open PowerShell in the folder containing app and skip the first two lines.

```powershell
git clone https://github.com/Stasik-vibekodok/aether-boog75.git public-docs
Set-Location public-docs
py -3.12 --version
node --version
```

All remaining blocks start at the repository root. No npm install or venv activation needed. Keep `BOOG75_PACKAGE_ONLY` unset. For an unchanged UI skip to step 3.

## 2. Change and rebuild the UI

Start in `app/ui/runtime_src/src/app.jsx` at `Boog75Preview`. Follow [the change map](docs/CHANGES.md). Edit the JSX and `head_inner.html` styles. Check inline translations as well as BOOG75_RU. A new component must export what the view consumes. Use a local browser with `app/ui/index_runtime.html#boog75-preview` (append the fragment in the address bar) for a visual check without the native bridge. Never launch the desktop shell as a preview.

Run this command at the repository root. The builder reads local fonts from `app/ui/runtime_src/fonts/`, uses the bundled React, Tailwind and Babel, and invokes Node.js. It needs no network, legacy manifest or previous build output.

```powershell
py -3.12 app/ui/runtime_src/build_runtime.py
```

Expect 34 modules on this baseline and a new `app/ui/index_runtime.html`. Review it together with `app/ui/runtime_src/build/`. Without source changes Git should show no content diff after line-ending normalization. The EXE script packages the existing HTML.

## 3. First build and offline tests

```powershell
$env:BOOG75_NONINTERACTIVE = '1'
.\app\BUILD-BOOG75-EXE.bat
```

The BAT creates `release/buildenv`, installs `hidapi>=0.14`, `pywebview>=6.0`, `pystray>=0.19,<1`, `pillow>=10`, `pyinstaller>=6.11,<7` and `pytest>=8,<10` via pip, checks dependencies, runs the offline suite, imports the layout validator and builds the onedir EXE. Allow package downloads. The final invocation includes `--self-test` and exits before opening the device. Look for Build complete. To repeat tests alone after bootstrap use

```powershell
$env:PYTHONUTF8 = '1'
.\release\buildenv\Scripts\python.exe app/tools/run_boog75_offline_tests.py
```

The full Windows run uses Node.js 20 and Python 3.12. No firmware images are required. Offline tests require neither administrator rights nor access to the Windows startup key. See [expected results](docs/TESTING.md). Do not substitute a bare pytest invocation or START-BOOG75.bat.

The suite simulates Windows device lists, keyboard listening and language changes. See the [isolation checks](docs/TESTING.md) before adding a system adapter.

## 4. Installer and portable folder

```powershell
cmd /c ".\app\BUILD-BOOG75-INSTALLER.bat <nul"
```

This repeats the full build and compiles `app/BOOG75-INSTALLER.iss`. Redirecting input skips the final pause. Check for `release/AetherHE-BOOG75-2.19.4-Universal-Setup-RU-EN.exe`. For portable only, step 3 suffices. Archive the entire folder including _internal and notices. Use a fresh ZIP destination.

```powershell
Compress-Archive -Path .\release\AetherHE-BOOG75 -DestinationPath .\release\AetherHE-BOOG75-2.19.4-Universal-Portable.zip
Get-FileHash .\release\AetherHE-BOOG75-2.19.4-Universal* -Algorithm SHA256
```

## 5. Future release checklist

1. For an approved release search tracked sources for the old version. Update VERSION and self-test text in `app/boog75_web.py`, trace metadata in `boog75_usb.py`, labels and exports in `src/app.jsx`, assertions in `test_boog75_v162.py` and `test_boog75_v191.py`. Upstream `app/version.py` describes another release stream.
2. Update AppVersion, OutputBaseFilename, four-part VersionInfoVersion and release-note source in the ISS. Match the installer BAT output check and message. Add bilingual release notes under app, update BOOG75-CHANGELOG, both READMEs, versioned links and commands. Keep AppId stable. Keep the Windows executable version in `app/BOOG75-VERSION.txt` in sync with the installer and the application.
3. Rebuild UI, test a clean clone and inspect packages. Record dependency versions, hashes and known gaps. Check install, upgrade and removal only in an approved isolated environment. Review source availability, notices and privacy. Prepare a matching vX.Y.Z tag and release draft with checksums and source. Publish only with explicit permission. No automated release workflow is included.

## 6. Universal release contents

Build the app and both firmware builders from one verified commit on `main`. Version the app independently of the firmware numbers.

| GitHub Releases asset | Check |
|---|---|
| `AetherHE-BOOG75-<version>-Universal-Setup-RU-EN.exe` | Keep the AppId for upgrades. Setup does not flash firmware. |
| `AetherHE-BOOG75-<version>-Universal-Portable.zip` | Extract to an empty folder. Run the EXE only with `--self-test`. Check version, `_internal`, licenses and guides. |
| `BOOG75-R139-Builder.zip` | Include `Build-R139.bat`, `build139.py`, `changes139.txt`, licenses and release notes. |
| `BOOG75-R140-Builder.zip` | Include the matching R140 files and the developer warning in both languages. R140 is experimental. |
| `SHA256SUMS.txt` | List each of the four files by exact name with its SHA-256 digest. |

Verify each builder separately with a local V30 copy using the [test matrix](docs/TESTING.md). Keep HEX files, vendor tools, profiles and logs out of ZIPs. After approved publication, check the tag, Latest designation, digests and direct links in both READMEs while signed out. Keep older app releases archived.
