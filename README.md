# pcdoctor

[Українська](#українська) · [English](#english) · [Русский](#русский)

![pcdoctor: problem found / найдена проблема](docs/screenshots/app-problem.png)

---

## Українська

**pcdoctor** — невелика програма для Windows. Вона стежить за станом комп’ютера чи ноутбука
й пояснює все простими словами. Нічого не змінює, не чистить і нікуди не надсилає — лише
дивиться й підказує.

### Як встановити (2 хвилини)

1. Завантажте файл **`pcdoctor.zip`** (наприклад, з Telegram — він потрапить у «Завантаження»).
2. Відкрийте архів подвійним клацанням і двічі клацніть
   **«Встановити pcdoctor (Установить, Install).cmd»**. Програма сама розпакує архів.
   Якщо Windows спитає «Запустити цей файл?» — натисніть «Запустити».
3. Виберіть мову, залиште галочки як є й натисніть **«Встановити»**, потім **«Відкрити pcdoctor»**.

Права адміністратора не потрібні. Програма з’явиться в меню «Пуск» і на робочому столі.
Встановлювати треба лише раз: нові версії програма завантажує й ставить сама.

Сторінка завантаження: **https://pcdoctor-delta.vercel.app**

Найпростіше — один файл **pcdoctor-setup.exe** (60 КБ) з цієї сторінки: він сам завантажить програму й відкриє встановлення. Якщо Windows покаже «Windows захистила ваш ПК» — «Докладніше» → «Усе одно запустити».

### Що вона вміє

- **Один великий висновок:** «Усе добре», «Варто перевірити» або «Є проблема» — кольором,
  значком і словом.
- **Що відбувається зараз:** процесор, пам’ять, відеокарта, місце на дисках, а на ноутбуці —
  **батарея**: скільки заряду, на скільки годин вистачить і наскільки вона зносилася.
- **«Що зараз навантажує комп’ютер»:** п’ять програм, які найбільше витрачають сил. Якщо
  все гальмує — видно, кого закрити.
- **Що знайдено і що робити:** кожна проблема з поясненням і кроками по черзі, а поруч —
  кнопки, які відкривають потрібне вікно Windows (очищення диска, оновлення, Диспетчер завдань).
- **Інтернет:** чи є зв’язок, і що робити, якщо Wi‑Fi є, а інтернету немає.
- **Вкладка «Порядок»:** скільки місця займають «Завантаження», кошик і тимчасові файли (з
  кнопкою «Відкрити»), і які програми вмикаються разом з Windows.
- **Графік заряду батареї** на вкладці «Історія» й **щотижнева сводка** біля годинника.
- **Великий текст** і повідомлення про нову версію — у «Допомога → Налаштування».
- **Значок «i» біля кожного слова, яке може бути незрозумілим.** Наведіть мишку — з’явиться
  пояснення; клацніть — воно залишиться, поки не клацнете деінде.
- **Вкладка «Допомога»:** часті запитання й словничок.
- **«Звіт для ШІ»:** одна кнопка копіює звіт без особистих даних. Вставте його в ChatGPT,
  Claude чи Gemini — і ШІ пояснить, що робити.
- **Мови:** українська, російська, англійська — перемикаються вгорі вікна. Є темна тема.
- Хрестик ховає програму в значок біля годинника; вона продовжує стежити й покаже
  сповіщення, якщо щось трапиться.

### Як видалити

«Параметри → Програми → Інстальовані програми → pcdoctor → Видалити».

---

## English

**pcdoctor** is a small Windows app that watches the health of a PC and explains it in plain
words. It is built for people who do not know computers: one big status (all good / needs
attention / problem), live readings, what was found and what to check first. It only
**reads**: it never changes settings, cleans, deletes or "optimizes" anything.

### What it does

- **Its own window**, like Telegram or Obsidian: no browser. Four tabs: *Overview* (live
  readings every second, status and findings), *History* (charts for 24 hours and 7 days),
  *Journal* (Windows crashes in plain words) and *Help* (common questions and a glossary).
  Language switch (Ukrainian, Russian, English) and a dark-theme switch in the header.
- **Plain words everywhere.** Every term (CPU, RAM, throttling, blue screen…) has an «i» icon:
  hover to read the explanation, click to keep it open.
- **Live monitoring.** CPU, memory and GPU load update every second while the window is
  visible, with a two-minute mini chart. On a laptop: **battery** charge, time left, health
  (capacity vs. new, read from the battery itself) and charge cycles.
- **Internet**: whether there is a connection, as Windows itself sees it, and what to do when
  Wi‑Fi works but the internet does not.
- **Tidy up tab**: how much space *Downloads*, the Recycle Bin and temporary files take (with
  an *Open* button each), and which programs start with Windows (read only; changed in
  Windows Settings).
- **Battery charge chart**, a **weekly summary** next to the clock, **larger text** and new
  version notices (*Help → Settings*).
- **What is slowing the PC down right now**: the five heaviest programs by CPU and memory,
  with friendly names (system parts of Windows are hidden), and a Task Manager button.
- **Lives next to the clock.** The window's X button hides pcdoctor to the notification area
  (like Telegram). The icon gets a yellow or red dot when something needs attention, and a
  notification pops up if a problem appears while the window is hidden.
- **History in the background.** Once a minute it records CPU load and temperature, memory,
  free disk space, GPU load and throttling to a local SQLite file: raw samples for 30 days,
  then hourly averages for a year.
- **Finds problems with rules**: overheating at idle vs. under load, throttling, low memory,
  disk running out of space, disk health and wear, worn laptop battery, long uptime, blue
  screens, unexpected shutdowns, hardware errors (WHEA), GPU driver resets, disk errors,
  frequently crashing apps. Advice differs for a laptop and a desktop. Some findings have
  buttons that open the right Windows page (Storage Sense, Windows Update, Task Manager).
- **Report for an AI assistant.** The *Report for AI* button copies a Markdown report with
  personal data removed and a ready-made instruction. Buttons open ChatGPT, Claude or Gemini;
  you paste the report yourself.

### Screenshots

| This PC, real data | History (demo data) | Installer |
|---|---|---|
| ![](docs/screenshots/app-overview.png) | ![](docs/screenshots/app-history.png) | ![](docs/screenshots/app-setup.png) |
| ![](docs/screenshots/app-apps.png) | ![](docs/screenshots/app-care.png) | ![](docs/screenshots/app-help.png) |

The large picture at the top uses synthetic demo data (overheating, almost full disk C:).

### Install

1. Download **`pcdoctor.zip`**.
2. Open it (double-click) and double-click **`Встановити pcdoctor (Установить, Install).cmd`**.
   The launcher finds the zip in *Downloads*, *Downloads\Telegram Desktop*, the Desktop or
   *Documents* and extracts it by itself; elsewhere it explains how to extract it.
3. Choose the language, whether you want a desktop shortcut and background watching, and
   press **Install**, then **Open pcdoctor**.

pcdoctor is installed for the current user only, to `%LOCALAPPDATA%\Programs\pcdoctor`, **no
admin rights**. It appears in the Start menu and in *Settings → Apps*. Installing a new
version over an old one closes the running copy first.

To try it without installing: extract the zip and double-click **`Открыть без установки.cmd`**
in the `pcdoctor` folder.

The zip carries its own copy of Python (signed by the Python Software Foundation) and Tk for
the window, so nothing else is downloaded and Smart App Control does not block it.

**From source (developers).**
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\pythonw.exe -m pcdoctor
```
Build the zip: `.venv\Scripts\python.exe tools\build.py portable` (→ `dist\pcdoctor.zip`).
Icon: `tools\make_icon.py`. Checks: `.venv\Scripts\python.exe -m pytest` and
`.venv\Scripts\python.exe -m ruff check .`

**Releasing a new version** (site: https://pcdoctor-delta.vercel.app, Vercel project
`pcdoctor`): raise `__version__` in `src\pcdoctor\__init__.py`, add the changes to
`src\pcdoctor\whatsnew.py` (shown in a window after the update and on the site), run
`.venv\Scripts\python.exe tools\build.py site` (fresh `pcdoctor.zip` and `version.json` with
SHA-256 in `site\`), then `vercel deploy --prod` from `site\`. Installed copies pick it up
within 6 hours.

### Uninstall

*Settings → Apps → Installed apps → pcdoctor → Uninstall*. The window removes the app, its
shortcuts and background watching. Your history is kept unless you tick *Удалить и историю
наблюдений* (delete history too).

### Commands (for developers and power users)

| Command | What it does |
|---|---|
| *(none)* or `app` | Opens the app window (`--tray`: start hidden next to the clock) |
| `setup` / `uninstall` | Installer / uninstaller window |
| `run` | Background watching only: a sample every minute |
| `report --copy` | Copies the AI report to the clipboard (`--out file.md` saves it) |
| `snapshot` | Prints current readings |
| `events` | Prints important Windows events for 7 days (`--days N`, `--json`) |
| `autostart on` / `off` / `status` | Background watching at Windows sign-in (asks first) |
| `panel` | The old browser panel at `http://127.0.0.1:8765` (version 1) |

In the zip: `pcdoctor.cmd <command>`.

**Background watching** (installer checkbox, the button at the bottom of *Overview*, or
`autostart on`) is turned on only after you confirm. It puts a `pcdoctor` shortcut in the
current user's Startup folder, with no admin rights: at sign-in pcdoctor starts hidden next
to the clock. It is listed in Task Manager → Startup apps and can be switched off there too.
Turning it off deletes the shortcut. Versions before 2.6 used a Task Scheduler task; it is
moved to the shortcut automatically.

### What pcdoctor reads

| Source | What | Admin rights |
|---|---|---|
| `psutil` | CPU load, memory and swap, free disk space, uptime | no |
| Windows performance counters (PDH) | GPU load and video memory, ACPI thermal zone (approximate temperature), throttling | no |
| DXGI, `cfgmgr32` | List of GPUs and whether the GPU is asleep | no |
| `GetSystemPowerStatus` | Whether there is a battery (laptop or desktop), charge, time left | no |
| Battery driver (`IOCTL_BATTERY_QUERY_INFORMATION`, read only) | Battery capacity when new and now, charge cycles | no |
| Network List Manager (COM, `GetConnectivity`) | Whether there is internet, as Windows reports it; pcdoctor sends nothing | no |
| Registry `...\CurrentVersion\Run`, Startup folders, `StartupApproved` (read) | Programs that start with Windows and whether they are turned off | no |
| `os.scandir`, `SHQueryRecycleBinW` | Size of Downloads, temporary files and the Recycle Bin (sizes only, time-limited) | no |
| `version.json` and `pcdoctor.zip` on https://pcdoctor-delta.vercel.app (HTTPS, every 6 h, can be turned off) | New version; self-update checked by SHA-256 | no |
| `NtQuerySystemInformation` (process list) | Which programs use the most CPU and memory; program names from the file's own description | no |
| NVIDIA NVML (driver) | NVIDIA temperature, load and limits, only while the GPU is awake | no |
| LibreHardwareMonitor web server on `127.0.0.1:8085` | Exact CPU/GPU temperatures, **only if you run it yourself** | LHM needs it |
| PowerShell `Get-PhysicalDisk`, `Get-StorageReliabilityCounter` | Disk health; temperature, wear and errors | wear and errors need it |
| PowerShell `Get-WinEvent` | System and Application logs: crashes, blue screens, hardware and disk errors | no |
| PowerShell `Get-CimInstance` | PC model, CPU, RAM, Windows version; serial numbers, MAC and IP **only to remove them from the report** | no |
| Crash-dump folders | Number of dump files only, never their contents | no |
| Registry (read) | CPU name, Windows light/dark theme | no |

**What it writes:** `%LOCALAPPDATA%\pcdoctor\` (`history.db`, `logs\` 1 MB × 3, `run.lock`,
`settings.json` with the theme choice, optionally your own `config.toml` and `rules.toml`). The installer additionally writes the
program folder, two shortcuts and the *Apps* entry (`HKCU\...\Uninstall\pcdoctor`); the
uninstaller removes them. The clipboard changes only when you press the button. The Task
Scheduler task is created only after you confirm background watching.

### What pcdoctor does NOT do

- Does not fix, clean, delete, optimize, update drivers or change settings.
- Does not send anything anywhere: no telemetry, no accounts. It goes online by itself only to
  update: every 6 hours it reads a small `version.json` from https://pcdoctor-delta.vercel.app;
  if a newer version is out, an installed copy downloads `pcdoctor.zip` from the same site,
  checks its SHA-256 and installs it over itself when the window is hidden (or on *Update
  now*), keeping history and settings. *Help → Settings → Update automatically* turns it off.
  The app window opens no network port.
- Does not call an AI by itself. You copy the report and decide where to paste it.
- Does not wake a sleeping NVIDIA GPU to read it.
- Does not need or ask for admin rights.

The full list of checks is in [AUDIT.md](AUDIT.md).

### Resource use (measured on the developer's laptop, 8 logical cores)

| Mode | CPU | RAM |
|---|---|---|
| Window open, *Overview* (live every second, incl. top programs and battery) | ≈1.4 % of one core | ≈62 MB |
| Window minimized (history still recorded once a minute) | ≈0.8 % of one core | ≈65 MB |
| Hidden next to the clock (after X or at sign-in) | ≈0.2 % of one core | ≈57 MB |
| Command-line watching only (`run`) | ≈0.01 % of one core | ≈46 MB |

The goal "under 100 MB and under one core" holds with a wide margin. For a few seconds after
start and once an hour, Windows event and disk checks run in a separate PowerShell process
(briefly +15–80 MB).

### Known limitations

- **Run on one real PC only**: Intel Core Ultra 7 256V, Intel Arc 140V, Windows 11. Other
  hardware is covered by tests that feed it what Windows reports there: AMD Ryzen with Radeon
  and no sensors, laptops with integrated graphics only, a desktop where NVIDIA is the only
  GPU, hybrid NVIDIA laptops, no GPU info at all. Not yet run on such machines for real.
- **The installer is a `.cmd` file, not a signed `setup.exe`.** Windows may ask "Do you want
  to run this file?" for a downloaded zip: choose *Run*. A signed installer needs a code
  signing certificate.
- **Background watching runs only from the installed copy.** In the "without installing"
  mode history is collected only while pcdoctor is open or next to the clock.
- **Windows 11 hides new tray icons** under the `^` arrow. To keep pcdoctor always visible,
  drag its icon onto the taskbar or turn it on in *Settings → Personalization → Taskbar →
  Other system tray icons*.
- **CPU temperature needs LibreHardwareMonitor.** Without it there is only an approximate
  motherboard (ACPI) temperature, and on some PCs not even that. Overheating rules then rely
  on throttling only.
- **CPU temperature limits (Tjmax)**: exact for two models (i7-12650H, Core Ultra 7 256V),
  otherwise a cautious family value: Intel Core / Core Ultra / Pentium / Celeron / N-series
  100 °C, AMD Ryzen 90 °C (real models range 89–105 °C), Athlon 95 °C. LibreHardwareMonitor's
  own value wins when it runs. Unknown CPUs (e.g. AMD FX) get no temperature verdict.
- **Fake motherboard sensors.** Many desktop boards report a fixed value (often 27.8 °C). If
  it has not changed for a day, the app hides it instead of showing a wrong number.
- **Disk wear, temperature and error counters need admin rights.** Without them pcdoctor
  only sees the disk's own "healthy / warning / unhealthy" status.
- **AMD and Intel GPU temperatures** come only from LibreHardwareMonitor.
- **GPU load is what Windows reports.** At low clock speeds a short burst of work can show
  as a high percentage for a second, as in Task Manager.
- **Some thresholds are our choice**, not a vendor spec: idle temperature margins, RAM
  85/95 %, free space 15/5 %, uptime 7 days. Each is marked in `rules.toml`.
- **Event classification** uses provider and event ID lists. Some IDs are confirmed by
  Microsoft docs, others are based on common practice.
- **Personal-data removal is best effort.** Known values (user name, PC name, serials, MAC,
  IP) and patterns (paths, e-mail, SID, GUID) are replaced. A very generic user name such as
  "User" is not replaced as a word. Read the report before sharing it.
- **Interface languages:** Ukrainian, Russian and English (`web/i18n/*.json`). Windows event
  names are translated by templates; a rare unknown event keeps its Russian name.
- **Battery health** is what the battery itself reports. Some laptops report no capacity:
  then only charge and time left are shown.
- **Tk draws without anti-aliasing**, so rounded corners and chart lines are slightly jagged
  on 100 % scaling. The window is DPI-aware and sharp at 125–200 %.
- **History grows** to about 25–30 MB per month of raw data; older data is compacted.
  Sleep and hibernation show up as gaps in the charts.
- Windows 10/11 x64 with Windows PowerShell 5.1 only.

### Demo video script (about 90 seconds)

1. **(0–10 s)** Desktop. "My PC is slow and hot. Let's ask pcdoctor." Double-click the
   pcdoctor icon on the desktop. The app window opens in a second.
2. **(10–25 s)** A big red banner "Есть проблема" (There is a problem). Point out that the
   status is shown three ways: icon, word and colour. Point at the live mini charts moving.
3. **(25–45 s)** Scroll to the first finding, "CPU is hot although the PC is almost idle".
   Click *подробнее* (more): the plain explanation and the numbered steps appear. Cleaning
   dust is marked as a job for a service centre.
4. **(45–60 s)** Tab *История*: switch 24 hours → 7 days, hover over the temperature line:
   a tooltip with time and value. Dashed lines are "attention", "problem" and "limit".
5. **(60–75 s)** Press **Отчёт для ИИ**. After about 10 s: "Скопировано ✓". Open any AI
   chat, Ctrl+V, show that the user name and PC name became `<ПОЛЬЗОВАТЕЛЬ>` and `<ИМЯ_ПК>`.
6. **(75–90 s)** "pcdoctor only reads. It changes nothing and sends nothing." Flip the dark
   theme switch. Press X: pcdoctor hides next to the clock, the icon keeps watching. Show
   *Settings → Apps → pcdoctor*: removable like any app.

For a reproducible demo use synthetic data: `pythonw -m pcdoctor app --db demo.db` (the
hidden `--db` flag reads a separate history file and does not start background watching).

---

## Русский

**pcdoctor** — небольшое приложение для Windows. Оно следит за состоянием компьютера и
объясняет его простыми словами. Сделано для людей, которые не разбираются в компьютерах:
один крупный статус («всё хорошо» / «нужно внимание» / «есть проблема»), живые показания,
что найдено и что проверить в первую очередь. Программа только **читает**: ничего не
меняет, не чистит, не удаляет и не «ускоряет».

### Что делает

- **Своё окно**, как у Telegram или Obsidian, без браузера. Четыре вкладки: «Обзор»
  (показания в реальном времени, статус, находки), «История» (графики за 24 часа и 7 дней),
  «Журнал» (сбои Windows понятными словами) и «Помощь» (частые вопросы и словарик). В шапке —
  выбор языка (украинский, русский, английский) и тёмная тема.
- **Простые слова везде.** У каждого термина (процессор, память, троттлинг, синий экран…)
  есть значок «i»: навели мышь — объяснение, щёлкнули — оно остаётся открытым.
- **В реальном времени.** Загрузка процессора, памяти и видеокарты раз в секунду, пока окно
  видно, с мини-графиком за две минуты. На ноутбуке — **батарея**: заряд, на сколько хватит,
  здоровье (ёмкость относительно новой, со слов самой батареи) и циклы зарядки.
- **Интернет**: есть ли связь (со слов самой Windows) и что делать, если Wi‑Fi есть, а
  интернета нет.
- **Вкладка «Порядок»**: сколько места занимают «Загрузки», корзина и временные файлы (с
  кнопкой «Открыть») и какие программы включаются вместе с Windows (только чтение; меняются
  в Параметрах Windows).
- **График заряда батареи**, **сводка раз в неделю** возле часов, **крупный текст** и
  сообщения о новой версии («Помощь → Настройки»).
- **Что сейчас нагружает компьютер**: пять самых «тяжёлых» программ по процессору и памяти,
  с понятными названиями (служебные части Windows скрыты), и кнопка «Диспетчер задач».
- **Живёт возле часов.** Крестик прячет pcdoctor в область уведомлений, как Telegram. Если
  что-то требует внимания, на значке появляется жёлтая или красная точка, а при новой
  проблеме — уведомление.
- **История в фоне.** Раз в минуту записывает загрузку и температуру процессора, память,
  свободное место, загрузку видеокарты и троттлинг в локальный файл SQLite: замеры 30 дней,
  дальше средние по часам — год.
- **Ищет проблемы по правилам:** перегрев в простое и под нагрузкой, троттлинг, нехватка
  памяти, заканчивается место, здоровье и износ диска, износ батареи ноутбука, давно не было
  перезагрузки, синие экраны, неожиданные выключения, аппаратные ошибки (WHEA), сбои драйвера
  видеокарты, ошибки диска, часто падающие программы. У части находок есть кнопки, которые
  открывают нужную страницу Windows (очистка диска, обновления, Диспетчер задач).
- **Отчёт для ИИ-помощника.** Кнопка «Отчёт для ИИ» копирует отчёт без личных данных с
  готовой инструкцией. Кнопки открывают ChatGPT, Claude или Gemini; вставляете вы сами.

### Скриншоты

| Этот ПК, настоящие данные | История (демо-данные) | Установщик |
|---|---|---|
| ![](docs/screenshots/app-overview.png) | ![](docs/screenshots/app-history.png) | ![](docs/screenshots/app-setup.png) |
| ![](docs/screenshots/app-apps.png) | ![](docs/screenshots/app-care.png) | ![](docs/screenshots/app-help.png) |

Большая картинка вверху — на синтетических демо-данных (перегрев, почти полный диск C:).

### Установка

1. Скачайте **`pcdoctor.zip`**.
2. Откройте его (двойной щелчок) и дважды щёлкните
   **«Встановити pcdoctor (Установить, Install).cmd»**. Запускалка сама найдёт архив в
   «Загрузках», «Загрузках\Telegram Desktop», на рабочем столе или в «Документах» и
   распакует его; в другом месте объяснит, как распаковать.
3. Выберите язык, отметьте, нужен ли ярлык на рабочем столе и наблюдение в фоне, нажмите
   **«Установить»**, потом **«Открыть pcdoctor»**.

pcdoctor ставится только для текущего пользователя в `%LOCALAPPDATA%\Programs\pcdoctor`,
**права администратора не нужны**. Он появляется в меню «Пуск» и в «Параметры → Приложения».
Новая версия поверх старой сначала закрывает запущенную копию.

Попробовать без установки: распакуйте архив и дважды щёлкните **«Открыть без установки.cmd»**
в папке `pcdoctor`.

Внутри zip своя копия Python (подписана Python Software Foundation) и Tk для окна, поэтому
ничего не докачивается и Smart App Control не блокирует.

**Из исходников (для разработчиков).**
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\pythonw.exe -m pcdoctor
```
Сборка zip: `.venv\Scripts\python.exe tools\build.py portable` (→ `dist\pcdoctor.zip`).
Значок: `tools\make_icon.py`. Проверки: `.venv\Scripts\python.exe -m pytest` и
`.venv\Scripts\python.exe -m ruff check .`

**Выпуск новой версии** (сайт: https://pcdoctor-delta.vercel.app, проект Vercel `pcdoctor`):
поднимите `__version__` в `src\pcdoctor\__init__.py`, допишите новинки в
`src\pcdoctor\whatsnew.py` (их покажет окошко после обновления и сайт), выполните
`.venv\Scripts\python.exe tools\build.py site` (свежие `pcdoctor.zip` и `version.json` с
SHA-256 в `site\`), затем `vercel deploy --prod` из `site\`. Установленные копии подхватят её
в течение 6 часов.

### Удаление

«Параметры → Приложения → Установленные приложения → pcdoctor → Удалить». Окно удаления
убирает программу, ярлыки и наблюдение в фоне. История остаётся, если не отметить «Удалить
и историю наблюдений».

### Команды (для разработчиков и опытных пользователей)

| Команда | Что делает |
|---|---|
| *(без команды)* или `app` | Открывает окно приложения (`--tray` — сразу в значок возле часов) |
| `setup` / `uninstall` | Окно установки / удаления |
| `run` | Только фоновое наблюдение: замер раз в минуту |
| `report --copy` | Копирует отчёт для ИИ в буфер обмена (`--out файл.md` — сохранить) |
| `snapshot` | Текущие показания |
| `events` | Важные события Windows за 7 дней (`--days N`, `--json`) |
| `autostart on` / `off` / `status` | Наблюдение в фоне при входе в Windows (спрашивает) |
| `panel` | Старая панель в браузере на `http://127.0.0.1:8765` (версия 1) |

В zip: `pcdoctor.cmd <команда>`.

**Наблюдение в фоне** (галочка в установщике, кнопка внизу «Обзора» или `autostart on`)
включается только после подтверждения. В папке «Автозагрузка» текущего пользователя
появляется ярлык «pcdoctor» (без прав администратора): при входе в Windows pcdoctor
запускается сразу в значок возле часов, без окна. Он виден в Диспетчере задач →
«Автозагрузка», там его тоже можно выключить. Выключение удаляет ярлык. До версии 2.6 для
этого была задача Планировщика — программа сама переносит её на ярлык.

### Что читает pcdoctor

| Источник | Что | Права администратора |
|---|---|---|
| `psutil` | Загрузка процессора, память и подкачка, свободное место, время работы | нет |
| Счётчики производительности Windows (PDH) | Загрузка и память видеокарты, тепловая зона ACPI (примерная температура), троттлинг | нет |
| DXGI, `cfgmgr32` | Список видеокарт и спит ли видеокарта | нет |
| `GetSystemPowerStatus` | Есть ли батарея (ноутбук или настольный), заряд, сколько осталось | нет |
| Драйвер батареи (`IOCTL_BATTERY_QUERY_INFORMATION`, только чтение) | Ёмкость батареи новой и сейчас, циклы зарядки | нет |
| Network List Manager (COM, `GetConnectivity`) | Есть ли интернет, со слов Windows; pcdoctor сам ничего не отправляет | нет |
| Реестр `...\CurrentVersion\Run`, папки «Автозагрузка», `StartupApproved` (чтение) | Что запускается вместе с Windows и выключено ли | нет |
| `os.scandir`, `SHQueryRecycleBinW` | Размер «Загрузок», временных файлов и корзины (только размеры, с ограничением по времени) | нет |
| `version.json` и `pcdoctor.zip` на https://pcdoctor-delta.vercel.app (HTTPS, раз в 6 ч, отключается) | Новая версия; самообновление с проверкой SHA-256 | нет |
| `NtQuerySystemInformation` (список процессов) | Какие программы больше всего грузят процессор и память; названия — из описания самого файла | нет |
| NVIDIA NVML (драйвер) | Температура, загрузка и пределы NVIDIA, только пока видеокарта не спит | нет |
| Веб-сервер LibreHardwareMonitor на `127.0.0.1:8085` | Точные температуры, **только если вы сами его запустили** | нужны для LHM |
| PowerShell `Get-PhysicalDisk`, `Get-StorageReliabilityCounter` | Здоровье дисков; температура, износ, ошибки | для износа и ошибок |
| PowerShell `Get-WinEvent` | Журналы System и Application: сбои, синие экраны, ошибки железа и диска | нет |
| PowerShell `Get-CimInstance` | Модель ПК, процессор, память, версия Windows; серийные номера, MAC и IP — **только чтобы вычистить их из отчёта** | нет |
| Папки дампов сбоев | Только количество файлов, не содержимое | нет |
| Реестр (чтение) | Название процессора, светлая или тёмная тема Windows | нет |

**Что записывает:** `%LOCALAPPDATA%\pcdoctor\` (`history.db`, `logs\` 1 МБ × 3, `run.lock`,
`settings.json` с выбранной темой, по желанию свои `config.toml` и `rules.toml`). Установщик дополнительно создаёт папку
программы, два ярлыка и запись в «Приложениях» (`HKCU\...\Uninstall\pcdoctor`), удаление их
убирает. Буфер обмена — только по кнопке. Ярлык в «Автозагрузке» — только после подтверждения.

### Чем pcdoctor не занимается

- Не исправляет, не чистит, не удаляет, не «оптимизирует», не обновляет драйверы и не меняет
  настройки.
- Ничего никуда не отправляет: нет телеметрии и учётных записей. Сам в интернет выходит
  только ради обновлений: раз в 6 часов читает маленький `version.json` с
  https://pcdoctor-delta.vercel.app; если вышла новая версия, установленная копия скачивает
  `pcdoctor.zip` с того же сайта, сверяет SHA-256 и ставит его поверх себя, когда окно спрятано
  (или по кнопке «Обновить сейчас»). История и настройки остаются. Выключается в «Помощь →
  Настройки → Обновляться автоматически». Окно приложения не открывает сетевых портов.
- Не обращается к ИИ сам: вы копируете отчёт и сами решаете, куда его вставить.
- Не будит спящую видеокарту NVIDIA ради замера.
- Не требует и не просит прав администратора.

Полный список проверок — в [AUDIT.md](AUDIT.md).

### Потребление ресурсов (замер на ноутбуке разработчика, 8 логических ядер)

| Режим | Процессор | Память |
|---|---|---|
| Окно открыто, «Обзор» (живой замер раз в секунду, с программами и батареей) | ≈1,4 % одного ядра | ≈62 МБ |
| Окно свёрнуто (история всё равно пишется раз в минуту) | ≈0,8 % одного ядра | ≈65 МБ |
| Спрятан в значок возле часов (крестиком или при входе в Windows) | ≈0,2 % одного ядра | ≈57 МБ |
| Только наблюдение из командной строки (`run`) | ≈0,01 % одного ядра | ≈46 МБ |

Цель «меньше 100 МБ и меньше одного ядра» выполняется с большим запасом. На несколько
секунд после запуска и раз в час события и диски проверяются в отдельном процессе
PowerShell (кратко +15–80 МБ).

### Известные ограничения

- **По-настоящему запускалось на одном компьютере:** Intel Core Ultra 7 256V, Intel Arc 140V,
  Windows 11. Другое железо проверено тестами, которые подставляют то, что Windows отдаёт на
  таких ПК: AMD Ryzen с Radeon без датчиков, ноутбук только со встроенной видеокартой,
  настольный ПК с единственной NVIDIA, ноутбук с двумя видеокартами, ПК без сведений о
  видеокарте. На живых таких компьютерах ещё не запускалось.
- **Установщик — файл `.cmd`, а не подписанный `setup.exe`.** Для скачанного zip Windows
  может спросить «Запустить этот файл?» — выберите «Запустить». Для подписанного установщика
  нужен сертификат подписи кода.
- **Наблюдение в фоне работает только у установленной копии.** В режиме «без установки»
  история копится, только пока pcdoctor открыт или ждёт возле часов.
- **Windows 11 прячет новые значки** под стрелку `^` возле часов. Чтобы значок pcdoctor был
  виден всегда, перетащите его на панель задач или включите в «Параметры → Персонализация →
  Панель задач → Другие значки в области уведомлений».
- **Температура процессора — только с LibreHardwareMonitor.** Без него есть лишь примерная
  температура платы (ACPI), а на некоторых ПК нет и её. Тогда о перегреве судим только по
  троттлингу.
- **Предел температуры процессора (Tjmax):** точный для двух моделей (i7-12650H, Core Ultra 7
  256V), для остальных — осторожное значение по семейству: Intel Core / Core Ultra / Pentium /
  Celeron / N-серия 100 °C, AMD Ryzen 90 °C (у моделей 89–105 °C), Athlon 95 °C. Если запущен
  LibreHardwareMonitor, берётся его значение. Для неизвестных процессоров (например, AMD FX)
  вывода о температуре нет.
- **Датчики-заглушки на плате.** Многие платы настольных ПК всегда сообщают одно число (часто
  27,8 °C). Если оно не менялось сутки, приложение его не показывает.
- **Износ, температура и счётчики ошибок диска — только с правами администратора.** Без них
  виден лишь статус самого диска «в порядке / предупреждение / неисправен».
- **Температура видеокарт AMD и Intel** — только через LibreHardwareMonitor.
- **Загрузка видеокарты — как её сообщает Windows.** На низкой частоте короткая работа может
  на секунду показать высокий процент, как и в Диспетчере задач.
- **Часть порогов — наш выбор**, а не спецификация: запас температуры в простое, память
  85/95 %, свободное место 15/5 %, 7 дней без перезагрузки. Каждый помечен в `rules.toml`.
- **События Windows** распознаются по спискам источников и кодов. Часть кодов подтверждена
  документацией Microsoft, часть взята из практики.
- **Очистка личных данных не идеальна.** Заменяются известные значения (имя пользователя,
  имя ПК, серийные номера, MAC, IP) и шаблоны (пути, e-mail, SID, GUID). Слишком общее имя
  пользователя вроде «User» как слово не заменяется. Просмотрите отчёт перед отправкой.
- **Языки:** украинский, русский и английский (`web/i18n/*.json`). Названия событий Windows
  переводятся по шаблонам; редкое незнакомое событие останется по-русски.
- **Здоровье батареи** — то, что сообщает сама батарея. Некоторые ноутбуки ёмкость не
  сообщают: тогда видны только заряд и сколько осталось.
- **Tk рисует без сглаживания**, поэтому скруглённые углы и линии графиков при масштабе 100 %
  слегка «лесенкой». При 125–200 % окно чёткое.
- **История растёт** примерно на 25–30 МБ в месяц, старые данные сжимаются. Сон и
  гибернация видны на графиках как разрывы.
- Только Windows 10/11 x64 с Windows PowerShell 5.1.

### Сценарий демо-видео (около 90 секунд)

1. **(0–10 с)** Рабочий стол. «Компьютер тормозит и греется. Спросим pcdoctor». Двойной
   щелчок по значку pcdoctor — окно открывается за секунду.
2. **(10–25 с)** Крупная красная плашка «Есть проблема». Статус виден трижды: значок, слово
   и цвет. Показать, как двигаются живые мини-графики.
3. **(25–45 с)** Первая находка: «Процессор горячий, хотя компьютер почти ничего не делает».
   Нажать «подробнее» — появляются объяснение и шаги по порядку. Чистка от пыли — работа
   для сервиса.
4. **(45–60 с)** Вкладка «История»: переключить «24 часа» → «7 дней», навести мышь на линию
   температуры — подсказка с временем и значением. Пунктиры — «внимание», «проблема»,
   «предел».
5. **(60–75 с)** Нажать **«Отчёт для ИИ»**, через ~10 с — «Скопировано ✓». Открыть чат с ИИ,
   Ctrl+V. Показать, что имя пользователя и ПК заменены на `<ПОЛЬЗОВАТЕЛЬ>` и `<ИМЯ_ПК>`.
6. **(75–90 с)** «pcdoctor только читает: ничего не меняет и никуда не отправляет».
   Переключить тёмную тему. Нажать крестик — pcdoctor прячется в значок возле часов и
   продолжает следить. Показать «Параметры → Приложения → pcdoctor»: удаляется, как любое
   приложение.

Для повторяемого демо используйте синтетические данные: `pythonw -m pcdoctor app --db demo.db`
(скрытый флаг `--db` читает отдельный файл истории и не запускает фоновое наблюдение).

### Настройки и журнал

- Настройки: `%LOCALAPPDATA%\pcdoctor\config.toml` (`[general] language`, `[logging]`,
  `[ai] enabled = false`).
- Свои пороги: `%LOCALAPPDATA%\pcdoctor\rules.toml` поверх стандартных.
- Журнал: `%LOCALAPPDATA%\pcdoctor\logs\pcdoctor.log`.
