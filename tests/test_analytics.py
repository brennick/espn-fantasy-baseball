"""Tests for playoff-odds simulation."""

from __future__ import annotations

import httpx
import pytest

from espn_fantasy_baseball.cli import actions
from espn_fantasy_baseball.client import EspnFantasyBaseball


def _side(team: int, points: float, days: range | None) -> dict:
    side = {"teamId": team, "totalPoints": points}
    if days is not None:
        side["pointsByScoringPeriod"] = {str(day): 1.0 for day in days}
    return side


def _game(week, home, away, winner="UNDECIDED", *, days=None, tier="NONE") -> dict:
    """``home`` and ``away`` are (team id, points) pairs."""
    return {"matchupPeriodId": week, "winner": winner, "playoffTierType": tier,
            "home": _side(*home, days), "away": _side(*away, days)}


def _odds(standings, schedule, *, week, today=1, spots=1, sims=500) -> dict:
    """Playoff odds for ``standings``: {team id: (wins, losses, points for)}."""
    body = {
        "settings": {"scheduleSettings": {"playoffTeamCount": spots}},
        "status": {"currentMatchupPeriod": week, "latestScoringPeriod": today},
        "teams": [
            {"id": team, "name": f"T{team}",
             "record": {"overall": {"wins": w, "losses": lo, "ties": 0, "pointsFor": pf}}}
            for team, (w, lo, pf) in standings.items()
        ],
        "schedule": schedule,
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=body))
    data = actions.playoff_odds(EspnFantasyBaseball(1, 2026, transport=transport), sims=sims)
    data["pct"] = {int(t["team"][1:]): t["playoff_pct"] for t in data["teams"]}
    return data


def test_stronger_team_is_favoured():
    data = _odds(
        {1: (1, 0, 300.0), 2: (0, 1, 100.0)},
        [_game(1, (1, 300.0), (2, 100.0), "HOME"), _game(2, (1, 0.0), (2, 0.0))],
        week=1,
    )
    assert data["playoff_spots"] == 1
    assert data["remaining_matchups"] == 1
    assert data["pct"][1] > 95
    assert data["teams"][0]["team"] == "T1"  # sorted by odds


# Both teams are 1-1 and average 250 points a week. Team 2 has scored more overall.
LEVEL = {1: (1, 1, 500.0), 2: (1, 1, 520.0)}
LEVEL_WEEKS = [
    _game(1, (1, 300.0), (2, 200.0), "HOME"),
    _game(2, (1, 200.0), (2, 300.0), "AWAY"),
]


def test_week_in_progress_counts_the_points_already_scored():
    # six of the seven days are final and team 1 leads by 190
    game = _game(3, (1, 220.0), (2, 30.0), days=range(15, 21))
    data = _odds(LEVEL, [*LEVEL_WEEKS, game], week=3, today=21)
    assert data["remaining_matchups"] == 1
    assert data["pct"][1] > 95


def test_week_in_progress_simulates_only_the_days_left():
    # the same 40 point lead is worth more with one day left than with six
    early = _game(3, (1, 60.0), (2, 20.0), days=range(15, 17))
    late = _game(3, (1, 60.0), (2, 20.0), days=range(15, 22))
    early_pct = _odds(LEVEL, [*LEVEL_WEEKS, early], week=3, today=16, sims=4000)["pct"][1]
    late_pct = _odds(LEVEL, [*LEVEL_WEEKS, late], week=3, today=21, sims=4000)["pct"][1]
    assert 60 < early_pct < 85
    assert 90 < late_pct < 97


def test_points_already_in_the_standings_are_not_added_twice():
    # The last week is over but not yet final. Teams 1 and 3 both end 1-1, and team 3 has scored
    # more (150 to 100), so it takes the second spot.
    week = range(8, 15)
    data = _odds(
        {1: (0, 1, 100.0), 2: (1, 0, 65.0), 3: (1, 0, 150.0), 4: (0, 1, 10.0)},
        [
            _game(1, (3, 150.0), (4, 10.0), "HOME"),
            _game(1, (1, 0.0), (2, 5.0), "AWAY"),
            _game(2, (1, 100.0), (4, 0.0), days=week),
            _game(2, (2, 60.0), (3, 0.0), days=week),
        ],
        week=2, today=15, spots=2,
    )
    assert data["pct"] == {1: 0.0, 2: 100.0, 3: 100.0, 4: 0.0}


@pytest.mark.parametrize("winner", ["UNDECIDED", "AWAY"])
def test_playoff_rounds_do_not_count(winner):
    # The regular season is over and team 1 finished first. A playoff round is on the schedule.
    data = _odds(
        {1: (2, 0, 600.0), 2: (1, 1, 200.0)},
        [
            _game(1, (1, 300.0), (2, 100.0), "HOME"),
            _game(2, (1, 300.0), (2, 100.0), "HOME"),
            _game(3, (1, 0.0), (2, 900.0), winner, tier="WINNERS_BRACKET"),
            _game(4, (1, 0.0), (2, 0.0), tier="WINNERS_BRACKET"),
        ],
        week=2,
    )
    assert data["remaining_matchups"] == 0
    assert data["pct"] == {1: 100.0, 2: 0.0}
    assert {t["team"]: t["avg_pts"] for t in data["teams"]} == {"T1": 300.0, "T2": 100.0}
