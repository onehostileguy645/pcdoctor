# pcdoctor

Программа для диагностики ПК на Windows. Она собирает сведения о компьютере и журналах
Windows и составляет отчёт, понятный человеку, который не разбирается в компьютерах.

- Язык интерфейса: русский или узбекский (латиница), выбирается при первом запуске.
- Работает на любом ПК: на любом процессоре (Intel или AMD) и с любой видеокартой, в том числе без отдельной.

## Установка для разработки

Нужен Python 3.11 или новее.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Все команды запускаются через `.venv\Scripts\python.exe -m ...`, окружение активировать не нужно.
Причины две: Windows по умолчанию не даёт запускать `Activate.ps1`, а Smart App Control
блокирует неподписанные `pip.exe`, `pytest.exe` и подобные файлы. Подписанный `python.exe` запускается без проблем.

## Запуск

```powershell
.venv\Scripts\python.exe -m pcdoctor --version
.venv\Scripts\python.exe -m pcdoctor snapshot   # снимок состояния ПК
.venv\Scripts\python.exe -m pcdoctor events     # события из журналов Windows
.venv\Scripts\python.exe -m pcdoctor report     # понятный отчёт
.venv\Scripts\python.exe -m pcdoctor run        # всё сразу
```

Проверки:

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check .
```

## Настройки и логи

- Настройки: `%LOCALAPPDATA%\pcdoctor\config.toml`, путь можно сменить флагом `--config`.
  Если файла нет, программа берёт значения по умолчанию.
- Лог: `%LOCALAPPDATA%\pcdoctor\logs\pcdoctor.log`. Размер одного файла до 1 МБ, хранятся 3 старые копии.

Пример `config.toml`:

```toml
[general]
language = "ru"   # ru или uz

[logging]
level = "INFO"
max_bytes = 1000000
backup_count = 3
```

## План

1. Каркас: CLI, конфиг, логи, тесты (сделано).
2. `snapshot`: процессор, память, диски, видеокарта, температуры, если они доступны (сделано).
   Без прав администратора нет температуры, износа и ошибок диска. Точная температура процессора
   есть, только если запущен LibreHardwareMonitor с веб-сервером. Спящую видеокарту NVIDIA
   программа не будит: её состояние до и после снимка пишется в журнал программы.
3. `events`: ошибки и сбои из журналов Windows (сделано). `--days N` (по умолчанию 7), `--json`.
   Повторы склеиваются в одну строку со счётчиком, текст событий очищается от имени
   пользователя, имени компьютера, SID и e-mail.
4. `report`: отчёт простыми словами на русском и узбекском.
5. `run`: все шаги одной командой, выбор языка при первом запуске.
