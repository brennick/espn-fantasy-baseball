"""Tests for playoff-odds simulation."""

from __future__ import annotations

import httpx

from espn_fantasy_baseball.cli import actions
from espn_fantasy_baseball.client import EspnFantasyBaseball

# A 2-team league, top-1 makes playoffs. Team 1 scored 300 and won; team 2 scored
# 100 and lost. One matchup remains — team 1 should make it ~always.
_LEAGUE = {
    "settings": {"scheduleSettings": {"playoffTeamCount": 1}},
    "status": {"currentMatchupPeriod": 1},
    "teams": [
        {"id": 1, "name": "Strong",
         "record": {"overall": {"wins": 1, "losses": 0, "ties": 0, "pointsFor": 300.0}}},
        {"id": 2, "name": "Weak",
         "record": {"overall": {"wins": 0, "losses": 1, "ties": 0, "pointsFor": 100.0}}},
    ],
    "schedule": [
        {"matchupPeriodId": 1, "winner": "HOME",
         "home": {"teamId": 1, "totalPoints": 300.0},
         "away": {"teamId": 2, "totalPoints": 100.0}},
        {"matchupPeriodId": 2, "winner": "UNDECIDED",
         "home": {"teamId": 1}, "away": {"teamId": 2}},
    ],
}


def _client() -> EspnFantasyBaseball:
    return EspnFantasyBaseball(
        1, 2026, transport=httpx.MockTransport(lambda req: httpx.Response(200, json=_LEAGUE))
    )


def test_playoff_odds_structure_and_discrimination():
    data = actions.playoff_odds(_client(), sims=500)
    assert data["playoff_spots"] == 1
    assert data["remaining_matchups"] == 1
    pct = {t["team"]: t["playoff_pct"] for t in data["teams"]}
    assert 0 <= pct["Weak"] <= 100 and 0 <= pct["Strong"] <= 100
    assert pct["Strong"] > 95          # dominant team almost always makes it
    assert pct["Strong"] > pct["Weak"]
    # results are sorted by playoff %
    assert data["teams"][0]["playoff_pct"] >= data["teams"][-1]["playoff_pct"]
