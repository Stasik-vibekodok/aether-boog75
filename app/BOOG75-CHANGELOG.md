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
