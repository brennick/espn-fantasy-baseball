"""The config file holds sign-in cookies, so it must never be readable by anyone else."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest

from espn_fantasy_baseball.cli import config


@pytest.fixture
def path(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "config" / "config.toml"
    monkeypatch.setattr(config, "CONFIG_DIR", path.parent)
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    return path


@pytest.mark.parametrize("exists", [False, True])
def test_config_is_private_from_the_start(path, monkeypatch, exists):
    if exists:
        path.parent.mkdir()
        path.write_text("league_id = 1\n")
        path.chmod(0o644)
    # a file that is tightened only after it is written stays open here
    monkeypatch.setattr(Path, "chmod", lambda *_: None)
    config.update(season_id=2026, swid="{A}", espn_s2='quote" and \\slash')
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [p.name for p in path.parent.iterdir()] == ["config.toml"]

    saved = config.load()
    assert saved.espn_s2 == 'quote" and \\slash'
    assert saved.league_id == (1 if exists else None)


def test_redacted_hides_cookies():
    shown = config.redacted(config.Config(league_id=1, swid="{A}", espn_s2="secret"))
    assert shown["league_id"] == 1
    assert "secret" not in str(shown) and "{A}" not in str(shown)
