"""HTTP behavior tests — mock httpx; verify request shape and cookie handling."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pytest_httpx import HTTPXMock

from espn_fantasy_baseball import EspnFantasyBaseball, FantasyFilter

FIXTURES = Path(__file__).parent / "fixtures"


def _load_league_fixture() -> dict:
    if not FIXTURES.exists():
        raise FileNotFoundError("fixtures dir missing")
    for p in FIXTURES.iterdir():
        n = p.name.lower()
        if "leagues" in n and "mmatchupscore" in n and p.suffix == ".json":
            return json.loads(p.read_text())
    raise FileNotFoundError

pytestmark = pytest.mark.uses_fixtures


def test_get_settings_builds_correct_url(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json=_load_league_fixture())
    with EspnFantasyBaseball(league_id=111, season_id=2026) as c:
        env = c.get_settings()
    assert env.settings is not None

    req = httpx_mock.get_requests()[0]
    assert "/apis/v3/games/flb/seasons/2026/segments/0/leagues/111" in str(req.url)
    assert "view=mSettings" in str(req.url)
    assert "view=mStatus" in str(req.url)


def test_cookies_for_private_league(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json=_load_league_fixture())
    with EspnFantasyBaseball(
        league_id=1, season_id=2026, swid="ABC-123", espn_s2="tokentoken"
    ) as c:
        c.get_settings()

    req = httpx_mock.get_requests()[0]
    cookies = req.headers.get("cookie", "")
    assert "SWID=%7BABC-123%7D" in cookies or "SWID={ABC-123}" in cookies
    assert "espn_s2=tokentoken" in cookies


def test_get_team_sets_both_team_id_params(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json=_load_league_fixture())
    with EspnFantasyBaseball(league_id=1, season_id=2026) as c:
        c.get_team(4)

    req = httpx_mock.get_requests()[0]
    url = str(req.url)
    assert "forTeamId=4" in url
    assert "rosterForTeamId=4" in url
    assert "view=mTeam" in url
    assert "view=mRoster" in url


def test_filter_header_set_for_player_card(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json=_load_league_fixture())
    with EspnFantasyBaseball(league_id=1, season_id=2026) as c:
        c.get_player_card(33377)

    req = httpx_mock.get_requests()[0]
    assert "x-fantasy-filter" in req.headers
    filter_doc = json.loads(req.headers["x-fantasy-filter"])
    assert filter_doc["players"]["filterIds"]["value"] == [33377]


def test_get_players_passes_custom_filter(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json=_load_league_fixture())
    f = FantasyFilter.free_agents(season_id=2026, limit=10, slot_ids=[13])
    with EspnFantasyBaseball(league_id=1, season_id=2026) as c:
        c.get_players(filter=f)
    req = httpx_mock.get_requests()[0]
    assert "x-fantasy-filter" in req.headers
    assert "kona_player_info" in str(req.url)


def test_get_free_agents_convenience(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json=_load_league_fixture())
    with EspnFantasyBaseball(league_id=1, season_id=2026) as c:
        c.get_free_agents(limit=5, slot_ids=[14])
    req = httpx_mock.get_requests()[0]
    assert "kona_player_info" in str(req.url)
    assert "x-fantasy-filter" in req.headers
    # Filter must contain both sort specs — ESPN returns 400 otherwise.
    body = req.headers["x-fantasy-filter"]
    assert "sortPercOwned" in body
    assert "sortDraftRanks" in body


def test_all_league_fixtures_deserialize():
    """Every league-endpoint fixture must round-trip through LeagueEnvelope."""
    from espn_fantasy_baseball import LeagueEnvelope

    for fx in FIXTURES.iterdir():
        if fx.suffix != ".json":
            continue
        if "leagues" not in fx.name.lower():
            continue
        if "communication" in fx.name.lower():
            continue  # different endpoint shape
        data = json.loads(fx.read_text())
        env = LeagueEnvelope.model_validate(data)
        assert env is not None


@pytest.fixture
def non_mocked_hosts() -> list[str]:
    return []  # deny all outbound
