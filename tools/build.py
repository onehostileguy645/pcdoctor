"""Сборка pcdoctor для другого ПК.

    .venv\\Scripts\\python.exe tools\\build.py exe        # dist\\pcdoctor.exe (PyInstaller)
    .venv\\Scripts\\python.exe tools\\build.py portable   # dist\\pcdoctor.zip

portable: копия установленного Python (python.exe подписан Python Software Foundation,
поэтому Smart App Control его пропускает) + pcdoctor + зависимости. Ничего не скачивается:
всё берётся из этого .venv и из установленного Python.
"""

from __future__ import annotations

import importlib.metadata as md
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
SRC = ROOT / "src" / "pcdoctor"

# Части стандартной библиотеки, которые программе не нужны.
SKIP_LIB = {"site-packages", "test", "idlelib", "turtledemo", "ensurepip",
            "lib2to3", "pydoc_data", "venv", "__pycache__", "unittest", "distutils"}  # fmt: skip
SKIP_DLLS = {"_test", "_ctypes_test.pyd"}
# Tcl/Tk нужен окну приложения. Из него не нужны: демо, часовые пояса (Tcl clock не
# используется), Tix, файлы для сборки.
TCL_KEEP = ("tcl8", "tcl8.6", "tk8.6")
TCL_SKIP = {"demos", "tzdata", "images", "msgs", "__pycache__"}
RUNTIME_FILES = ["python.exe", "pythonw.exe", "LICENSE.txt"]
SKIP_FILES = {"example.py"}  # пример из nvidia-ml-py, лежит в корне site-packages


def _ignore_cache(_dir, names):
    return [n for n in names if n == "__pycache__" or n.endswith(".pyc")]


# ---------- exe ----------


def build_exe() -> Path:
    entry = BUILD / "entry.py"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(
        "import sys\nfrom pcdoctor.cli import main\nsys.exit(main())\n", encoding="utf-8"
    )
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
        "--windowed", "--name", "pcdoctor",
        "--icon", str(SRC / "assets" / "pcdoctor.ico"),
        "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"),
        "--specpath", str(BUILD),
        "--collect-data", "pcdoctor",
        "--collect-submodules", "uvicorn",
        "--hidden-import", "pynvml",
        str(entry),
    ]  # fmt: skip
    subprocess.run(cmd, check=True, cwd=ROOT)
    return DIST / "pcdoctor.exe"


# ---------- setup exe ----------

SETUP_EXE = "pcdoctor-setup.exe"


def build_setup_exe() -> Path:
    """Маленький pcdoctor-setup.exe (≈20 КБ): качает свежий архив с сайта и открывает установку.
    Компилятор C# есть в каждой Windows 10/11 (.NET Framework 4.8), ставить ничего не нужно."""
    windir = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    fw = windir / "Microsoft.NET" / "Framework64" / "v4.0.30319"
    here = ROOT / "tools" / "setup_exe"
    DIST.mkdir(parents=True, exist_ok=True)
    out = DIST / SETUP_EXE
    cmd = [
        str(fw / "csc.exe"), "/nologo", "/optimize+", "/target:winexe", "/platform:anycpu",
        f"/out:{out}", f"/win32icon:{SRC / 'assets' / 'pcdoctor.ico'}",
        f"/win32manifest:{here / 'app.manifest'}",
        "/r:System.dll", "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll",
        f"/r:{fw / 'System.IO.Compression.dll'}",
        f"/r:{fw / 'System.IO.Compression.FileSystem.dll'}",
        str(here / "Setup.cs"),
    ]  # fmt: skip
    subprocess.run(cmd, check=True, cwd=ROOT)
    return out


# ---------- portable ----------


def _marker_ok(requirement: str) -> tuple[str, bool]:
    try:
        from packaging.requirements import Requirement
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
    req = Requirement(requirement)
    ok = req.marker is None or req.marker.evaluate({"extra": ""})
    return req.name, ok


def runtime_distributions(root: str = "pcdoctor") -> list[md.Distribution]:
    """pcdoctor и все его зависимости без dev-пакетов."""
    seen: dict[str, md.Distribution] = {}
    todo = [root]
    while todo:
        name = todo.pop()
        key = name.lower().replace("_", "-")
        if key in seen:
            continue
        dist = md.distribution(name)
        seen[key] = dist
        for requirement in dist.requires or []:
            dep, ok = _marker_ok(requirement)
            if ok:
                todo.append(dep)
    return [d for k, d in seen.items() if k != root]


def _copy_distribution(dist: md.Distribution, app: Path) -> None:
    for file in dist.files or []:
        rel = Path(str(file))
        if rel.parts[0] == ".." or "__pycache__" in rel.parts or rel.suffix == ".pyc":
            continue  # скрипты в Scripts\\ и кеш не нужны
        if rel.as_posix() in SKIP_FILES or ".agents" in rel.parts:
            continue  # примеры и подсказки для ИИ-редакторов из чужих пакетов
        src = Path(dist.locate_file(file))
        if src.is_file():
            dst = app / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


# Запускалки (UTF-8 + chcp 65001, иначе кириллица превратится в кракозябры).
SETUP_NAME = "Встановити pcdoctor (Установить, Install).cmd"
APP_NAME = "Открыть без установки.cmd"
ZIP_NAME = "pcdoctor.zip"

MANUAL = r"""
:manual
chcp 65001 >nul
echo.
echo   UA  Спочатку розпакуйте архів pcdoctor.zip: клацніть по ньому правою кнопкою
echo       миші, виберіть «Видобути все...», потім відкрийте папку й запустіть цей файл.
echo.
echo   RU  Сначала распакуйте архив pcdoctor.zip: щёлкните по нему правой кнопкой
echo       мыши, выберите «Извлечь все...», потом откройте папку и запустите этот файл.
echo.
echo   EN  First extract pcdoctor.zip: right-click it, choose «Extract All...»,
echo       then open the folder and run this file again.
echo.
pause
exit /b 1
"""

