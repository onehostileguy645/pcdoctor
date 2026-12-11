# pcdoctor

[English](#english) · [Русский](#русский)

![Panel: problem found / Панель: найдена проблема](docs/screenshots/panel-problem.png)

---

## English

**pcdoctor** is a small Windows tool that watches the health of a PC and explains it in plain
words. It is built for people who do not know computers: one big status (all good / needs
attention / problem), what was found, and what to check first. It only **reads**: it never
changes settings, cleans, deletes or "optimizes" anything.

### What it does

- **Watches in the background.** Once a minute it records CPU load and temperature, memory,
  free disk space, GPU load and throttling. History is kept in a local SQLite file: raw
  samples for 30 days, then hourly averages for a year.
- **Finds problems with rules**: overheating at idle vs. under load, throttling, low memory,
  disk running out of space, disk health and wear, long uptime, blue screens, unexpected
  shutdowns, hardware errors (WHEA), GPU driver resets, disk errors, frequently crashing
  apps. Thresholds live in `rules.toml`. Each number says where it comes from: a vendor
  spec or "our choice".
- **Local web panel** at `http://127.0.0.1:8765`: status, current readings, charts for 24
  hours and 7 days, findings and events.
- **Report for an AI assistant.** One button (or `report --copy`) copies a Markdown
  report with personal data removed and a ready-made instruction for the AI. You paste
  it into any chat and the AI explains what to do, step by step, safest first.

### Screenshots

| Problem found (synthetic demo data) | Phone width | This PC, real data |
|---|---|---|
| ![](docs/screenshots/panel-problem.png) | ![](docs/screenshots/panel-mobile.png) | ![](docs/screenshots/panel-real.png) |

### Install

**Option A: portable zip (recommended).**
1. Download `pcdoctor-portable.zip` and extract it anywhere, e.g. to `Documents`.
2. Double-click **`Открыть панель.cmd`** ("Open panel"). The browser opens the panel.
   Keep the black window open while you use the panel. Closing it stops pcdoctor.

The zip contains its own copy of Python (signed by the Python Software Foundation), so
nothing has to be installed and Smart App Control does not block it.

**Option B: single `pcdoctor.exe`.** Double-click it to open the panel. The exe is **not
code-signed**: Windows Smart App Control blocks it, and SmartScreen or antivirus may warn
(see Known limitations).

**Option C: from source (developers).**
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pcdoctor panel
```
Build for another PC: `.venv\Scripts\python.exe tools\build.py portable` (zip), or
`.venv\Scripts\python.exe -m pip install -e ".[build]"` then `tools\build.py exe`.
Checks: `.venv\Scripts\python.exe -m pytest` and `.venv\Scripts\python.exe -m ruff check .`

### Commands

| Command | What it does |
|---|---|
| `panel` | Opens the panel in the browser and starts background watching |
| `run` | Background watching only: a sample every minute, new findings printed |
| `report --copy` | Copies the AI report to the clipboard (`--out file.md` saves it) |
| `snapshot` | Prints current readings |
| `events` | Prints important Windows events for 7 days (`--days N`, `--json`) |
| `autostart on` / `off` / `status` | Start watching at Windows sign-in (asks for confirmation) |

In the portable version these are run as `pcdoctor.cmd <command>`; with the exe, as
`pcdoctor.exe <command>`.

**Autostart.** `autostart on` explains what will happen and turns on only after you type
«да» (yes). It creates one Task Scheduler task named `pcdoctor` for the current user, with
no admin rights and no window. `autostart off` deletes the task.

### What pcdoctor reads

| Source | What | Admin rights |
|---|---|---|
| `psutil` | CPU load, memory and swap, free disk space, uptime | no |
| Windows performance counters (PDH) | GPU load and video memory, ACPI thermal zone (approximate temperature), throttling | no |
| DXGI, `cfgmgr32` | List of GPUs and whether the GPU is asleep | no |
| NVIDIA NVML (driver) | NVIDIA temperature, load and limits, only while the GPU is awake | no |
| LibreHardwareMonitor web server on `127.0.0.1:8085` | Exact CPU/GPU temperatures, **only if you run it yourself** | LHM needs it |
| PowerShell `Get-PhysicalDisk`, `Get-StorageReliabilityCounter` | Disk health; temperature, wear and errors | wear and errors need it |
| PowerShell `Get-WinEvent` | System and Application logs: crashes, blue screens, hardware and disk errors | no |
| PowerShell `Get-CimInstance` | PC model, CPU, RAM, Windows version; serial numbers, MAC and IP **only to remove them from the report** | no |
| Crash-dump folders | Number of dump files only, never their contents | no |
| Registry (read) | CPU name | no |

**What it writes:** only `%LOCALAPPDATA%\pcdoctor\`: `history.db`, `logs\` (1 MB × 3),
`run.lock`, and optionally your own `config.toml` and `rules.toml`. The clipboard is changed
only when you press the button. The Task Scheduler task is created only by `autostart on`.

### What pcdoctor does NOT do

- Does not fix, clean, delete, optimize, update drivers or change settings.
- Does not send anything anywhere: no telemetry, no update checks, no accounts. The panel
  listens on `127.0.0.1` only. FastAPI's optional telemetry is explicitly switched off.
- Does not call an AI by itself. You copy the report and decide where to paste it.
- Does not wake a sleeping NVIDIA GPU to read it.
- Does not need or ask for admin rights.

The full list of checks is in [AUDIT.md](AUDIT.md).

### Resource use (measured on the developer's laptop, 8 logical cores)

| Mode | CPU | RAM |
|---|---|---|
| `run`, after the first minute | ≈0.01 % of one core | ≈46 MB |
| `panel`, nobody looking | ≈0.04 % of one core | ≈67 MB |
| `panel`, page open (refresh once a minute) | ≈0.13 % of one core | ≈70 MB |

During the first minute, and for a few seconds once an hour, Windows event and disk checks
run through PowerShell: about 5 CPU-seconds and briefly up to ≈260 MB. A hidden or minimized
panel tab makes no requests.

### Known limitations

- **Run on one real PC only**: Intel Core Ultra 7 256V, Intel Arc 140V, Windows 11. Other
  hardware is covered by tests that feed it what Windows reports there: AMD Ryzen with Radeon
  and no sensors, laptops with integrated graphics only, a desktop where NVIDIA is the only
  GPU, hybrid NVIDIA laptops, no GPU info at all. Not yet run on such machines for real.
- **Laptop or desktop** is told apart by whether Windows reports a battery. Advice follows it
  ("put the laptop on a hard surface" vs "don't push the tower against a wall").
- **CPU temperature needs LibreHardwareMonitor.** Without it there is only an approximate
  motherboard (ACPI) temperature, and on some PCs not even that. Overheating rules then rely
  on throttling only.
- **CPU temperature limits (Tjmax)**: exact for two models (i7-12650H, Core Ultra 7 256V),
  otherwise a cautious family value: Intel Core / Core Ultra / Pentium / Celeron / N-series
  100 °C, AMD Ryzen 90 °C (real models range 89–105 °C), Athlon 95 °C. LibreHardwareMonitor's
  own value wins when it runs. Unknown CPUs (e.g. AMD FX) get no temperature verdict.
- **Fake motherboard sensors.** Many desktop boards report a fixed value (often 27.8 °C). If
  it has not changed for a day, the panel hides it instead of showing a wrong number.
- **Disk wear, temperature and error counters need admin rights.** Without them pcdoctor
  only sees the disk's own "healthy / warning / unhealthy" status.
- **AMD and Intel GPU temperatures** come only from LibreHardwareMonitor.
- **Could the GPU wake up?** Windows GPU performance counters are read every minute.
  Whether that wakes a sleeping NVIDIA GPU on a hybrid-graphics laptop is not verified yet.
  pcdoctor records the GPU power state so it can be checked.
- **Some thresholds are our choice**, not a vendor spec: idle temperature margins, RAM
  85/95 %, free space 15/5 %, uptime 7 days. Each is marked in `rules.toml` and can be
  changed.
- **Event classification** uses provider and event ID lists. Some IDs are confirmed by
  Microsoft docs, others are based on common practice.
- **Personal-data removal is best effort.** Known values (user name, PC name, serials, MAC,
  IP) and patterns (paths, e-mail, SID, GUID) are replaced. A very generic user name such as
  "User" is not replaced as a word, so as not to break normal words. Read the report before
  sharing it.
- **Interface language:** Russian only so far. Panel texts are in `web/i18n/ru.json`, but
  finding texts are still in Python code. Uzbek is planned.
- **`pcdoctor.exe` is not code-signed.** Smart App Control blocks it, and some antivirus
  products flag PyInstaller one-file builds. Use the portable zip in that case. Started from
  Task Scheduler, the exe may flash a console window for a moment.
- **The panel has no password.** It is reachable only from this PC, but on a PC shared by
  several Windows users, another signed-in user could open it too.
- **History grows** to about 25–30 MB per month of raw data; older data is compacted.
- **Sleep and hibernation** show up as gaps in the charts.
- Windows 10/11 with Windows PowerShell 5.1 only.

### Demo video script (about 90 seconds)

1. **(0–10 s)** Desktop. "My PC is slow and hot. Let's ask pcdoctor." Double-click
   `Открыть панель.cmd`.
2. **(10–25 s)** The browser opens: a big red banner "Есть проблема" (There is a problem).
   Point at the icon, the word and the colour: three ways to see it.
3. **(25–45 s)** Scroll to the first finding: "CPU is hot although the PC is almost idle".
   Read the plain explanation and the numbered list "what to check first". Point out that
   cleaning dust is marked as a job for a service centre.
4. **(45–60 s)** Charts: switch 24 hours → 7 days. Hover over the temperature line: a tooltip
   shows the time and value. The dashed lines are "attention", "problem" and "limit".
5. **(60–75 s)** Click **"Скопировать отчёт для ИИ"** (Copy report for AI). After about
   10 s: "Скопировано!" (Copied). Open any AI chat, press Ctrl+V and show that the user
   name and PC name were replaced by `<ПОЛЬЗОВАТЕЛЬ>` and `<ИМЯ_ПК>`.
6. **(75–90 s)** Back to the panel. "pcdoctor only reads. It changes nothing and sends
   nothing." Show `pcdoctor.cmd autostart on`, which asks before turning on.

Tip: for a reproducible demo use synthetic data:
`python -m pcdoctor panel --db demo.db` (the hidden `--db` flag reads a separate history
file and does not start background watching).

---

## Русский

**pcdoctor** — небольшая программа для Windows. Она следит за состоянием компьютера и
объясняет его простыми словами. Сделана для людей, которые не разбираются в компьютерах:
один крупный статус («всё хорошо» / «нужно внимание» / «есть проблема»), что найдено и что
проверить в первую очередь. Программа только **читает**: ничего не меняет, не чистит, не
удаляет и не «ускоряет».

### Что делает

- **Наблюдает в фоне.** Раз в минуту записывает загрузку и температуру процессора, память,
  свободное место, загрузку видеокарты, снижение скорости из-за нагрева (троттлинг). История
  хранится в локальном файле SQLite: замеры 30 дней, дальше средние по часам — год.
- **Ищет проблемы по правилам:** перегрев в простое и под нагрузкой, троттлинг, нехватка
  памяти, заканчивается место, здоровье и износ диска, давно не было перезагрузки, синие
  экраны, неожиданные выключения, аппаратные ошибки (WHEA), сбои драйвера видеокарты, ошибки
  диска, часто падающие программы. Пороги лежат в `rules.toml`. У каждого числа указано,
  откуда оно: спецификация производителя или «наш выбор».
- **Панель в браузере** на `http://127.0.0.1:8765`: статус, текущие показания, графики за
  24 часа и 7 дней, находки и события.
- **Отчёт для ИИ-помощника.** Одна кнопка (или `report --copy`) копирует Markdown-отчёт без
  личных данных с готовой инструкцией для ИИ. Вставляете в любой чат, и ИИ объясняет, что
  делать, по шагам, начиная с самого безопасного.

### Скриншоты

| Найдена проблема (синтетические данные) | Ширина телефона | Этот ПК, настоящие данные |
|---|---|---|
| ![](docs/screenshots/panel-problem.png) | ![](docs/screenshots/panel-mobile.png) | ![](docs/screenshots/panel-real.png) |

### Установка

**Вариант А: портативный zip (рекомендуется).**
1. Скачайте `pcdoctor-portable.zip` и распакуйте куда угодно, например в «Документы».
2. Дважды щёлкните **«Открыть панель.cmd»**. Откроется браузер с панелью. Не закрывайте
   чёрное окно, пока смотрите панель: если закрыть его, pcdoctor остановится.

Внутри zip своя копия Python (подписана Python Software Foundation), поэтому ничего
устанавливать не нужно и Smart App Control её не блокирует.

**Вариант Б: один файл `pcdoctor.exe`.** Двойной щелчок открывает панель. Файл **не
подписан**: Smart App Control его блокирует, SmartScreen и антивирусы могут предупреждать
(см. «Известные ограничения»).

**Вариант В: из исходников (для разработчиков).**
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pcdoctor panel
```
Сборка для другого ПК: `.venv\Scripts\python.exe tools\build.py portable` (zip) или
`.venv\Scripts\python.exe -m pip install -e ".[build]"` и `tools\build.py exe`.
Проверки: `.venv\Scripts\python.exe -m pytest` и `.venv\Scripts\python.exe -m ruff check .`

### Команды

| Команда | Что делает |
|---|---|
| `panel` | Открывает панель в браузере и запускает фоновое наблюдение |
| `run` | Только фоновое наблюдение: замер раз в минуту, новые находки на экран |
| `report --copy` | Копирует отчёт для ИИ в буфер обмена (`--out файл.md` — сохранить) |
| `snapshot` | Текущие показания |
| `events` | Важные события Windows за 7 дней (`--days N`, `--json`) |
| `autostart on` / `off` / `status` | Наблюдение при входе в Windows (спрашивает подтверждение) |

В портативной версии: `pcdoctor.cmd <команда>`, с exe: `pcdoctor.exe <команда>`.

**Автозапуск.** `autostart on` объясняет, что произойдёт, и включается, только если ввести
«да». Создаётся одна задача Планировщика «pcdoctor» для текущего пользователя, без прав
администратора и без окна. `autostart off` удаляет задачу.

### Что читает pcdoctor

| Источник | Что | Права администратора |
|---|---|---|
| `psutil` | Загрузка процессора, память и подкачка, свободное место, время работы | нет |
| Счётчики производительности Windows (PDH) | Загрузка и память видеокарты, тепловая зона ACPI (примерная температура), троттлинг | нет |
| DXGI, `cfgmgr32` | Список видеокарт и спит ли видеокарта | нет |
| NVIDIA NVML (драйвер) | Температура, загрузка и пределы NVIDIA, только пока видеокарта не спит | нет |
| Веб-сервер LibreHardwareMonitor на `127.0.0.1:8085` | Точные температуры, **только если вы сами его запустили** | нужны для LHM |
| PowerShell `Get-PhysicalDisk`, `Get-StorageReliabilityCounter` | Здоровье дисков; температура, износ, ошибки | для износа и ошибок |
| PowerShell `Get-WinEvent` | Журналы System и Application: сбои, синие экраны, ошибки железа и диска | нет |
| PowerShell `Get-CimInstance` | Модель ПК, процессор, память, версия Windows; серийные номера, MAC и IP — **только чтобы вычистить их из отчёта** | нет |
| Папки дампов сбоев | Только количество файлов, не содержимое | нет |
| Реестр (чтение) | Название процессора | нет |

**Что записывает:** только `%LOCALAPPDATA%\pcdoctor\`: `history.db`, `logs\` (1 МБ × 3),
`run.lock` и, если создадите сами, `config.toml` и `rules.toml`. Буфер обмена — только по
кнопке. Задача Планировщика — только по `autostart on`.

### Чем pcdoctor не занимается

- Не исправляет, не чистит, не удаляет, не «оптимизирует», не обновляет драйверы и не меняет
  настройки.
- Ничего никуда не отправляет: нет телеметрии, проверки обновлений, учётных записей. Панель
  слушает только `127.0.0.1`. Встроенная телеметрия FastAPI выключена явно.
- Не обращается к ИИ сам: вы копируете отчёт и сами решаете, куда его вставить.
- Не будит спящую видеокарту NVIDIA ради замера.
- Не требует и не просит прав администратора.

Полный список проверок — в [AUDIT.md](AUDIT.md).

### Потребление ресурсов (замер на ноутбуке разработчика, 8 логических ядер)

| Режим | Процессор | Память |
|---|---|---|
| `run`, после первой минуты | ≈0,01 % одного ядра | ≈46 МБ |
| `panel`, никто не смотрит | ≈0,04 % одного ядра | ≈67 МБ |
| `panel`, страница открыта (обновление раз в минуту) | ≈0,13 % одного ядра | ≈70 МБ |

В первую минуту и на несколько секунд раз в час через PowerShell проверяются события и
диски: около 5 секунд процессорного времени и кратко до ≈260 МБ памяти. Скрытая или
свёрнутая вкладка панели запросов не делает.

### Известные ограничения

- **По-настоящему запускалось на одном компьютере:** Intel Core Ultra 7 256V, Intel Arc 140V,
  Windows 11. Другое железо проверено тестами, которые подставляют то, что Windows отдаёт на
  таких ПК: AMD Ryzen с Radeon без датчиков, ноутбук только со встроенной видеокартой,
  настольный ПК с единственной NVIDIA, ноутбук с двумя видеокартами, ПК без сведений о
  видеокарте. На живых таких компьютерах ещё не запускалось.
- **Ноутбук или настольный** программа понимает по тому, есть ли батарея. От этого зависят
  советы («поставьте ноутбук на твёрдую поверхность» или «не ставьте системный блок к стене»).
- **Температура процессора — только с LibreHardwareMonitor.** Без него есть лишь примерная
  температура платы (ACPI), а на некоторых ПК нет и её. Тогда о перегреве судим только по
  троттлингу.
- **Предел температуры процессора (Tjmax):** точный для двух моделей (i7-12650H, Core Ultra 7
  256V), для остальных — осторожное значение по семейству: Intel Core / Core Ultra / Pentium /
  Celeron / N-серия 100 °C, AMD Ryzen 90 °C (у моделей 89–105 °C), Athlon 95 °C. Если запущен
  LibreHardwareMonitor, берётся его значение. Для неизвестных процессоров (например, AMD FX)
  вывода о температуре нет.
- **Датчики-заглушки на плате.** Многие платы настольных ПК всегда сообщают одно число (часто
  27,8 °C). Если оно не менялось сутки, панель его не показывает, чтобы не вводить в заблуждение.
- **Износ, температура и счётчики ошибок диска — только с правами администратора.** Без них
  виден лишь статус самого диска «в порядке / предупреждение / неисправен».
- **Температура видеокарт AMD и Intel** — только через LibreHardwareMonitor.
- **Не будит ли замер видеокарту?** Счётчики Windows по видеокарте читаются раз в минуту.
  Будят ли они спящую NVIDIA на ноутбуке с двумя видеокартами, ещё не проверено. Состояние
  питания видеокарты записывается, чтобы это можно было увидеть.
- **Часть порогов — наш выбор**, а не спецификация: запас температуры в простое, память
  85/95 %, свободное место 15/5 %, 7 дней без перезагрузки. Каждый помечен в `rules.toml`, его
  можно поменять.
- **События Windows** распознаются по спискам источников и кодов. Часть кодов подтверждена
  документацией Microsoft, часть взята из практики.
- **Очистка личных данных не идеальна.** Заменяются известные значения (имя пользователя,
  имя ПК, серийные номера, MAC, IP) и шаблоны (пути, e-mail, SID, GUID). Слишком общее имя
  пользователя вроде «User» как слово не заменяется, иначе пострадают обычные слова.
  Просмотрите отчёт перед отправкой.
- **Язык:** пока только русский. Тексты панели лежат в `web/i18n/ru.json`, но тексты находок
  пока в коде. Узбекский в планах.
- **`pcdoctor.exe` не подписан.** Smart App Control его блокирует, а некоторые антивирусы
  ругаются на однофайловые сборки PyInstaller. В этом случае берите портативный zip. При
  запуске из Планировщика у exe может на мгновение мелькнуть окно консоли.
- **У панели нет пароля.** Она доступна только с этого компьютера, но если на ПК работают
  несколько пользователей Windows, открыть её может и другой вошедший пользователь.
- **История растёт** примерно на 25–30 МБ в месяц, старые данные сжимаются.
- **Сон и гибернация** видны на графиках как разрывы.
- Только Windows 10/11 с Windows PowerShell 5.1.

### Сценарий демо-видео (около 90 секунд)

1. **(0–10 с)** Рабочий стол. «Компьютер тормозит и греется. Спросим pcdoctor». Двойной
   щелчок по «Открыть панель.cmd».
2. **(10–25 с)** Открывается браузер: крупная красная плашка «Есть проблема». Показать, что
   статус виден трижды: значок, слово и цвет.
3. **(25–45 с)** Первая находка: «Процессор горячий, хотя компьютер почти ничего не делает».
   Прочитать объяснение и список «что проверить в первую очередь». Отметить, что чистка от
   пыли — работа для сервиса.
4. **(45–60 с)** Графики: переключить «24 часа» → «7 дней». Навести мышь на линию
   температуры: подсказка с временем и значением. Пунктиры — «внимание», «проблема»,
   «предел».
5. **(60–75 с)** Нажать **«Скопировать отчёт для ИИ»**, через ~10 с «Скопировано!». Открыть
   чат с ИИ, Ctrl+V. Показать, что имя пользователя и ПК заменены на `<ПОЛЬЗОВАТЕЛЬ>` и
   `<ИМЯ_ПК>`.
6. **(75–90 с)** Вернуться в панель: «pcdoctor только читает: ничего не меняет и никуда не
   отправляет». Показать `pcdoctor.cmd autostart on` — сначала спрашивает.

Совет: для повторяемого демо используйте синтетические данные:
`python -m pcdoctor panel --db demo.db` (скрытый флаг `--db` читает отдельный файл истории и
не запускает фоновое наблюдение).

### Настройки и журнал

- Настройки: `%LOCALAPPDATA%\pcdoctor\config.toml` (`[general] language`, `[logging]`,
  `[ai] enabled = false`).
- Свои пороги: `%LOCALAPPDATA%\pcdoctor\rules.toml` поверх стандартных.
- Журнал: `%LOCALAPPDATA%\pcdoctor\logs\pcdoctor.log`.
