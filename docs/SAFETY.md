[Русский](SAFETY.ru.md)

# Hardware and data safety

**Default to offline tests.** Read [the test matrix](TESTING.md). A normal launch can connect and reapply preferences automatically. Even enumeration can touch hardware. Never use a connected device for exploratory commands.

1. Do not run START-BOOG75.bat, a normal EXE, the Python entry point without self-test or live tools such as boog75_log, curve, noise, all or slow during offline work. Do not start another configurator.
2. Hardware tests require explicit approval for the exact operation, confirmed revision and versions, backup of settings and a spare input device. Stop on unknown identity, multiple matches, loader mode, lost acknowledgement or Write Lock. Preserve evidence privately. Never force retries or clear journals to bypass checks.
3. Fn + Esc for five seconds or an update can reset settings including mappings, layers and Press/Release (1.0 mm). Snapshots cannot reconstruct everything or restore firmware. Another configurator may invalidate recorded assignments. Power loss clears RAM. Do not erase slots, probe new commands, touch MCU2 or bridge contacts. Independent recovery is unproven. Flashing can disable the board permanently. Leave it to the owner.
4. Never publish dumps, firmware, vendor tools, local folders, calibration, key histories, raw diagnostics, screenshots with personal data or macros. Screen colours samples the display. Optional lonely-press diagnostics can retain up to 50 identifiers with times. Use synthetic examples.

An unknown HEX may produce only a warning. Stop even if the button is enabled. Under Write Lock, preparation can release USB without a fresh snapshot. Verify a usable backup separately.

## File identification only

The shared [SHA-256 table](SAFETY.md#sha-256) must match `app/boog75_firmware.py` exactly. The update tests parse the Russian warning literally. Historical entries do not imply approval to install.

## SHA-256

| File / Файл | SHA-256 |
|---|---|
| `R140.hex`  | a04883e3c2c4bf8a7ce3dfd9d2b81f65e7a5ab109892efbfad893a39a267e463 |
| `R139.hex`  | 0df7c0aeb78821a0d40a9ce57545fb7740a6aa95391b9321e815442ac191414b |
| `R138.hex`  | 5e851e3073d02daa4baf21d1f8b74d5862efddc6ac4f5ea8b05d516612293c27 |
| `R137.hex`  | 1c12a58e9473cfc20c7df79f0515dff69d6306450aef807d0de695c4d40489df |
| `R134.hex`  | a075002e233560d1ac73c2e1fc2f0b5da84a79c6097406b8ac1cc238b8d26da7 |
| `R135.hex`  | 6c1609bb2e31fa3a34d3e385c198cc0870634679f8aab025851e8f6d056f3058 |
| `R136.hex`  | d04505074d4ecbfd0bca1e36674491244be3acac98456350c1cdf10a7102b05b |
| `R104.hex`  | ee2d1acf07c59671571c4cd0f4c69b5f01124c0c863acd69f4d470c2ea9a26e6 |
| `R122.hex`  | 69d6501118849d5c8f48e98695f7637b8bc892100dcd8e8fed038e7dcb8595cc |
| `R123.hex`  | 9b48b267bf9f93e2551fa162e0a27a0aab930e66bf31eb2c70560474d3d602b8 |
| `R125.hex`  | 2899b749a190d297eb4bfdfe41b1aa2f76d96c0113990b0e4cb6fe49654c39d7 |
| `R126.hex`  | 9ea48721540370260341f200254bad50925ee591dfb60c86b8aaa298f1f6bcf9 |
| `N126.hex`  | c6d48099bfcd0fa2fed1f6cdd7ad35a80797542dc82e73d40c943d5a0c08351a |
| `R127.hex` не ставить / do not install | 5c8475c9aa544c41dd5311f182ee5c1a1e37e2158dffdb6deba75f4334d34a36 |
| `R128.hex`  | 5367b64c56d03b48994d4c1699181a7b517b41d07afdda24c11d13f0ad30a4e9 |
| `R129.hex`  | 83aaefe6c9bf9fabdcc19e62509617a0b9dabc516b5d079ad62afe3c8a491fa0 |
| `R130.hex` не ставить / do not install | fff101c8415477157b5987d8e90c6a3e9eb53eef54f7f116d3dd0c1ce7ae4883 |
| `R131.hex` не ставить / do not install | ffbdc62be9f8f7162dab79a3459643d214d8b26bb9d65572a2ab426c08078eb7 |
| `R124.hex` не ставить / do not install | d871f0e26d36f5894a9c4e8c032c2a203c6002bf7a2706aa27d428906d7dd669 |
| `DW01.hex`  | f8fa24db601fc8d4f7ef68873b4608ed820a57016aee3ded9483a75650d2b079 |
| `R133.hex`  | 4ac11008865c5c195314ac9e1bd7c9185cc66d3d140dc64ab00636b607d82666 |
| `R132.hex` не ставить / do not install | f69c143ac6bb74d5a29e045fce8c5edc01087e9acd3dd4500332cf244e7bd497 |
