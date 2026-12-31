[English](ARCHITECTURE.md)

# От окна до клавиши

> Один конфигуратор в `app/`. Сборщики прошивок [R139](../firmware/build139.py) · [R140](../firmware/build140.py)

[Разработка](../DEVELOPMENT.ru.md) · [Плата](HARDWARE.ru.md) · [Карта изменений](CHANGES.ru.md)

`Points` перед ручной записью или записью порогов профиля создаёт `points.json.pending` и сбрасывает его на диск. Отметка остаётся до замены локальной копии. После прерывания она запрещает фоновую запись при старте. Просмотр профиля учитывает и текущие флаги Fine и CRT, и отдельную сохранённую цель. `Prefs.update` проверяет исходные настройки подсветки под блокировкой перед записью.

```text
/
├─ app/
│  ├─ boog75_web.py                 Windows / Boog75Api
│  ├─ boog75_*.py, apv1_codec.py    services / codecs
│  ├─ drivers/ + data/              HID / board registry
│  ├─ ui/
│  │  ├─ assets/ + layouts/         PNG, ICO / key maps
│  │  ├─ runtime_src/
│  │  │  ├─ src/components/         JSX
│  │  │  ├─ workspaces/ + vendor/   shared UI / React, Babel, Tailwind
│  │  │  ├─ fonts/                  WOFF2
│  │  │  └─ build/                  generated JS
│  │  └─ index_runtime.html         WebView2
│  ├─ tools/ + tests/fixtures/      utilities / test data
│  └─ BUILD-*.bat + *.iss           PyInstaller / Inno Setup
├─ docs/                            EN + RU
└─ firmware/                        R139 and R140 patch builders
```

## Запуск и время жизни

```mermaid
flowchart TD
  M[boog75_web.main] -->|self-test| T[Package checks and return]
  M -->|normal| I[SingleInstance and OnePerPc]
  I --> A[Boog75Api]
  A --> W[WebView2 + React]
  A --> U[Updates]
  U --> B[LightService / Points / Lonely / Macros]
  W <-->|pywebview| A
  A --> D[Boog75Driver]
  B --> D
  D --> H[AulaDevice / hidapi]
  H --> K[MCU1]
```

1. Обычный запуск включает ротацию журнала, затем проверяет окно через `single_instance.py` и сеансы Windows через `boog75_once.py`. `boards.py` читает реестр из `data/board_registry.json`. `drivers/__init__.py` выбирает драйвер с общей основой в `base.py`.
2. API создаёт службы, загружает `ui/layouts/boog75.json` и подписи из `boog75-vk.json` и `boog75_codes.py`. Фрагмент локальной страницы `#boog75-preview` в приложении выбирает **рабочее** представление BOOG75. `boog75_sight.py` следит за видимостью. `boog75_tray.py` ведёт автозапуск, скрытие, возврат и выход. После изменений обновляйте кэш меню.
3. Обработчик WebView запускает трей и наблюдение за обновлением до подсветки, Points, диагностики одиночных нажатий и прослушивания макросов. Это фоновые службы приложения. Закрытие окна может оставить их активными. Выход останавливает службы, возвращает свет, закрывает соединение и освобождает блокировки экземпляра.

## Один запрос чтения

```mermaid
sequenceDiagram
  participant UI as Boog75Preview
  participant API as Boog75Api
  participant D as Boog75Driver
  participant K as HID
  UI->>API: window.pywebview.api.read()
  API->>D: connect()
  alt Updates blocks access
    D-->>API: reason
  else allowed
    D->>K: match interface and open
    D->>K: validated requests
    K-->>D: reports
    D-->>API: decoded state
  end
  API-->>UI: result or error
```

В `src/app.jsx` проследите `pywebviewready`, `invoke` и `call`. При старте авточтение допускает до трёх попыток в течение 15 с. Ручное действие отменяет повторы. До сообщения об успехе обработайте отклонённый Promise и отрицательный результат. `disconnect` освобождает подсветку и приостанавливает Points. Физическое переподключение обрабатывается отдельно. `boog75_update.py` следит за Plug and Play, блокирует доступ при подготовке и наличии загрузчика, вызывает `_keyboard_away` / `_keyboard_updated`. Перед выборочным восстановлением заново проверьте прошивку и сравните снимки.

При исчезновении устройства _keyboard_away сообщает об этом свету и закрывает старый дескриптор под обеими блокировками. После обновления _keyboard_updated отмечает сброс слоёв. При повторном read драйвер читает read_make_break, затем API сверяет журнал Bindings и вызывает come_back у света. safety_status сообщает локальное состояние без USB.

## Указатель модулей

