# Aether HE BOOG75 2.19.4 · Universal · Windows x64

## Одна программа для R139 и R140

Выберите установщик или переносную версию. Оба варианта подходят для обеих прошивок. Обновление программы не меняет прошивку клавиатуры. Если вам нужен только конфигуратор, сборщики скачивать не нужно.

[**Установщик EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/AetherHE-BOOG75-2.19.4-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/AetherHE-BOOG75-2.19.4-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/SHA256SUMS.txt)

### Что изменилось

- После прерванной записи порогов автовосстановление остаётся на паузе даже при перезапуске. Восстановление сохраняет внешние правки файла. Неоднозначные настройки и порог для Fn блокируются.
- Полные профили переносят макросы со слоёв Fn, предупреждают о замене сохранённых порогов и учитывают текущие режимы Fine и Continuous RT. При возврате к 0,15 мм сохраняется Adaptive. После пропущенных ответов при подключении не теряются пороги других клавиш.
- Эффекты останавливаются даже при отказе диска. Сохранение можно повторить. Профиль учитывает позднюю правку яркости. При отсутствии ответа RGB окно сообщает о неполном сравнении.
- Кнопка «Отключить» отменяет отложенное подключение. Из диагностических отчётов удаляются дополнительные формы имён учётных записей и локальных путей.

### Отдельные сборщики прошивок

