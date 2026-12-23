import pytest

import demo
from espn_fantasy_baseball.cli import config
from espn_fantasy_baseball.cli import main as cli


@pytest.fixture
def league() -> demo.DemoLeague:
    return demo.DemoLeague()


@pytest.fixture
def fb(league, monkeypatch, tmp_path, capsys):
    """Run an ``fb`` command against the made-up league: ``fb("roster", "--json")``.

    Returns (exit code, stdout, stderr). Never reads the real config file.
    """
    monkeypatch.setattr(cli, "_client", lambda cfg: league.client())
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.toml")
    for name, value in {
        "LEAGUE_ID": "1", "SEASON_ID": str(demo.SEASON), "TEAM_ID": str(demo.MY_TEAM),
        "SWID": demo.SWID, "S2": "demo",
    }.items():
        monkeypatch.setenv(f"ESPN_{name}", value)

    def run(*argv: str) -> tuple[int, str, str]:
        code = cli.main(list(argv))
        out = capsys.readouterr()
        return code, out.out, out.err

    return run
