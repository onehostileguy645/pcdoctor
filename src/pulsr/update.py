r"""Новая версия: проверка и самообновление — единственное место, где программа сама выходит
в интернет.

1. Раз в 15 минут читается маленький version.json с сайта программы (UPDATE_URL). Ничего не
   отправляется: ни данных о компьютере, ни идентификаторов — обычный запрос страницы.
2. Есть новая версия и Pulsr установлен — в фоне скачивается pulsr.zip с того же сайта
   и сверяется с SHA-256 из version.json. Не совпало — файл удаляется, ничего не ставится.
3. Архив распаковывается в %LOCALAPPDATA%\Pulsr\update. Новая версия запускается
   отдельным процессом (команда update-apply): ждёт, пока старая закроется, ставит себя
   поверх обычным установщиком (история и настройки остаются) и запускает Pulsr снова.
Ссылки на чужие сайты (и перенаправления на них) не принимаются.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from pulsr import __version__

log = logging.getLogger(__name__)

# Адрес задаётся при выпуске версии (сайт на Vercel). Пусто — проверка выключена.
# pulsr.json — для Pulsr. Рядом лежит version.json для старых копий pcdoctor (до 3.0): они
# спрашивают старый адрес pcdoctor-delta.vercel.app и получают pcdoctor.zip — тот же Pulsr в
# папке со старым именем, который переносит всё к себе.
UPDATE_URL = "https://pulsr-delta.vercel.app/pulsr.json"
CHECK_EVERY = 15 * 60  # version.json крошечный: проверять часто не накладно
MAX_BYTES = 16 * 1024
MAX_ZIP = 80 * 1024**2  # архив больше — что-то не то, не качаем
DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


@dataclass
class UpdateInfo:
    version: str
    page: str  # страница загрузки (открывается в браузере)
    notes: dict  # язык -> что нового
    zip: str = ""  # полный адрес архива (тот же сайт); пусто — самообновления нет
    sha256: str = ""
    size: int = 0
    extra: dict = field(default_factory=dict)


def parse_version(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", text)[:4]) or (0,)


def newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def same_site(url: str, base: str) -> bool:
    a, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(base)
    return a.scheme == "https" and a.netloc.lower() == b.netloc.lower()


def parse(data: bytes, base: str) -> UpdateInfo | None:
    """Разобрать version.json. Что-то не так — None (а не исключение)."""
    try:
        doc = json.loads(data.decode("utf-8"))
        version = str(doc["version"])
        page = urllib.parse.urljoin(base, str(doc.get("page") or "./"))
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return None
    if not same_site(page, base) or not re.fullmatch(r"\d+(\.\d+){0,3}", version):
        return None
    notes = doc.get("notes") if isinstance(doc.get("notes"), dict) else {}
    info = UpdateInfo(version, page, {k: str(v)[:300] for k, v in notes.items()})
    zip_url = urllib.parse.urljoin(base, str(doc.get("zip") or ""))
    sha = str(doc.get("sha256") or "").lower()
    size = doc.get("size") if isinstance(doc.get("size"), int) else 0
    if doc.get("zip") and same_site(zip_url, base) and re.fullmatch(r"[0-9a-f]{64}", sha) \
            and 0 < size <= MAX_ZIP:  # fmt: skip
        info.zip, info.sha256, info.size = zip_url, sha, size
    return info


last_failed = False  # последняя проверка не дошла до сайта (для кнопки «Проверить сейчас»)


def check(url: str = UPDATE_URL, timeout: float = 10.0) -> UpdateInfo | None:
    """Новая версия или None (нет новой, нет адреса, нет интернета — всё равно None)."""
    global last_failed
    last_failed = True
    if not url or not url.startswith("https://"):
        return None
    request = urllib.request.Request(url, headers={"User-Agent": f"pulsr/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:  # noqa: S310 — только https
            if not same_site(resp.geturl(), url):
                return None  # перенаправили на чужой сайт — не верим
            data = resp.read(MAX_BYTES + 1)
    except (OSError, ValueError) as e:
        log.info("Проверка обновлений: %s", e)
        return None
    last_failed = False
    if len(data) > MAX_BYTES:
        return None
    info = parse(data, url)
    return info if info and newer(info.version) else None


# ---------- самообновление ----------


def update_dir() -> Path:
    from pulsr.config import app_dir

    return app_dir() / "update"


def download(info: UpdateInfo, folder: Path | None = None, timeout: float = 60.0) -> Path:
    """Скачать архив и сверить SHA-256. Возвращает путь к проверенному архиву."""
    folder = folder or update_dir()
    if not info.zip:
        raise ValueError("в version.json нет архива")
    shutil.rmtree(folder, ignore_errors=True)  # остатки прошлых попыток
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"pulsr-{info.version}.zip"
    digest = hashlib.sha256()
    got = 0
    request = urllib.request.Request(info.zip, headers={"User-Agent": f"pulsr/{__version__}"})
    with urllib.request.urlopen(request, timeout=timeout) as resp:  # noqa: S310 — только https
        if not same_site(resp.geturl(), info.zip):
            raise ValueError("архив перенаправили на чужой сайт")
        with target.open("wb") as out:
            while chunk := resp.read(256 * 1024):
                got += len(chunk)
                if got > info.size:
                    break
                digest.update(chunk)
                out.write(chunk)
    if got != info.size or digest.hexdigest() != info.sha256:
        target.unlink(missing_ok=True)
        raise ValueError("архив повреждён: размер или контрольная сумма не совпали")
    return target


def extract(archive: Path, folder: Path | None = None) -> Path:
    r"""Распаковать и вернуть корень сборки (папку с python\ и app\)."""
    folder = (folder or archive.parent) / "unpacked"
    shutil.rmtree(folder, ignore_errors=True)
    base = folder.resolve()
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            dest = (folder / name).resolve()
            if base not in dest.parents and dest != base:
                raise ValueError(f"подозрительный путь в архиве: {name}")
        z.extractall(folder)
    archive.unlink(missing_ok=True)
    root = folder / "Pulsr"
    if not (root / "python" / "pythonw.exe").is_file() or not (root / "app" / "pulsr").is_dir():
        raise ValueError("в архиве нет сборки Pulsr")
    return root


def prepare(info: UpdateInfo) -> Path:
    """Скачать, проверить и распаковать. Возвращает корень новой сборки."""
    return extract(download(info))


def launch_apply(root: Path, start: str) -> None:
    """Запустить установку новой версии отдельным процессом и сразу вернуться.
    start: "app" — открыть окно после обновления, "tray" — в значок, "none" — не запускать."""
    pythonw = root / "python" / "pythonw.exe"
    subprocess.Popen(
        [str(pythonw), "-m", "pulsr", "update-apply", "--wait-pid", str(os.getpid()),
         "--start", start],
        cwd=str(root),
        creationflags=DETACHED,
        close_fds=True,
    )  # fmt: skip


def apply(wait_pid: int, start: str) -> int:
    """Выполняется НОВОЙ версией из папки update: дождаться выхода старой, поставить себя,
    запустить установленную копию. Ошибка — старая версия остаётся как была."""
    import psutil

    from pulsr import install, settings

    try:
        psutil.Process(wait_pid).wait(timeout=60)
    except psutil.NoSuchProcess:
        pass
    except psutil.TimeoutExpired:
        log.warning("Старая версия не закрылась за минуту — установщик закроет её сам")
    time.sleep(1)
    options = install.Options(desktop=install.desktop_link().exists(), autostart=False)
    try:
        py = install.install(options)
    except Exception:
        log.exception("Обновление не установилось")
        return 1
    settings.put("just_updated", __version__)
    if start in ("app", "tray"):
        args = [str(py), "-m", "pulsr", "app"] + (["--tray"] if start == "tray" else [])
        subprocess.Popen(args, cwd=str(py.parent.parent), creationflags=DETACHED, close_fds=True)
    root = install.package_root()
    if root is not None and root.name in ("Pulsr", "pcdoctor") and "update" in root.parts:
        install._remove_after_exit([root])  # распакованная копия больше не нужна
    log.info("Обновлено до %s", __version__)
    return 0


def running_installed() -> bool:
    from pulsr import install

    return install.running_from_install()
