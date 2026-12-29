[English](CHANGES.md)

# Что и где менять

> Один конфигуратор в `app/`. Сборщики прошивок [R139](../firmware/build139.py) · [R140](../firmware/build140.py)

Пути от `app/`. Для UI начало пути `ui/runtime_src/`, компонент означает `src/components/boog75-ИМЯ.jsx`. Сокращения Python и тестов означают `boog75_ИМЯ.py` и `tests/test_boog75_ИМЯ.py`. См. [сборку](../DEVELOPMENT.ru.md) и [уровни проверки](TESTING.ru.md).

| Задача | Начало | Зависимости | Тесты и риск |
| --- | --- | --- | --- |
| Выбор клавиш Advanced Keys | socd.ELIGIBLE, dks.TARGETS | codes.FN, bindings, web | advanced_targets · исключить Fn и сохранить Remap |
| Сборка UI и шрифты | build_runtime.py, compile.cjs, head_inner.html | fonts/, vendor/, ../layouts/boog75.json | ui_build · проверить сборку с нуля и отсутствие внешних ресурсов |
| Страница | src/app.jsx → Boog75Preview, tab, setTab | src/components/, build_runtime.py, web | preview · сброс старых подтверждений |
| Стиль | head_inner.html, src/app.jsx | vendor/theme.jsx, board | preview · обрезка при 1000×650, оба языка |
| Новый эффект | shows, light (Python + JSX) | добавить имя, период, значения, предпросмотр и переводы | shows, light · 81 цвет, стык цикла |
| Существующий эффект | light.render, shows, stock | Prefs, LayerArt, screen | from_base, press_light · сохранить ID и частоту |
| Настройка ПК | web, служба настройки, src/app.jsx | profile_pc, начальные значения и проверка | whole_profile · старый и повреждённый JSON |
| Rapid Trigger | distances, points, fine, crt | web.apply, apv1_codec.py, drivers/boog75.py | trigger_modes, rt_toggle, points · разделить RAM и постоянную запись |
| Макросы | macros (Python + JSX) | keys, bindings, codes, profile_pc | macros · дубли меток и случайный запуск |
| Калибровка | calibration, web.calibration, src/app.jsx, board | points, apv1_codec.py | calibration · старые отсчёты, переподключение, чужая версия |
| Перевод | src/app.jsx → BOOG75_RU, boog75Status | tx компонента, tray, BOOG75-INSTALLER.iss | сверить RU/EN, динамические ошибки и запасной текст |
| Автозапуск Windows | tray, web.light_autostart | tests/conftest.py, offline_autostart | isolation, light, frozen · не трогать реестр пользователя |
| Иконка | ui/assets/logo.ico, ui/assets/logo.png | tray, web, BUILD-BOOG75-EXE.bat, BOOG75-INSTALLER.iss | frozen + самотест EXE · ярлыки и трей |
| Распознавание прошивки | firmware (Python + JSX), update | ../docs/SAFETY.md, tests/test_boog75_update.py, web, drivers/boog75.py | update, safety · при неизвестном файле остановиться даже при простом предупреждении, функции подтверждать отдельно |
| Установщик | BOOG75-INSTALLER.iss | BUILD-BOOG75-INSTALLER.bat, описание версии | компиляция · сохранить AppId, пути и настройки |
| Fn, Remap | remap, layers, codes | web.layers_write, drivers/boog75.py | layers, remap · неопределённость при потере ответа |
| Полный профиль | profiles, full_profiles, profile_pc | bindings, web.apply_full_profile | whole_profile, resync · частичное применение и откат |
| Ответ 139 и ручной выбор | firmware.Firmware.heard, boog75-firmware.jsx | web._heard, firmware.json | update · проверка файла не подтверждает установку |
