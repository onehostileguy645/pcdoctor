"""Общее для тестов: настройки окна — во временной папке, никогда не в настоящем профиле."""

from __future__ import annotations

import pytest

from pcdoctor import settings


@pytest.fixture(autouse=True)
def _private_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "settings-test.json")
