"""Сборка pcdoctor для другого ПК.

    .venv\\Scripts\\python.exe tools\\build.py exe        # dist\\pcdoctor.exe (PyInstaller)
    .venv\\Scripts\\python.exe tools\\build.py portable   # dist\\pcdoctor-portable.zip

portable: копия установленного Python (python.exe подписан Python Software Foundation,
поэтому Smart App Control его пропускает) + pcdoctor + зависимости. Ничего не скачивается:
всё берётся из этого .venv и из установленного Python.
"""

from __future__ import annotations

import importlib.metadata as md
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


# Запускалки. Если .cmd открыли прямо из zip, Проводник распаковывает во временную папку
# только его самого, Python остаётся в архиве. Тогда объясняем, что сначала нужно
# распаковать. Файлы в UTF-8 с chcp 65001, чтобы русский текст не превратился в кракозябры.
NOT_EXTRACTED = r"""
if exist "%~dp0python\pythonw.exe" goto ok
chcp 65001 >nul
echo.
echo   Сначала распакуйте архив pcdoctor.
echo.
echo   1. Закройте это окно.
echo   2. Найдите скачанный файл pcdoctor-portable.zip.
echo   3. Щёлкните по нему правой кнопкой мыши и выберите «Извлечь все...».
echo   4. Нажмите «Извлечь», откройте появившуюся папку pcdoctor
echo      и дважды щёлкните «{name}».
echo.
pause
exit /b 1
:ok
"""


def _launcher(name: str, command: str) -> str:
    return (
        "@echo off\r\n"
        + NOT_EXTRACTED.replace("{name}", name).replace("\n", "\r\n")
        + command
        + "\r\n"
    )


LAUNCH_SETUP = _launcher(
    "Установить pcdoctor", r'start "" "%~dp0python\pythonw.exe" -m pcdoctor setup'
)
LAUNCH_APP = _launcher(
    "Открыть без установки", r'start "" "%~dp0python\pythonw.exe" -m pcdoctor app'
)
LAUNCH_CLI = r"""@echo off
rem pcdoctor command line: pcdoctor.cmd report --copy, pcdoctor.cmd autostart on, ...
"%~dp0python\python.exe" -m pcdoctor %*
"""


def build_portable() -> Path:
    base = Path(sys.base_prefix)
    out = DIST / "pcdoctor-portable"
    shutil.rmtree(out, ignore_errors=True)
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

    (out / "Установить pcdoctor.cmd").write_bytes(LAUNCH_SETUP.encode("utf-8"))
    (out / "Открыть без установки.cmd").write_bytes(LAUNCH_APP.encode("utf-8"))
    (out / "pcdoctor.cmd").write_text(LAUNCH_CLI, encoding="ascii")
    shutil.copy2(ROOT / "README.md", out / "README.md")

    archive = DIST / "pcdoctor-portable.zip"
    archive.unlink(missing_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(out.rglob("*")):
            if path.is_file():
                z.write(path, Path("pcdoctor") / path.relative_to(out))
    return archive


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "portable"
    result = build_exe() if what == "exe" else build_portable()
    size = result.stat().st_size / 2**20
    print(f"Готово: {result} ({size:.1f} МБ)")