Имена Python ниже раскрываются в `app/boog75_NAME.py`, JSX в `app/ui/runtime_src/src/components/boog75-NAME.jsx`, если путь не указан.

| API / JSX | Python | Ответственность |
|---|---|---|
| read, apply / presets | distances, drivers/boog75.py | При ошибке apply передаёт в окно результат записи порогов в поле outcome. Сверка заданных Press/Release с реальной таблицей. |
| points_read, снимок, предпросмотр профиля | Points.read | Чтение RAM без APV1 SET. Отложенное восстановление остаётся на следующий разрешённый опрос. |
| points_set, fine_set, crt_set / fine, crt | points, app/apv1_codec.py | Кодирование первого нажатия, адаптивных зон, нижней мёртвой зоны и Continuous RT. Автовозврат разрешённых параметров RAM при включённой опции. |
| retry_local_save | distances, firmware | Повтор сохранения из памяти. Флаги unsaved доступны через safety_status. Обмена с клавиатурой нет. |
| calibration | calibration | Этапы замера, промежуточные диапазоны и возврат через опрос Points. |
| remap_keys, layers_write / remap | codes, layers | Каталог действий, основная карта и история записи Fn. |
| bindings_apply | bindings, dks, extra, socd | Управляемые слоты и журнал, действия по глубине, Mod Tap / Toggle, пары противоположных клавиш. |
| macros_put / macros | macros, keys | Метки F14–F24, наблюдение Raw Input и воспроизведение через Windows SendInput. |
| preview_full_profile, apply_full_profile | profiles, full_profiles, profile_pc, macros | Локальные наборы и импорт/экспорт. Полный профиль проверяет данные ПК, показывает разницу, требует токен и подтверждение, фиксирует этапы для восстановления. |
| read / Boog75Preview | app.jsx | Повтор чтения относится к одному обновлению. Ручная команда, новое обновление или размонтирование компонента отменяет таймер. |
| key_depth, disconnect / Boog75Depth, Boog75Live | web, light | Оба экрана прекращают опрос. LightService блокирует поздние запросы и чтение при нажатии до успешного read. |
| light_set, light_frame / light, depth, areas | light, shows, stock, screen | Сеанс и смешивание, расчёт кадров, имитация штатных режимов, отдельный захват Desktop Duplication. Предпросмотр получает подтверждённые кадры или пример. |
| usb_trace_report, diagnostic_snapshot | web, usb.shareable | Вложенные данные очищаются в отдельной копии. Путь к файлу передаётся окну отдельно в usb_path. |
| safety_status, update_prepare / firmware | firmware, update, usb | Опознание файла, снимки, присутствие USB и диагностика отчётов. |
| typing_add, lonely_status / lonely | typing, lonely | Сводные счётчики и опциональные события одиночных нажатий. |

`boog75-board.jsx` рисует раскладку BOOG75. Проверьте выбранную ветку в `app.jsx` до правок общих `keyboard.jsx`, `desktop.jsx`, `sections.jsx`, `wizard.jsx`, `board-submit.jsx`, общих компонентов и workspaces. `build_runtime.py` задаёт порядок скриптов, `compile.cjs` преобразует JSX. Данные раскладки встраиваются для предпросмотра и отдельно загружаются Python.

Унаследованные `boot.py`, `version.py`, `device_state.py`, `protocol*.py`, прочие драйверы и `data/boards.json` относятся к диагностике, метаданным, состоянию и протоколам исходного проекта. Перед удалением общего кода проверьте импорты. `tools/validate_keymap.py` входит в сборку. Диагностические утилиты могут обращаться к устройству.


Компонент boog75-backdrop.jsx ограничивает частоту анимации фона окна. boog75-areas.jsx связывает области экрана с клавишами.

## Утилиты и тестовые данные

В app/tools сценарий run_boog75_offline_tests.py запускает автономный набор. boog75_analyze_trace.py разбирает сохранённый обмен, boog75_language.py изучает переключение языка Windows. Семейство boog75_log, boog75_curve, boog75_noise, boog75_slow и boog75_all предназначено для измерений и исключено из автономного маршрута. В app/tests находятся conftest.py, проверки функций и наборы v* для регрессий прежних версий. В fixtures лежат примеры для чтения, RGB, DKS и пар клавиш. Для новых тестов создавайте искусственные данные.

## Состояние первого нажатия

Points.live отражает состояние устройства, saved содержит данные для локального файла, unsaved отмечает сбой сохранения. После фонового восстановления safety_status передаёт номер ревизии без опроса устройства. Окно сохраняет список доступных клавиш последнего чтения. Предпросмотр учитывает цель автовосстановления и используемые локальные макросы. Номер запроса защищает ручное отключение от запоздалых ответов.
