"""Общее для тестов: всё, что программа пишет в %LOCALAPPDATA%\\pcdoctor (журнал, история,
настройки, папка обновлений), — во временной папке, никогда не в настоящем профиле."""

from __future__ import annotations

import logging
import os

import pytest

from pcdoctor import settings


@pytest.fixture(autouse=True, scope="session")
def _private_appdata(tmp_path_factory):
    real = os.environ.get("LOCALAPPDATA")
    os.environ["LOCALAPPDATA"] = str(tmp_path_factory.mktemp("LocalAppData"))
    yield
    for handler in list(logging.getLogger().handlers):  # закрыть файлы журнала тестов
        if isinstance(handler, logging.FileHandler):
            logging.getLogger().removeHandler(handler)
            handler.close()
    if real is not None:
        os.environ["LOCALAPPDATA"] = real


@pytest.fixture(autouse=True)
def _private_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "settings-test.json")
