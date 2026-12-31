[English](CHANGES.md)

# Что и где менять

> Один конфигуратор в `app/`. Сборщики прошивок [R139](../firmware/build139.py) · [R140](../firmware/build140.py)

Пути от `app/`. Для UI начало пути `ui/runtime_src/`, компонент означает `src/components/boog75-ИМЯ.jsx`. Сокращения Python и тестов означают `boog75_ИМЯ.py` и `tests/test_boog75_ИМЯ.py`. См. [сборку](../DEVELOPMENT.ru.md) и [уровни проверки](TESTING.ru.md).

| Задача | Начало | Зависимости | Тесты и риск |
| --- | --- | --- | --- |
| Повторный аудит 2.19.3 | points, web, profile_pc, firmware, light, usb | app.jsx, boog75-light.jsx, boog75-firmware.jsx | audit_2193, update_retry · перезапуск, макросы Fn, гонки и неполное сравнение |
| Выбор клавиш Advanced Keys | socd.ELIGIBLE, dks.TARGETS | codes.FN, bindings, web | advanced_targets · исключить Fn и сохранить Remap |
| Сборка UI и шрифты | build_runtime.py, compile.cjs, head_inner.html | fonts/, vendor/, ../layouts/boog75.json | ui_build · проверить сборку с нуля и отсутствие внешних ресурсов |
| Страница | src/app.jsx → Boog75Preview, tab, setTab | src/components/, build_runtime.py, web | preview · сброс старых подтверждений |
| Стиль | head_inner.html, src/app.jsx | vendor/theme.jsx, board | preview · обрезка при 1000×650, оба языка |
| Новый эффект | shows, light (Python + JSX) | добавить имя, период, значения, предпросмотр и переводы | shows, light · 81 цвет, стык цикла |
| Существующий эффект | light.render, shows, stock | Prefs, LayerArt, screen | from_base, press_light · сохранить ID и частоту |
| Настройка ПК | web, служба настройки, src/app.jsx | profile_pc, начальные значения и проверка | whole_profile · старый и повреждённый JSON |
| Повтор после обновления | app.jsx, Boog75Preview | update.state, update.times, call | update_retry · устаревший таймер и штатное подключение |
| Пауза чтения глубины | app.jsx, boog75-depth.jsx | web.disconnect, light.step_aside, light.come_back | depth_disconnect · оба экрана и отложенное нажатие |
| Сброс цвета слоя | light.default_paint, LightService.status | boog75-light.jsx, Prefs | restore_safety · проверить отложенное сохранение и цвет от основы на обоих языках |
| Локальные копии и метка версии | distances, firmware, web | retry_local_save, app.jsx, boog75-firmware.jsx | audit_08_10 · отказ диска и отсутствие номера |
| Глубина, ввод порогов и отчёты | app.jsx, boog75-depth.jsx | drivers/boog75.raw_mm, usb.shareable, web | audit_11_13 · потеря ответа, запятая и пути |
| Rapid Trigger | distances, points, fine, crt | web.apply, apv1_codec.py, drivers/boog75.py | trigger_modes, rt_toggle, points, apply_outcome · разделить RAM и постоянную запись |
| Макросы | macros (Python + JSX) | keys, bindings, codes, profile_pc | macros · дубли меток и случайный запуск |
| Калибровка | calibration, web.calibration, src/app.jsx, board | points, apv1_codec.py | calibration, audit_08_10 · старые отсчёты, переподключение, чужая версия |
| Перевод | src/app.jsx → BOOG75_RU, boog75Status | tx компонента, tray, BOOG75-INSTALLER.iss | сверить RU/EN, динамические ошибки и запасной текст |
| Адаптеры Windows в тестах | tests/conftest.py до сбора тестов | tests/test_boog75_isolation.py | update, language, light · только искусственные данные |
| Автозапуск Windows | tray, web.light_autostart | tests/conftest.py, offline_autostart | isolation, light, frozen · не трогать реестр пользователя |
| Иконка | ui/assets/logo.ico, ui/assets/logo.png | tray, web, BUILD-BOOG75-EXE.bat, BOOG75-INSTALLER.iss | frozen + самотест EXE · ярлыки и трей |
| Распознавание прошивки | firmware (Python + JSX), update | ../docs/SAFETY.md, tests/test_boog75_update.py, web, drivers/boog75.py | update, safety · при неизвестном файле остановиться даже при простом предупреждении, функции подтверждать отдельно |
| Установщик | BOOG75-INSTALLER.iss | BUILD-BOOG75-INSTALLER.bat, описание версии | компиляция · сохранить AppId, пути и настройки |
| Fn, Remap | remap, layers, codes | web.layers_write, drivers/boog75.py | layers, remap · неопределённость при потере ответа |
| Полный профиль | profiles, full_profiles, profile_pc | bindings, macros.plan, web.apply_full_profile | whole_profile, profile_confirmation, resync · частичное применение и откат |
| Ответ 139 и ручной выбор | firmware.Firmware.heard, boog75-firmware.jsx | web._heard, firmware.json | update · проверка файла не подтверждает установку |
| Восстановление и ручное отключение | points, profile_pc, web, macros, lonely, light | app.jsx, boog75-firmware.jsx, firmware, usb | test_boog75_recheck.py · D01–D12 |
