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
