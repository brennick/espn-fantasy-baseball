"""HTTP behavior tests — mock httpx; verify request shape and cookie handling."""

from __future__ import annotations

import json

import httpx
import pytest
from pytest_httpx import HTTPXMock

from espn_fantasy_baseball import EspnFantasyBaseball, FantasyFilter
from espn_fantasy_baseball.cli import actions


def test_get_settings_builds_correct_url(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json={})
    with EspnFantasyBaseball(league_id=111, season_id=2026) as c:
        c.get_settings()

    req = httpx_mock.get_requests()[0]
    assert "/apis/v3/games/flb/seasons/2026/segments/0/leagues/111" in str(req.url)
    assert "view=mSettings" in str(req.url)
    assert "view=mStatus" in str(req.url)


def test_cookies_for_private_league(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json={})
    with EspnFantasyBaseball(
        league_id=1, season_id=2026, swid="ABC-123", espn_s2="tokentoken"
    ) as c:
        c.get_settings()

    req = httpx_mock.get_requests()[0]
    cookies = req.headers.get("cookie", "")
    assert "SWID=%7BABC-123%7D" in cookies or "SWID={ABC-123}" in cookies
    assert "espn_s2=tokentoken" in cookies


def test_get_team_sets_both_team_id_params(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json={})
    with EspnFantasyBaseball(league_id=1, season_id=2026) as c:
        c.get_team(4)

    req = httpx_mock.get_requests()[0]
    url = str(req.url)
    assert "forTeamId=4" in url
    assert "rosterForTeamId=4" in url
    assert "view=mTeam" in url
    assert "view=mRoster" in url


def test_filter_header_set_for_player_card(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json={})
    with EspnFantasyBaseball(league_id=1, season_id=2026) as c:
        c.get_player_card(33377)

    req = httpx_mock.get_requests()[0]
    assert "x-fantasy-filter" in req.headers
    filter_doc = json.loads(req.headers["x-fantasy-filter"])
    assert filter_doc["players"]["filterIds"]["value"] == [33377]


def test_get_players_passes_custom_filter(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json={})
    f = FantasyFilter.free_agents(season_id=2026, limit=10, slot_ids=[13])
    with EspnFantasyBaseball(league_id=1, season_id=2026) as c:
        c.get_players(filter=f)
    req = httpx_mock.get_requests()[0]
    assert "x-fantasy-filter" in req.headers
    assert "kona_player_info" in str(req.url)


def test_get_free_agents_convenience(httpx_mock: HTTPXMock):
    httpx_mock.add_response(json={})
    with EspnFantasyBaseball(league_id=1, season_id=2026) as c:
        c.get_free_agents(limit=5, slot_ids=[14])
    req = httpx_mock.get_requests()[0]
    assert "kona_player_info" in str(req.url)
    assert "x-fantasy-filter" in req.headers
    # Filter must contain both sort specs — ESPN returns 400 otherwise.
    body = req.headers["x-fantasy-filter"]
    assert "sortPercOwned" in body
    assert "sortDraftRanks" in body


def test_team_names_are_not_shared_between_clients():
    def names(name: str) -> dict:
        body = {"teams": [{"id": 1, "name": name}]}
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))
        return actions._team_names(EspnFantasyBaseball(1, 2026, transport=transport))

    # A freed client's id is reused almost at once, so a cache keyed by id goes stale.
    assert [names(f"League {i}")[1] for i in range(20)] == [f"League {i}" for i in range(20)]


@pytest.fixture
def non_mocked_hosts() -> list[str]:
    return []  # deny all outbound