- [**R139** · стабильная, рекомендуемая](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/BOOG75-R139-Builder.zip)
- [**R140** · экспериментальная](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 — экспериментальная версия. Я довёл работу над ней до конца из интереса, чтобы узнать, насколько можно ускорить опрос клавиш. Сам пользоваться R140 не планирую и вам не рекомендую. Для повседневной работы и игр выбирайте R139.

Оба сборщика работают локально с оригинальным файлом V30. Они не прошивают клавиатуру. R139 и R140 отвечают одним кодом 139, поэтому Aether показывает «R139 / R140». Если вы знаете установленную версию, её можно указать вручную. Файлы HEX программа различает по SHA-256.

Перед установкой выйдите из Aether через трей. Версию 2.19.4 можно установить поверх 2.19.3. Для переносного варианта распакуйте всю папку. Нужен WebView2. Файлы Windows не подписаны. Поддерживается только BOOG75 HE с платой KG767U-GR_V10_2023.11.01 (V1.0). Неудачная прошивка может вывести клавиатуру из строя. Независимое восстановление не проверено.

[Инструкция и сравнение задержек](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.4/README.ru.md)

## One app for R139 and R140

Choose Setup or the portable ZIP. Both support either firmware. Updating Aether leaves the keyboard firmware unchanged. Skip the builders if you only need the app.

[**Setup EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/AetherHE-BOOG75-2.19.4-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/AetherHE-BOOG75-2.19.4-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/SHA256SUMS.txt)

### What's changed

- Aether pauses automatic restore after interrupted first press writes, including across restarts. Recovery preserves external edits. Ambiguous settings and unsupported Fn points are blocked.
- Full profiles carry macros used only on Fn layers, show saved point replacements and check live Fine and Continuous RT settings. Returning to 0.15 mm preserves Adaptive. Reconnecting after missed replies preserves other keys.
- Effects stop even if saving fails. You can retry the save. Newer brightness changes survive a profile switch. A missing RGB reply is shown as a partial comparison.
- You can cancel a pending reconnect with Disconnect. Diagnostic reports filter more account and path formats.

### Separate firmware builders

- [**R139** · stable, recommended](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/BOOG75-R139-Builder.zip)
- [**R140** · experimental](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.4/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 is experimental. I finished this project out of curiosity to see how far I could push the scan rate. I do not plan to use R140 myself and do not recommend it. Choose R139 for everyday use and gaming.

Both builders work offline with the original V30 file. Neither flashes the keyboard. Both firmwares report 139, so Aether shows “R139 / R140”. You can specify the installed version manually. Aether identifies HEX files by SHA-256.

Exit Aether from the tray first. You can install 2.19.4 over 2.19.3. Extract the entire portable folder. WebView2 is required. Windows binaries are unsigned. Only BOOG75 HE PCB KG767U-GR_V10_2023.11.01 (V1.0) is covered. Flashing can disable the keyboard. Independent recovery remains unverified.

[Guide and scan latency comparison](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.4/README.md)

---

# Aether HE BOOG75 2.19.3 · Universal · Windows x64

## Одна программа для R139 и R140

Выберите установщик или переносную версию. Оба варианта подходят для обеих прошивок. Обновление программы не меняет прошивку клавиатуры. Если вам нужен только конфигуратор, сборщики скачивать не нужно.

[**Установщик EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/AetherHE-BOOG75-2.19.3-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/AetherHE-BOOG75-2.19.3-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/SHA256SUMS.txt)

### Что изменилось

- Полный профиль заменяет отложенные пороги. После частичной записи программа отключает автовосстановление до вашего решения. Если общий макрос изменился, потребуется повторный просмотр профиля.
- Первый порог 0,15 мм сохраняется без округления. Окно показывает восстановленные значения и предупреждает о неполном сравнении, если пороги недоступны.
- Повреждённый points.json можно сохранить в архиве перед восстановлением. При ошибке диска локальное сохранение порогов можно повторить без отправки команд клавиатуре. Исправлено повторное сохранение яркости.
- Ручное отключение отменяет поздние запросы, останавливает макросы и сбор одиночных нажатий. Диагностический экспорт скрывает дополнительные формы путей и явно указанные имена пользователей.

### Отдельные сборщики прошивок

- [**R139** · стабильная, рекомендуемая](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/BOOG75-R139-Builder.zip)
- [**R140** · экспериментальная](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 — экспериментальная версия. Я довёл работу над ней до конца из интереса, чтобы узнать, насколько можно ускорить опрос клавиш. Сам пользоваться R140 не планирую и вам не рекомендую. Для повседневной работы и игр выбирайте R139.

Оба сборщика работают локально с оригинальным файлом V30. Они не прошивают клавиатуру. R139 и R140 отвечают одним кодом 139, поэтому Aether показывает «R139 / R140». Если вы знаете установленную версию, её можно указать вручную. Файлы HEX программа различает по SHA-256.

Перед установкой выйдите из Aether через трей. Версию 2.19.3 можно установить поверх 2.19.2. Для переносного варианта распакуйте всю папку. Нужен WebView2. Файлы Windows не подписаны. Поддерживается только BOOG75 HE с платой KG767U-GR_V10_2023.11.01 (V1.0). Неудачная прошивка может вывести клавиатуру из строя. Независимое восстановление не проверено.

[Инструкция и сравнение задержек](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.3/README.ru.md)

## One app for R139 and R140

Choose Setup or the portable ZIP. Both support either firmware. Updating Aether leaves the keyboard firmware unchanged. Skip the builders if you only need the app.

[**Setup EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/AetherHE-BOOG75-2.19.3-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/AetherHE-BOOG75-2.19.3-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/SHA256SUMS.txt)

### What's changed

- Full profiles replace pending first press settings. A partial write suspends automatic restore until you decide how to proceed. Review the profile again if a shared macro changes.
- The 0.15 mm first press point round-trips without rounding. Restored values appear automatically. A partial comparison is flagged when first press points are unavailable.
- Archive a damaged points.json before local recovery. Retry saving confirmed first press settings without sending more commands to the keyboard. Retrying the same brightness now updates the file.
- Disconnect cancels late requests, stops macros and pauses isolated key logging. Diagnostic exports filter additional path formats and explicitly labelled usernames.

### Separate firmware builders

- [**R139** · stable, recommended](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/BOOG75-R139-Builder.zip)
- [**R140** · experimental](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.3/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 is experimental. I finished this project out of curiosity to see how far I could push the scan rate. I do not plan to use R140 myself and do not recommend it. Choose R139 for everyday use and gaming.

Both builders work offline with the original V30 file. Neither flashes the keyboard. Both firmwares report 139, so Aether shows “R139 / R140”. You can specify the installed version manually. Aether identifies HEX files by SHA-256.

Exit Aether from the tray first. You can install 2.19.3 over 2.19.2. Extract the entire portable folder. WebView2 is required. Windows binaries are unsigned. Only BOOG75 HE PCB KG767U-GR_V10_2023.11.01 (V1.0) is covered. Flashing can disable the keyboard. Independent recovery remains unverified.

[Guide and scan latency comparison](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.3/README.md)

---

# Aether HE BOOG75 2.19.2 · Universal · Windows x64

## Одна программа для R139 и R140

Выберите установщик или переносную версию. Оба варианта подходят для обеих прошивок. Обновление программы не меняет прошивку клавиатуры. Если вам нужен только конфигуратор, сборщики скачивать не нужно.

[**Установщик EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/AetherHE-BOOG75-2.19.2-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/AetherHE-BOOG75-2.19.2-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/SHA256SUMS.txt)

### Что изменилось

- В «Основе» и «Эффектах» кнопка сброса возвращает заводские цвета.
- Отложенное восстановление сохраняет новые ручные правки. Исправлены чтение первого порога, проверка настроек и подтверждение полного профиля при изменении макросов.
- Ручное отключение останавливает опрос глубины и отменяет повторное подключение после обновления. При частичной записи и ошибках сохранения программа предупреждает пользователя.
- Без ответа клавиатуры версия прошивки остаётся неизвестной. Исправлены зависание статуса чтения, обработка потери фокуса при замере и ввод десятичной запятой.
- Из диагностического экспорта убраны локальные пути. Усилена изоляция автономных тестов Windows.

### Отдельные сборщики прошивок

- [**R139** · стабильная, рекомендуемая](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/BOOG75-R139-Builder.zip)
- [**R140** · экспериментальная](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 — экспериментальная версия. Я довёл работу над ней до конца из интереса, чтобы узнать, насколько можно ускорить опрос клавиш. Сам пользоваться R140 не планирую и вам не рекомендую. Для повседневной работы и игр выбирайте R139.

Оба сборщика работают локально с оригинальным файлом V30. Они не прошивают клавиатуру. R139 и R140 отвечают одним кодом 139, поэтому Aether показывает «R139 / R140». Если вы знаете установленную версию, её можно указать вручную. Файлы HEX программа различает по SHA-256.

Перед установкой выйдите из Aether через трей. Версию 2.19.2 можно установить поверх 2.19.1. Для переносного варианта распакуйте всю папку. Нужен WebView2. Файлы Windows не подписаны. Поддерживается только BOOG75 HE с платой KG767U-GR_V10_2023.11.01 (V1.0). Неудачная прошивка может вывести клавиатуру из строя. Независимое восстановление не проверено.

[Инструкция и сравнение задержек](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.2/README.ru.md)

## One app for R139 and R140

Choose Setup or the portable ZIP. Both support either firmware. Updating Aether leaves the keyboard firmware unchanged. Skip the builders if you only need the app.

[**Setup EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/AetherHE-BOOG75-2.19.2-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/AetherHE-BOOG75-2.19.2-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/SHA256SUMS.txt)

### What's changed

- Reset restores factory colours in the base lighting and effects controls.
- Pending restores preserve newer manual edits. Fixed first-threshold reads, validation of saved settings and full-profile confirmation when macros change.
- Disconnect stops depth polling and cancels pending reconnection after an update. Aether warns about partial writes and failures to save settings.
- Firmware stays unknown when the keyboard does not respond. Fixed stuck read status, focus loss during measurement and decimal comma input.
- Diagnostic exports omit local paths. Offline tests now isolate additional Windows APIs.

### Separate firmware builders

- [**R139** · stable, recommended](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/BOOG75-R139-Builder.zip)
- [**R140** · experimental](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.2/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 is experimental. I finished this project out of curiosity to see how far I could push the scan rate. I do not plan to use R140 myself and do not recommend it. Choose R139 for everyday use and gaming.

Both builders work offline with the original V30 file. Neither flashes the keyboard. Both firmwares report 139, so Aether shows “R139 / R140”. You can specify the installed version manually. Aether identifies HEX files by SHA-256.

Exit Aether from the tray first. You can install 2.19.2 over 2.19.1. Extract the entire portable folder. WebView2 is required. Windows binaries are unsigned. Only BOOG75 HE PCB KG767U-GR_V10_2023.11.01 (V1.0) is covered. Flashing can disable the keyboard. Independent recovery remains unverified.

[Guide and scan latency comparison](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.2/README.md)

---

# Aether HE BOOG75 2.19.1 · Universal · Windows x64

## Одна программа для R139 и R140

Выберите установщик или переносную версию. Оба варианта подходят для обеих прошивок. Обновление программы не меняет прошивку клавиатуры. Если вам нужен только конфигуратор, сборщики скачивать не нужно.

[**Установщик EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/AetherHE-BOOG75-2.19.1-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/AetherHE-BOOG75-2.19.1-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/SHA256SUMS.txt)

### Отдельные сборщики прошивок

- [**R139** · стабильная, рекомендуемая](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/BOOG75-R139-Builder.zip)
- [**R140** · экспериментальная](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 — экспериментальная версия. Я довёл работу над ней до конца из интереса, чтобы узнать, насколько можно ускорить опрос клавиш. Сам пользоваться R140 не планирую и вам не рекомендую. Для повседневной работы и игр выбирайте R139.

Оба сборщика работают локально с оригинальным файлом V30. Они не прошивают клавиатуру. R139 и R140 отвечают одним кодом 139, поэтому Aether показывает «R139 / R140». Если вы знаете установленную версию, её можно указать вручную. Файлы HEX программа различает по SHA-256.

Перед установкой выйдите из Aether через трей. Версия 2.19.1 заменяет оба выпуска 2.19.0. Для переносного варианта распакуйте всю папку. Нужен WebView2. Файлы Windows не подписаны. Поддерживается только BOOG75 HE с платой KG767U-GR_V10_2023.11.01 (V1.0). Неудачная прошивка может вывести клавиатуру из строя. Независимое восстановление не проверено.

[Инструкция и сравнение задержек](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.1/README.ru.md)

## One app for R139 and R140

Choose Setup or the portable ZIP. Both support either firmware. Updating Aether leaves the keyboard firmware unchanged. Skip the builders if you only need the app.

[**Setup EXE**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/AetherHE-BOOG75-2.19.1-Universal-Setup-RU-EN.exe) · [**Portable ZIP**](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/AetherHE-BOOG75-2.19.1-Universal-Portable.zip) · [SHA-256](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/SHA256SUMS.txt)

### Separate firmware builders

- [**R139** · stable, recommended](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/BOOG75-R139-Builder.zip)
- [**R140** · experimental](https://github.com/Stasik-vibekodok/aether-boog75/releases/download/v2.19.1/BOOG75-R140-Builder.zip)

> [!WARNING]
> R140 is experimental. I finished this project out of curiosity to see how far I could push the scan rate. I do not plan to use R140 myself and do not recommend it. Choose R139 for everyday use and gaming.

Both builders work offline with the original V30 file. Neither flashes the keyboard. Both firmwares report 139, so Aether shows “R139 / R140”. You can specify the installed version manually. Aether identifies HEX files by SHA-256.

Exit Aether from the tray first. This release replaces both 2.19.0 editions. Extract the entire portable folder. WebView2 is required. Windows binaries are unsigned. Only BOOG75 HE PCB KG767U-GR_V10_2023.11.01 (V1.0) is covered. Flashing can disable the keyboard. Independent recovery remains unverified.

[Guide and scan latency comparison](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.1/README.md)

# Aether HE BOOG75 · R140-Experimental · 2.19.0-r140.1

> [!WARNING]
> R140 — экспериментальная версия. Я довёл работу над ней до конца из интереса, чтобы узнать, насколько можно ускорить опрос клавиш. Сам пользоваться R140 не планирую и вам не рекомендую. Для повседневной работы и игр выбирайте R139.
>
> R140 is experimental. I finished this project out of curiosity to see how far I could push the scan rate. I do not plan to use R140 myself and do not recommend it. Choose R139 for everyday use and gaming.

[Стабильная версия R139 / Stable R139](https://github.com/Stasik-vibekodok/aether-boog75/releases/tag/v2.19.0)

### Windows x64 · R140

- **AetherHE-BOOG75-2.19.0-R140-Experimental-Setup-RU-EN.exe** — установщик на русском и английском / bilingual installer.
- **AetherHE-BOOG75-2.19.0-R140-Experimental-Portable.zip** — переносная версия. Распакуйте всю папку / extract the entire folder.
- **BOOG75-R140-Builder.zip** — отдельный сборщик прошивки из оригинального файла V30 / optional offline builder requiring the original V30 file.
- **SHA256SUMS.txt** — контрольные суммы / file checksums.

[Инструкция](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.0-r140.1/README.ru.md) · [English guide](https://github.com/Stasik-vibekodok/aether-boog75/blob/v2.19.0-r140.1/README.md)

### Что изменилось с 2.18.2

- Для пяти режимов Advanced Keys доступны 80 клавиш, кроме Fn. Аппаратные ограничения на число назначений сохраняются.
- В калибровке появилась та же схема клавиатуры, что и в быстрых настройках. На ней видны сохранённые и новые замеры.
- На вкладке глубины исправлено смещение результата при переносе русской подсказки на вторую строку.

Перед установкой закройте Aether через трей. Обе версии используют одну папку установки и общие настройки. Нужен WebView2. Файлы Windows без цифровой подписи. Установщик обновляет только программу. Прошивка в комплект не входит. Поддерживается BOOG75 HE с платой KG767U-GR_V10_2023.11.01 (V1.0). Ошибка при прошивке может вывести клавиатуру из строя. Независимое восстановление не проверено.

### Changes since 2.18.2

All five Advanced Keys modes support every key except Fn, within existing slot limits. Calibration uses the Quick settings keyboard and marks saved and pending measurements. The depth result stays in place when Russian hints wrap.

Exit Aether from the tray before installing. Both editions share the installation directory and settings. WebView2 is required. Windows packages are unsigned. Setup only updates the app. Firmware is not included. Only BOOG75 HE PCB KG767U-GR_V10_2023.11.01 (V1.0) is covered. Flashing can disable the keyboard. Independent recovery remains unverified.

### R140

На плате измерена диагностическая D22. Финальная R140 без счётчиков проверена на модели. Для калибровки устройство сообщает версию 139. По этому ответу отличить R140 от R139 нельзя.

Hardware measurements cover diagnostic D22. Final R140 without counters was tested in simulation. Both versions report 139 for calibration and cannot be distinguished by that response.

### Сравнение задержки опроса

| Версия | Условия | Частота MCU1 | Средний цикл | Ожидание опроса, оценка |
|---|---|---:|---:| ---: |
| [Meletrix V0030](https://meletrix.com/pages/firmwares) · стенд V30-D1 | Покой, 90 с | 727,02 Гц | 1,375 мс | 0,688 мс |
| R139 | Aether закрыт, 60 с | 502,75 Гц | 1,989 мс | 0,995 мс |
| R140-D22 | Игра, 90 с | 855,10 Гц | 1,169 мс | 0,585 мс |

При равномерном сканировании и случайном моменте нажатия ожидание следующего опроса в среднем равно половине цикла. По этой оценке R140-D22 выигрывает около **0,103 мс у V30-D1** и **0,410 мс у R139**. R139 уступает V30-D1 примерно 0,307 мс. Условия тестов различались. Полная задержка от движения клавиши до реакции игры не измерялась.

### Scan latency comparison

| Version | Conditions | MCU1 scan rate | Mean scan period | Estimated wait for scan |
|---|---|---:|---:| ---: |
| [Meletrix V0030](https://meletrix.com/pages/firmwares) · V30-D1 test build | Idle, 90 s | 727.02 Hz | 1.375 ms | 0.688 ms |
| R139 | Aether closed, 60 s | 502.75 Hz | 1.989 ms | 0.995 ms |
| R140-D22 | In game, 90 s | 855.10 Hz | 1.169 ms | 0.585 ms |

With regular scans and random press timing, the average wait is half a scan. On that estimate R140-D22 saves **0.103 ms vs V30-D1** and **0.410 ms vs R139**. R139 takes about 0.307 ms longer than V30-D1. Test conditions differed. End-to-end input latency was not measured.

# Aether HE BOOG75 2.18.2

Windows Setup offers a language and destination folder. Desktop and Start menu shortcuts use an explicit Æ icon. The tray loads the packaged ICO directly.

При установке можно выбрать язык и папку. Для ярлыков и трея используется фирменный значок Æ.

# BOOG75 2.18.1

R139 file verification, firmware selection and per-key travel calibration. See the release notes for compatibility and risks.

Проверка файла R139, выбор прошивки и калибровка хода отдельных клавиш. Совместимость и риски описаны в примечаниях к версии.

# BOOG75 2.17.0

Unofficial Windows build. New Æ icon and updated Russian messages. See README for hardware support, firmware risks and limitations.
Неофициальная сборка Windows. Обновлены значок Æ и русские сообщения. Совместимость, риски прошивки и ограничения приведены в README.