# Корневая запускалка установки. Если её открыли прямо из zip (Проводник вынимает только
# сам .cmd во временную папку), она находит скачанный архив и распаковывает его встроенным
# в Windows 10/11 tar.exe во временную папку, а потом запускает установку оттуда.
LAUNCH_SETUP = (
    r"""@echo off
setlocal
set "PY=%~dp0pcdoctor\python\pythonw.exe"
if exist "%PY%" goto run
set "ZIP="
set "U=%USERPROFILE%"
for %%D in ("%U%\Downloads" "%U%\Downloads\Telegram Desktop" "%U%\Desktop" ^
 "%U%\OneDrive\Desktop" "%U%\Documents") do (
  for /f "delims=" %%F in ('dir /b /o:d "%%~D\pcdoctor*.zip" 2^>nul') do set "ZIP=%%~D\%%F"
)
if not defined ZIP goto manual
set "DEST=%TEMP%\pcdoctor-setup"
if exist "%DEST%" rmdir /s /q "%DEST%"
mkdir "%DEST%"
"%SystemRoot%\System32\tar.exe" -xf "%ZIP%" -C "%DEST%"
if errorlevel 1 goto manual
set "PY=%DEST%\pcdoctor\python\pythonw.exe"
if not exist "%PY%" goto manual
:run
start "" "%PY%" -m pcdoctor setup
exit /b 0
"""
    + MANUAL
).replace("\n", "\r\n")

LAUNCH_APP = (
    r"""@echo off
if not exist "%~dp0python\pythonw.exe" goto manual
start "" "%~dp0python\pythonw.exe" -m pcdoctor app
exit /b 0
"""
    + MANUAL
).replace("\n", "\r\n")

LAUNCH_CLI = r"""@echo off
rem pcdoctor command line: pcdoctor.cmd report --copy, pcdoctor.cmd autostart on, ...
"%~dp0python\python.exe" -m pcdoctor %*
"""


def build_portable() -> Path:
    base = Path(sys.base_prefix)
    top = DIST / "pcdoctor-portable"  # корень архива: запускалка установки + папка pcdoctor
    shutil.rmtree(top, ignore_errors=True)
    out = top / "pcdoctor"
    py = out / "python"
    app = out / "app"
    py.mkdir(parents=True)

    for name in RUNTIME_FILES:
        shutil.copy2(base / name, py / name)
    for dll in base.glob("*.dll"):  # python3XX.dll, vcruntime140*.dll
        shutil.copy2(dll, py / dll.name)
    shutil.copytree(
        base / "DLLs", py / "DLLs",
        ignore=lambda d, names: [n for n in names if n in SKIP_DLLS or n.startswith("_test")],
    )  # fmt: skip
    shutil.copytree(
        base / "Lib", py / "Lib",
        ignore=lambda d, names: [n for n in names if n in SKIP_LIB or n.endswith(".pyc")],
    )  # fmt: skip

    for part in TCL_KEEP:
        shutil.copytree(
            base / "tcl" / part, py / "tcl" / part,
            ignore=lambda d, names: [n for n in names if n in TCL_SKIP],
        )  # fmt: skip

    # ._pth: только свои папки, переменные среды и чужие site-packages не влияют.
    pth = py / f"python{sys.version_info.major}{sys.version_info.minor}._pth"
    pth.write_text("Lib\nDLLs\n..\\app\n", encoding="utf-8")

    shutil.copytree(SRC, app / "pcdoctor", ignore=_ignore_cache)
    for dist in runtime_distributions():
        _copy_distribution(dist, app)

    (top / SETUP_NAME).write_bytes(LAUNCH_SETUP.encode("utf-8"))
    (out / APP_NAME).write_bytes(LAUNCH_APP.encode("utf-8"))
    (out / "pcdoctor.cmd").write_text(LAUNCH_CLI, encoding="ascii")
    for readme in ("README.md", "README.ru.md"):
        shutil.copy2(ROOT / readme, out / readme)

    for old in ("pcdoctor-portable.zip", ZIP_NAME):
        (DIST / old).unlink(missing_ok=True)
    archive = DIST / ZIP_NAME
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(top.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(top))
    return archive


def build_site() -> Path:
    """Папка site/ для Vercel: страница, свежий pcdoctor.zip и version.json для проверки
    обновлений. Выложить: из папки site выполнить `vercel --prod` (или перетащить папку в
    vercel.com → Add New → Project)."""
    import json

    from pcdoctor import __version__

    site = ROOT / "site"
    zip_path = build_portable()
    shutil.copy2(zip_path, site / ZIP_NAME)
    from pcdoctor.i18n import LANGS
    from pcdoctor.whatsnew import items

    notes = {lang: " ".join(items(__version__, lang)) for lang in LANGS}
    import hashlib

    data = (site / ZIP_NAME).read_bytes()
    doc = {
        "version": __version__,
        "page": "./",
        "notes": notes,
        "zip": ZIP_NAME,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    (site / "version.json").write_text(text, encoding="utf-8")
    shutil.copy2(build_setup_exe(), site / SETUP_EXE)
    return site / ZIP_NAME


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "portable"
    builders = {"exe": build_exe, "site": build_site, "setup-exe": build_setup_exe}
    result = builders.get(what, build_portable)()
    size = result.stat().st_size / 2**20
    print(f"Готово: {result} ({size:.1f} МБ)")
