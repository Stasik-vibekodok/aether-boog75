[English](DEVELOPMENT.md)

# Разработка на Windows · 2.18.2

Перед запуском прочитайте [правила безопасности](docs/SAFETY.ru.md). Блоки PowerShell ниже собирают файлы и проверяют их автономно. При любой ошибке остановитесь. Используйте новую папку, поскольку PyInstaller заменяет результат.

## 1. Окружение

Нужна Windows x64. Установите Git for Windows, 64-разрядный Python 3.12 с загрузчиком py и Node.js 20 в PATH. Откройте PowerShell заново. Для окна программы нужен Edge WebView2 Runtime. Для Setup установите Inno Setup 7 в стандартную папку. Можно распаковать ZIP исходников с GitHub. Тогда откройте PowerShell в папке с app и пропустите первые две строки.

```powershell
git clone https://github.com/Stasik-vibekodok/aether-boog75.git public-docs
Set-Location public-docs
py -3.12 --version
node --version
```

Остальные блоки выполняются из корня репозитория. Установка npm-пакетов и активация venv не нужны. Переменная `BOOG75_PACKAGE_ONLY` должна отсутствовать. Если UI не менялся, переходите к шагу 3.

## 2. Правка и сборка UI

Начните в `app/ui/runtime_src/src/app.jsx` с `Boog75Preview`. См. [карту изменений](docs/CHANGES.ru.md). Правьте JSX и стили `head_inner.html`. Проверьте встроенные переводы и BOOG75_RU. Новый компонент должен экспортировать то, что использует представление. Для визуальной проверки без нативного моста откройте в обычном браузере `app/ui/index_runtime.html#boog75-preview` (допишите фрагмент в адресной строке). Не запускайте для предпросмотра настольную оболочку.

**Особенность публичного клона.** Сборщик ожидает отсутствующий манифест старого index.html и шесть отдельных шрифтов. Текущий заголовок использует шесть имён в порядке FONT_FILES. Возьмите шрифты из опубликованного runtime до правки сгенерированных файлов. Блок подставляет пустой старый манифест и встроенные шрифты в памяти, затем запускает исходный компилятор. Сохраняйте порядок шрифтов. Если runtime отсутствует или список изменился, остановитесь и сравните со свежим клоном.

```powershell
$env:PYTHONUTF8 = '1'
@'
from pathlib import Path
import re, sys
sys.path.insert(0, 'app/ui/runtime_src')
import build_runtime as b
head = Path(b.OUT).read_text(encoding='utf8').split('</head>')[0]
fonts = re.findall(r'url\("(data:font/woff2;base64,[^"]+)"\)', head)
assert len(fonts) == len(b.FONT_FILES) == 6
def embed(source):
    for key, uri in zip(b.FONT_FILES, fonts):
        assert source.count('url("' + key + '")') == 1
        source = source.replace('url("' + key + '")', 'url("' + uri + '")')
    return source
b.load_manifest = dict
b.embed_local_fonts = embed
b.main()
'@ | py -3.12 -
```

Для исходной версии ожидаются 34 модуля и новый `app/ui/index_runtime.html`. Проверяйте его вместе с `app/ui/runtime_src/build/`. Без правки исходников после нормализации окончаний строк содержимое по Git должно совпасть. Сборка EXE упаковывает уже существующий HTML.

## 3. Первая сборка и автономные тесты

```powershell
$env:BOOG75_NONINTERACTIVE = '1'
.\app\BUILD-BOOG75-EXE.bat
```

BAT создаёт `release/buildenv`, ставит через pip `hidapi>=0.14`, `pywebview>=6.0`, `pystray>=0.19,<1`, `pillow>=10`, `pyinstaller>=6.11,<7` и `pytest>=8,<10`, проверяет зависимости, запускает автономный набор, импортирует валидатор раскладки и собирает EXE в режиме onedir. Нужен доступ к пакетам. Последний запуск с `--self-test` завершается до открытия устройства. Дождитесь Build complete. Повторный запуск только тестов после подготовки окружения

```powershell
$env:PYTHONUTF8 = '1'
.\release\buildenv\Scripts\python.exe app/tools/run_boog75_offline_tests.py
```

См. [ожидаемые результаты](docs/TESTING.ru.md). Не заменяйте эту команду обычным pytest или START-BOOG75.bat.

## 4. Установщик и переносимая папка

```powershell
cmd /c ".\app\BUILD-BOOG75-INSTALLER.bat <nul"
```

Команда повторяет полную сборку и компилирует `app/BOOG75-INSTALLER.iss`. Перенаправление ввода пропускает финальную паузу. Проверьте наличие `release/AetherHE-BOOG75-2.18.2-Setup-RU-EN.exe`. Только для переносимой версии достаточно шага 3. Архивируйте всю папку вместе с _internal и уведомлениями. Выберите свободное имя ZIP.

```powershell
Compress-Archive -Path .\release\AetherHE-BOOG75 -DestinationPath .\release\AetherHE-BOOG75-2.18.2.zip
Get-FileHash .\release\AetherHE-BOOG75-2.18.2* -Algorithm SHA256
```

## 5. Следующий релиз

1. Для согласованного релиза найдите старую версию в отслеживаемых исходниках. Обновите VERSION и текст самотеста в `app/boog75_web.py`, метаданные в `boog75_usb.py`, подписи и экспорт в `src/app.jsx`, проверки в `test_boog75_v162.py` и `test_boog75_v191.py`. Унаследованный `app/version.py` относится к другой линии релизов.
2. Обновите AppVersion, OutputBaseFilename, четырёхчастный VersionInfoVersion и путь к описанию релиза в ISS. Согласуйте проверку выходного файла и сообщение BAT. Добавьте двуязычное описание релиза в app, обновите BOOG75-CHANGELOG, оба README, ссылки и команды с версией. Сохраните AppId.
3. Пересоберите UI, проверьте чистый клон и состав пакетов. Зафиксируйте версии зависимостей, хеши и пробелы. Установку, обновление и удаление проверяйте только в согласованной изолированной среде. Проверьте доступность исходников, уведомления и приватность. Подготовьте тег vX.Y.Z и черновик релиза с суммами и исходниками. Публикуйте только с явного согласия. Автоматический выпуск здесь не настроен.
