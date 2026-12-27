# Aether HE for BOOG75 HE · 2.18.1

[Download 2.18.1 for Windows](https://github.com/Stasik-vibekodok/aether-boog75/releases/tag/v2.18.1) · Pre-release

[Русский](README.ru.md) · Unofficial Windows fork of [Aether HE by MrWhosNexus and contributors](https://github.com/MrWhosNexus/Aether-HE). Independent of Meletrix, Wuque Studio and the upstream project.

Configure key travel, Rapid Trigger, remaps and layered lighting on the **BOOG75 HE**. Testing covers one 81-key USB 36B5:2F8F board on Windows 11 LTSC 2024. It originally reported MCU1 V30, protocol V11 and MCU2 V18. Only MCU1 was modified. R138 was tested on this board. R139 remains experimental. The image shows a simulated keyboard.

![Quick settings](docs/en-main.png)

## Firmware risk

**A failed update may leave the keyboard unusable. No independent recovery method has been verified.** Rollback was tested only in simulation. Do not install on other revisions or if you cannot confirm the original V30/V11/V18 combination. Avoid R124, R127 and R130–R132. Updating resets assignments, layers and Press/Release. Keep a spare keyboard and a settings backup. PC lighting requires compatible custom firmware starting with R104. Keep R138 if you do not need per-key calibration.

### Build R139 locally

1. On [Meletrix](https://meletrix.com/pages/firmwares), find **BOOG75/ZOOM75 HE** and select [Keyboard Firmware](https://cdn.shopify.com/s/files/1/0607/2474/0287/files/BOOG75_MCU1_V0030_0fb8a342-6ddd-4bf8-8ac2-ecdbb0a09c6b.7z?v=1753340607) (MCU1 V0030, 7z). The shared listing does not establish R139 compatibility with ZOOM75 HE. Extract the archive outside the project. Use only `BOOG75_MCU1_V0030/BOOG75_MCU1_V0030.hex`. No updater is needed to build R139.

   Archive SHA-256 is `4cfbf21e1d165e9530772bc6ebf607de0447974b852eb1dc9ea7671a0f24113d`.

2. With Python 3.9+ and the Windows Python launcher installed, double-click [Build-R139.bat](firmware/Build-R139.bat) and paste the path to the extracted HEX data. Alternatively run `python firmware/build139.py "path-to-original"`. The input SHA-256 must be `608035a72d096a8d2b9d2695280ad1aa81b37748427fa3952571772b510c8c18`.
3. The builder applies 5,301 changed bytes in 187 ranges and writes BOOG75-MCU1-R139-Experimental.hex beside the input only after verifying SHA-256 `0df7c0aeb78821a0d40a9ce57545fb7740a6aa95391b9321e815442ac191414b`. Existing files are preserved. Building never connects to USB or flashes a keyboard.

The [R138 builder](firmware/Build-R138.bat) still accepts the same V30 file. Rollback was tested in simulation with working USB.

## Travel calibration · R139

1. Open **Settings → Calibration**. Selecting a firmware name does not install it. The wizard requires an R139 response from the keyboard.
2. Close other apps and disable macros. Windows still receives key presses. Select a key with the mouse, release all keys and press fully twice, holding until prompted each time. Retry if the measurements disagree. F11, Print, Win, both Alt keys and Fn are skipped.
3. Click **Save and apply**. To restore on reconnect, enable that option before saving. Values live on the PC and in keyboard RAM. Use one board per PC profile. **Reset** restores the original values.

The wizard estimates travel and keeps the common sensor curve. False activations at 0.1 mm remain possible. Modelled scan time increased by about 0.012 ms versus R138. End-to-end latency was not measured.

## Install

Use 64-bit Windows with Microsoft Edge WebView2 Runtime. Close other keyboard configurators. The binaries are unsigned. Verify the release and its checksums before running anything.

1. In Releases, download the portable ZIP and extract the entire folder. Keep the executable and _internal together. The Setup package provides a per-user installation.
2. Open AetherHE-BOOG75.exe and check that BOOG75 HE shows **Linked**. Use **Connect / Read** to reconnect.
3. Review **Quick settings** before writing. Use **Settings → Interface → Language** for Russian. The close button sends Aether to the tray. Choose **Exit** there to stop it.

## How it works and its limits

**Lighting effects require Aether running. With Aether closed, base lighting is white on R138.** The tray is enough.

- In **Lighting → Keyboard memory**, select **Left-right wave** and apply. If Fn changes this mode, select it again. Fn + ↑/↓ controls hardware brightness down to zero. Windows cannot see Fn alone, so it triggers no press effect.
- Press, Release, Remap, Fn layers, DKS, Mod Tap and SOCD run on the keyboard. Custom first press points (80 keys, excluding Fn), Fine tuning and disabled Continuous RT survive until power loss. After reconnect, first press follows Press and Continuous RT is on until Aether reapplies your settings. Full profiles and disabled Advanced Keys assignments live on the PC.
- The PC plays up to 11 macro triggers using F14–F24. Without Aether those key codes go to Windows. Normal privileges cannot send macro input to elevated windows. Anti-cheat may ban macro use. Check game and tournament rules for SOCD and Rappy Snappy too.
- On R138, audio and app actions from DKS or Mod Tap need Aether's macro workaround. Remap handles them directly. Use a click macro for mouse actions in DKS or Mod Tap.
- Holding Fn + Esc for five seconds or updating resets Press/Release to 1.0 mm, assignments and layers. Review the restore prompt. Reapply SOCD or Rappy Snappy pairs manually because the keyboard cannot report them.

### Fn layers

In Remap, press modifiers in order for Fn, Fn + Shift or Fn + Shift + Alt. Releasing the last modifier ends the layer. Assignments stay on the board. It cannot report them back. Aether shows defaults plus its own records. Use **Write again** after reviewing changes made elsewhere. Some keys are reserved. The layers exclude macros, Menu, wheel, mail and media player shortcuts. Hardware layer lighting appears only when Aether is closed. Layer writes were tested in simulation only.

## Known issues

- After sweeping the keys, a released key may show 0.1–0.3 mm for a few seconds and trigger at 0.1 mm. Observed intermittently. The physical cause remains unknown. Try a threshold above 0.3 mm.
- Simulation showed that a hard adjacent strike can retrigger a partly released key or release a very shallow hold. A brushed key can stay down up to five seconds while a neighbour is held. Press it again.
- Sleep with two keys held can repeat one key on wake. Alt + Shift may switch language twice. Try Win + Space.
- After about 14 seconds idle, the first press may require 0.2 mm even at 0.1. At 0.1/0.1, brushing or striking neighbouring keys can trigger input. Key flash, Lightning and Trail can turn white under rapid input.

## Latency

R135 sensor scan intervals on one board were 1.92 ms without PC effects and 2.08 ms with them (+0.16 ms per scan). End-to-end input latency and the R138 difference from stock are **unmeasured**. A spacebar bounce guard can delay an immediate repeat by up to about 21 ms. Lighting updates every 75 ms with about 20 ms of communication per frame.

## Values measured on one board

Start at **0.3–0.5 mm** and lower gradually. The firmware uses 81 travel values (3,128–3,862 sensor units, with averages for F11, Win, both Alt keys and Fn), a 40-point curve and noise and neighbour guards of 16 and 110 units. Recorded noise spans were typically 22, up to 46, and neighbour shifts up to 103. Curve fitting errors on the sample were typically 0.005 mm and up to 0.033 mm. These are not guaranteed physical accuracies. Zero adapts at power-up. Travel can increase but cannot decrease during the session. Other boards may misread depth or trigger at 0.1–0.2 mm.

## Still unverified

Other boards, ISO geometry, Windows 10, native EXE operation with hardware, installer lifecycle, full-screen games with Screen colours, sleep during effects, Fine tuning on hardware and an end-user review of Russian text.

## Source and credits

Use Python 3.12 and Node.js 20. From the repository root run `python app/ui/runtime_src/build_runtime.py`, then `app\BUILD-BOOG75-EXE.bat`. The build installs dependencies into a local environment, runs offline tests and the package self-test. Seven image tests skip when private reference files are absent. Inno Setup 7 is needed for `app\BUILD-BOOG75-INSTALLER.bat`.

[GPL v3](LICENSE) · [Upstream notices](NOTICE.md) · [Wuque Studio MIT notice](BOOG75-MIT-LICENSE.txt) · [Third-party credits](THIRD_PARTY_NOTICES.md). Upstream notices describe the original project. This fork includes an offline patch builder. Manufacturer firmware and update utilities are excluded.
