"""Общее для тестов: всё, что программа пишет в %LOCALAPPDATA%\\pcdoctor (журнал, история,
настройки, папка обновлений) и в %APPDATA% (ярлыки, «Автозагрузка»), — во временной папке,
никогда не в настоящем профиле."""

from __future__ import annotations

import logging
import os

import pytest

from pcdoctor import settings


@pytest.fixture(autouse=True, scope="session")
def _private_appdata(tmp_path_factory):
    real = os.environ.get("LOCALAPPDATA")
    real_roaming = os.environ.get("APPDATA")  # там «Автозагрузка» и меню «Пуск»
    os.environ["LOCALAPPDATA"] = str(tmp_path_factory.mktemp("LocalAppData"))
    os.environ["APPDATA"] = str(tmp_path_factory.mktemp("Roaming"))
    yield
    if real_roaming is not None:
        os.environ["APPDATA"] = real_roaming
    for handler in list(logging.getLogger().handlers):  # закрыть файлы журнала тестов
        if isinstance(handler, logging.FileHandler):
            logging.getLogger().removeHandler(handler)
            handler.close()
    if real is not None:
        os.environ["LOCALAPPDATA"] = real


@pytest.fixture(autouse=True)
def _private_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "settings-test.json")
