# Aether HE for BOOG75 HE · 2.19.4 · Windows x64

[Русский](README.ru.md) · Unofficial Windows fork of [Aether HE by MrWhosNexus and contributors](https://github.com/MrWhosNexus/Aether-HE). Independent of Meletrix, Wuque Studio and the upstream project.

Configure actuation depth, Rapid Trigger, remaps and lighting for **BOOG75 HE**. The screenshots use a simulated keyboard.

## One app for R139 and R140

Choose Setup or the portable ZIP. Both support either firmware. Updating Aether leaves the keyboard firmware unchanged. Skip the builders if you only need the app.

[**Setup EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/AetherHE-BOOG75-2.19.4-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/AetherHE-BOOG75-2.19.4-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/SHA256SUMS.txt)

### Separate firmware builders

- [**R139** · stable, recommended](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/BOOG75-R139-Builder.zip)
- [**R140** · experimental](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 is experimental. I finished this project out of curiosity to see how far I could push the scan rate. I do not plan to use R140 myself and do not recommend it. Choose R139 for everyday use and gaming.

Both builders work offline with the original V30 file. Neither flashes the keyboard. Both firmwares report 139, so Aether shows “R139 / R140”. You can specify the installed version manually. Aether identifies HEX files by SHA-256.

### Scan latency comparison

| Version | Conditions | MCU1 scan rate | Mean scan period | Estimated wait for scan |
|---|---|---:|---:| ---: |
| [Meletrix V0030](https://meletrix.com/pages/firmwares) · V30-D1 test build | Idle, 90 s | 727.02 Hz | 1.375 ms | 0.688 ms |
| R139 | Aether closed, 60 s | 502.75 Hz | 1.989 ms | 0.995 ms |
| R140-D22 | In game, 90 s | 855.10 Hz | 1.169 ms | 0.585 ms |

With regular scans and random press timing, the average wait is half a scan. On that estimate R140-D22 saves **0.103 ms vs V30-D1** and **0.410 ms vs R139**. R139 takes about 0.307 ms longer than V30-D1. Test conditions differed. End-to-end input latency was not measured.

D22's mean scan period was **0.206 ms shorter** than V30-D1 and **0.820 ms shorter** than R139 in these runs. V30-D1 retains the stock scan routines and adds counters and supporting code.

### How R140 differs from R139

R140 checks key positions more often. The average scan in the runs above fell from 1.989 to 1.169 ms. A key crossing its threshold just after a scan will usually wait less for the next check. The 0.820 ms difference applies to a full scan cycle. In-game latency savings have not been measured.

- **Some scans take a little longer.** Over 90 seconds of gameplay on D22, 19 intervals exceeded 1.5 ms (about 0.025%, or one in 4,000 intervals). The longest took 1.601 ms, still below the R139 average. This rate describes scan intervals, not the probability of missing a press. Lighting preparation accounted for the largest measured increase.
- **The sensor controller may need more time to respond.** Reading too early can delay processing of a fresh key position. In a D17 test, there were 34 receive errors in 19,104 attempts with no added delay and zero in 19,104 with an extra 2 µs. D22 and final R140 keep this delay. The D22 game run recorded no receive errors.
- **What remains unknown.** There is no comparable R139 game run for errors. Final R140 omits diagnostic counters. Short tests cannot establish long-session failure rates, temperature or board lifetime. No link between faster scans and unintended presses above the spacebar has been established.

![Quick settings](docs/en-main.png)

## Interface gallery

Select a screenshot to view it at full size.

| Lighting · Spiral and Comet | Rapid Trigger · WASD |
|:---:|:---:|
| [![Lighting · Spiral and Comet](docs/en-lighting.png)](docs/en-lighting.png) | [![Rapid Trigger · WASD](docs/en-rt.png)](docs/en-rt.png) |
| **Fine tuning · travel zones** | **Macros · step editor** |
| [![Fine tuning · travel zones](docs/en-fine.png)](docs/en-fine.png) | [![Macros · step editor](docs/en-macros.png)](docs/en-macros.png) |

## Compatibility

- BOOG75 HE, 81 keys. Tested PCB revision **KG767U-GR_V10_2023.11.01** (V1.0).
- Original configuration **MCU1 V30, protocol V11, MCU2 V18**. The main firmware for this project, **R139**, changes only MCU1.
- Normal USB ID `36B5:2F8F`, bootloader ID `1A81:2070`. A USB ID alone cannot confirm the PCB revision.

## Install

Use 64-bit Windows with Microsoft Edge WebView2 Runtime. Close other keyboard configurators. The binaries are unsigned. Verify the release and its checksums before running anything.

1. Run [Setup](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/AetherHE-BOOG75-2.19.4-Universal-Setup-RU-EN.exe), then select a language and destination folder. For portable use, extract the [application ZIP](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/AetherHE-BOOG75-2.19.4-Universal-Portable.zip) in full. Keep the EXE and _internal together.
2. Open AetherHE-BOOG75.exe and check that BOOG75 HE shows **Linked**. Use **Connect / Read** to reconnect.
3. Review **Quick settings** before writing. Use **Settings → Interface → Language** for Russian. The close button sends Aether to the tray. Choose **Exit** there to stop it.

## Firmware risk

**A failed flash may leave the keyboard unusable.** Independent recovery has not been verified. Stop if you cannot confirm the original V30/V11/V18 combination. Flashing may reset assignments, layers and press/release thresholds. Back up important settings and have a spare keyboard ready.

### Build R139 locally

1. On [Meletrix](https://meletrix.com/pages/firmwares), find **BOOG75/ZOOM75 HE** and select [Keyboard Firmware](https://cdn.shopify.com/s/files/1/0607/2474/0287/files/BOOG75_MCU1_V0030_0fb8a342-6ddd-4bf8-8ac2-ecdbb0a09c6b.7z?v=1753340607) (MCU1 V0030, 7z). The shared listing does not establish R139 compatibility with ZOOM75 HE. Extract the archive outside the project. Use only `BOOG75_MCU1_V0030/BOOG75_MCU1_V0030.hex`. No updater is needed to build R139.

   Archive SHA-256 is `4cfbf21e1d165e9530772bc6ebf607de0447974b852eb1dc9ea7671a0f24113d`.

2. [Download the R139 builder](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/BOOG75-R139-Builder.zip) and extract the entire ZIP. The builder needs the original V30 file on your PC. You do not need to flash V30 first.

3. With Python 3.9+ and the Windows Python launcher installed, double-click [Build-R139.bat](firmware/Build-R139.bat) and paste the path to the extracted HEX data. From the extracted folder run `python build139.py "path-to-original"`. The input SHA-256 must be `608035a72d096a8d2b9d2695280ad1aa81b37748427fa3952571772b510c8c18`.
4. The builder applies 5,301 changed bytes in 187 ranges and writes BOOG75-MCU1-R139.hex beside the input only after verifying SHA-256 `0df7c0aeb78821a0d40a9ce57545fb7740a6aa95391b9321e815442ac191414b`. Existing files are preserved. Building never connects to USB or flashes a keyboard.

### Installing R139

1. If you customized stock V30, save your settings in the manufacturer’s configurator before closing it. Close other configurators, connect the keyboard and open **Checks → Firmware update** in Aether.
2. Choose the generated `BOOG75-MCU1-R139.hex` in the file section. Stop if Aether does not recognize R139 or the SHA-256 differs from the value above.
3. Click **Prepare for the update**. Aether automatically saves a snapshot of readable settings and releases USB. This also applies to stock V30. No separate snapshot is needed. The snapshot does not contain the firmware. Stop if preparation fails.
4. Open `FwUpdate.exe`. Confirm **Device → BOOG75** and select your built R139 in **File**. Check the filename again. The tool may preselect stock V0030.
5. Click **Update** once. Keep power and USB connected throughout the write. On error, save the message and avoid blind retries. Close the updater after it reports success.
6. Wait for the keyboard to reconnect in normal mode. Compare settings with your snapshot, selectively restore them and test typing. Do not start calibration while the bootloader is active.

<details>
<summary>R140 · experimental firmware, not recommended</summary>

R140 is experimental. I finished this project out of curiosity to see how far I could push the scan rate. I do not plan to use R140 myself and do not recommend it. Choose R139 for everyday use and gaming.

### Build R140 locally

1. On [Meletrix](https://meletrix.com/pages/firmwares), find **BOOG75/ZOOM75 HE** and select [Keyboard Firmware](https://cdn.shopify.com/s/files/1/0607/2474/0287/files/BOOG75_MCU1_V0030_0fb8a342-6ddd-4bf8-8ac2-ecdbb0a09c6b.7z?v=1753340607) (MCU1 V0030, 7z). The shared listing does not establish R140 compatibility with ZOOM75 HE. Extract the archive outside the project. Use only `BOOG75_MCU1_V0030/BOOG75_MCU1_V0030.hex`. No updater is needed to build R140.

   Archive SHA-256 is `4cfbf21e1d165e9530772bc6ebf607de0447974b852eb1dc9ea7671a0f24113d`.

2. Extract the R140 builder ZIP. The builder only needs the original V30 file. You do not need to flash V30 first.

3. With Python 3.9+ and the Windows Python launcher installed, double-click [Build-R140.bat](firmware/Build-R140.bat) and paste the path to the extracted HEX data. From the extracted folder run `python build140.py "path-to-original"`. The input SHA-256 must be `608035a72d096a8d2b9d2695280ad1aa81b37748427fa3952571772b510c8c18`.
4. The builder applies 6,447 changed bytes in 279 ranges and writes BOOG75-MCU1-R140.hex beside the input only after verifying SHA-256 `a04883e3c2c4bf8a7ce3dfd9d2b81f65e7a5ab109892efbfad893a39a267e463`. Existing files are preserved. Building never connects to USB or flashes a keyboard.

### Installing R140

1. If you customized stock V30, save your settings in the manufacturer’s configurator before closing it. Close other configurators, connect the keyboard and open **Checks → Firmware update** in Aether.
2. Choose the generated `BOOG75-MCU1-R140.hex` in the file section. Stop if Aether does not recognize R140 or the SHA-256 differs from the value above.
3. Click **Prepare for the update**. Aether automatically saves a snapshot of readable settings and releases USB. This also applies to stock V30. No separate snapshot is needed. The snapshot does not contain the firmware. Stop if preparation fails.
4. Open `FwUpdate.exe`. Confirm **Device → BOOG75** and select your built R140 in **File**. Check the filename again. The tool may preselect stock V0030.
5. Click **Update** once. Keep power and USB connected throughout the write. On error, save the message and avoid blind retries. Close the updater after it reports success.
6. Wait for the keyboard to reconnect in normal mode. Compare settings with your snapshot, selectively restore them and test typing. Do not start calibration while the bootloader is active.

</details>

## Travel calibration · R139 / R140

**We recommend calibrating the keys after installing R139 or R140**, especially after replacing switches. Travel varies even between boards of the same revision. Start with frequently used keys.

1. Open **Settings → Calibration**. Selecting a firmware name does not install it. Both firmwares report 139.
2. Close other apps and disable macros. Windows still receives key presses. Select a key with the mouse, release all keys and press fully twice, holding until prompted each time. Retry if the measurements disagree. F11, Print, Win, both Alt keys and Fn are skipped. Leaving the window cancels the current measurement. Select the key again to restart.
3. Click **Save and apply**. To restore on reconnect, enable that option before saving. Values live on the PC and in keyboard RAM. Use one board per PC profile. **Reset** restores the original values.
4. Start at **0.3–0.5 mm**. Test each key and its neighbours before lowering the threshold gradually. If measurements disagree, release the key fully between attempts.

The wizard estimates travel and keeps the common sensor curve. False activations at 0.1 mm remain possible.

## How it works and its limits

**PC lighting effects require R139 or R140 and Aether running.** You can minimize the window to the tray. Exiting Aether leaves steady white lighting.

- If the first read after a firmware update fails, Aether retries once after three seconds. Manually connecting or disconnecting cancels that retry.
- If a trigger write is unconfirmed, some keys may already have new values. Use **Connect / Read** to check the thresholds. Reading leaves Write Lock in place.
- If the thresholds or firmware label could not be saved, check disk space and choose **Retry saving** before exiting Aether. This only updates local files.
- Without a firmware reply or manual selection, new snapshots and typing statistics show **Unknown**. Existing records keep their labels.
- Press and Release accept **0.7** and **0,7** in steps of 0.1 mm. These fields reject 0.15 mm without rounding.
- A dash means there is no current depth reading. The depth screen retains the deepest measurement.
- Diagnostics shows the local USB log path separately from the JSON. Review the report before sharing.
- **Disconnect** pauses both **Key depth** and **Live depth**. Use **Connect / Read** to resume readings.
- In **Lighting**, choose a base or effect and click **Reset** to restore its default palette, colour source, brightness and effect parameters. Other layers keep their settings.
- In **Lighting → Keyboard memory**, select **Left-right wave** and apply. If Fn changes this mode, select it again. Fn + ↑/↓ controls hardware brightness down to zero. Windows cannot see Fn alone, so it triggers no press effect.
- **0.1 mm actuation.** The stock BOOG75 HE configurator locked out the 0.1 mm first press point. Aether with R139 or R140 unlocks it for every key except Fn. Accidental presses are more likely at this setting.
- Press, Release, Remap, Fn layers, DKS, Mod Tap and SOCD run on the keyboard. Custom first press points (80 keys, excluding Fn), Fine tuning and disabled Continuous RT survive until power loss. After reconnect, first press follows Press and Continuous RT is on until Aether reapplies your settings. Full profiles and disabled Advanced Keys assignments live on the PC. If a macro to be added changes after preview, review the profile again before confirming.
- Advanced Keys supports DKS, Mod Tap, Toggle Key, SOCD and Rappy Snappy on all 80 non-Fn keys. If you changed a key in Remap, restore its original action first.
- The PC plays up to 11 macro triggers using F14–F24. Without Aether those key codes go to Windows. Normal privileges cannot send macro input to elevated windows. Anti-cheat may ban macro use. Check game and tournament rules for SOCD and Rappy Snappy too.
- Audio and app actions from DKS or Mod Tap need Aether's macro workaround. Remap handles them directly. Use a click macro for mouse actions in DKS or Mod Tap.
- Holding Fn + Esc for five seconds or updating resets Press/Release to 1.0 mm, assignments and layers. Review the restore prompt. Reapply SOCD or Rappy Snappy pairs manually because the keyboard cannot report them.

### Fn layers

In Remap, press modifiers in order for Fn, Fn + Shift or Fn + Shift + Alt. Releasing the last modifier ends the layer. Assignments stay on the board. It cannot report them back. Aether shows defaults plus its own records. Use **Write again** after reviewing changes made elsewhere. Some keys are reserved. The layers exclude macros, Menu, wheel, mail and media player shortcuts. Hardware layer lighting appears only when Aether is closed. Layer writes were tested in simulation only.

## Recovery in 2.19.3

- First press accepts 0.15 and 0,15 on supported firmware. Rapid Trigger distances still use tenths. A profile saved while restore is pending captures the current keyboard values.
- If points.json is damaged, repair it and restart or confirm local recovery. Aether archives the original next to it and leaves automatic restore off. A failed profile write also pauses automatic restore. Read and review before applying again.
- If the PC copy is out of date, retry saving before closing Aether. The retry only writes local files. Disconnect pauses macros and lonely press logging until a successful Connect / Read.

## Known issues

- **Unintended presses above the spacebar.** Pressing the spacebar too hard can trigger keys in the row above it. Use a lighter touch.
- **Rare issue.** After a fast sweep across a row, a released key showed 0.1–0.3 mm for several seconds. This happened once and has not recurred. A 0.1 mm threshold could cause an unintended press. If this happens, try a threshold above 0.3 mm. (Restarting Aether or rebooting my PC helped me. Turning off rapidly changing lighting effects or lowering their brightness also helped.)
- Simulation showed that a hard adjacent strike can retrigger a partly released key or release a very shallow hold. A brushed key can stay down up to five seconds while a neighbour is held. Press it again.
- Sleep with two keys held can repeat one key on wake. Alt + Shift may switch language twice. Try Win + Space.
- After about 14 seconds idle, the first press may require 0.2 mm even at 0.1. At 0.1/0.1, brushing or striking neighbouring keys can trigger input. Key flash, Lightning and Trail can turn white under rapid input.

## Verified in previous versions

Testing on the BOOG75 HE covered the Windows EXE with the keyboard connected, Fine tuning and the Russian interface. Installation, uninstallation and upgrade paths were also tested. The owner confirmed that the active lighting effect resumes after Windows wakes from sleep without restarting Aether.

## Still unverified

- Other keyboard units and the ISO layout.
- Running Aether on Windows 10.
- Screen colours in full-screen games.

## For developers

Open the repository root in your editor. To rebuild the UI from source, install Node.js 20 and run `py -3.12 app/ui/runtime_src/build_runtime.py`. Start with offline tests without a keyboard.

[AI instructions](AGENTS.md) · [Development](DEVELOPMENT.md) · [Contributing](CONTRIBUTING.md) · [Change map](docs/CHANGES.md)

[Architecture](docs/ARCHITECTURE.md) · [Board and R139](docs/HARDWARE.md) · [Decisions](docs/DECISIONS.md) · [Testing](docs/TESTING.md) · [Safety](docs/SAFETY.md)

## Contributors

- **Stasik-vibekodok** — BOOG75 HE adaptation author and project owner.
- **Claude Code** and **ChatGPT (Codex)** — AI assistants for development, testing, packaging and documentation. [AI disclosure](AI_DISCLOSURE.md).

## Credits

[GPL v3](LICENSE) · [Upstream notices](NOTICE.md) · [Wuque Studio MIT notice](BOOG75-MIT-LICENSE.txt) · [Third-party credits](THIRD_PARTY_NOTICES.md). Upstream notices describe the original project. This fork includes an offline patch builder. Manufacturer firmware and update utilities are excluded.

## Changes in 2.19.4

- After an interrupted first press write, automatic restore stays off across restarts. Read the keyboard and check the values. Apply a reviewed profile or enable restore if you want the local copy back. Leave `points.json.pending` in place until saving finishes.
- Confirming a profile can replace saved points even with restore off. Cancel to keep them. If an ordinary Fn layer assignment conflicts with a local macro, free the occupied code first.
- Effects stop even when saving fails. Select “Retry saving” before closing to keep them off next time. If a reconnect read fails, select “Disconnect” before the retry to cancel it.
