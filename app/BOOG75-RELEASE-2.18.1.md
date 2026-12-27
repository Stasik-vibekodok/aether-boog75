## Aether HE for BOOG75 HE · 2.18.1

[English guide](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.18.1/README.md) · [Инструкция на русском](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.18.1/README.ru.md)

### Windows x64
- **AetherHE-BOOG75-2.18.1-Setup.exe** installs for the current user.
- **AetherHE-BOOG75-2.18.1.zip** is portable. Extract the whole folder. Keep the EXE and _internal together.
- **BOOG75-R139-Builder.zip** builds MCU1 R139 offline from your own official V30 HEX. Requires Python 3.9+. No firmware image or flasher included.
- **SHA256SUMS.txt** covers these three downloads. Windows binaries are unsigned. WebView2 Runtime is required.

### Changes
Settings → Calibration estimates travel from two full presses per key. Save locally, optionally restore on reconnect, or reset to the original values. The firmware picker and file verification now recognize R139. Calibration requires an actual R139 response.

### Firmware compatibility
Only for the matching 81-key BOOG75 HE board (36B5:2F8F, original MCU1 V30, protocol V11, MCU2 V18). Read the guide first. The model shows about 0.012 ms extra per scan. End-to-end latency was not measured. False activations at 0.1 mm remain possible. A failed update may leave the keyboard unusable. Independent recovery is unverified.

### Что изменилось
В «Настройки → Калибровка» можно измерить ход клавиш, сохранить результат на ПК, включить восстановление при подключении или вернуть исходные значения. Исправлены выбор R139 и распознавание файла по SHA-256. Для калибровки нужна установленная R139.

Прошивка не устанавливается вместе с программой. Сборщик R139 требует оригинальный MCU1 V30. Совместимость с другими платами не подтверждена. При неудачном обновлении клавиатура может перестать работать, независимое восстановление не проверено.


### Windows x64 · файлы и совместимость
Установщик Setup.exe работает для текущего пользователя. Распакуйте переносимый ZIP целиком вместе с _internal. Для сборщика нужен Python 3.9 или новее и оригинальный HEX V30. Образ и обновлятор не входят в комплект. SHA256SUMS.txt охватывает три загрузки. Сборки Windows без подписи, требуется WebView2 Runtime.

Только для соответствующей BOOG75 HE на 81 клавишу (36B5:2F8F, исходно MCU1 V30, протокол V11, MCU2 V18). Сначала прочитайте инструкцию. На модели прибавка около 0,012 мс на сканирование, полную задержку не измеряли. При 0,1 мм возможны ложные срабатывания.
