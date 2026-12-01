from __future__ import annotations

import pytest

from utils.config import BotConfig


def test_loads_example_configuration(monkeypatch, tmp_path):
    monkeypatch.setenv("DISCORD_TOKEN", "test-token")
    monkeypatch.setenv("TICKET_DATABASE_PATH", str(tmp_path / "db.sqlite3"))
    config = BotConfig.load("config.yaml")
    assert config.token == "test-token"
    assert config.colors["primary"] == 0x5865F2
    assert len(config.categories) == 5
    assert config.database_path.endswith("db.sqlite3")


def test_rejects_configuration_without_categories(tmp_path):
    path = tmp_path / "invalid.yaml"
    path.write_text("categories: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="At least one"):
        BotConfig.load(str(path))
