"""Probable-starter resolution.

ESPN encodes probable starters as ``player.starterStatusByProGame``: a map of
``{pro_game_id: "PROBABLE" | "NOTSTARTING"}``. To know whether a pitcher starts
on a given day you must map (pro_team, scoring_period) → that day's pro game id,
which comes from ``proTeamSchedules`` (`proGamesByScoringPeriod`). This is the
data behind the **"P"** badge in ESPN's web UI.
"""

from __future__ import annotations

from typing import Any

from espn_fantasy_baseball.client import EspnFantasyBaseball
from espn_fantasy_baseball.constants import MLB_TEAM_ABBREVS
from espn_fantasy_baseball.models import Player

# Lineup slots that only pitchers are eligible for: P / SP / RP.
# (default_position_id is unreliable for FLB — e.g. id 9 is an outfielder, not SP —
# so eligibility is the trustworthy pitcher signal.)
PITCHER_SLOTS = {13, 14, 15}

PROBABLE = "PROBABLE"
NOTSTARTING = "NOTSTARTING"


def build_game_index(client: EspnFantasyBaseball) -> dict[int, dict[str, list[dict]]]:
    """Map ``pro_team_id -> {scoring_period_str: [game dict, ...]}`` for the season."""
    sched = client.get_pro_team_schedules()
    return {t.id: (t.pro_games_by_scoring_period or {}) for t in sched.teams if t.id is not None}


def team_games(
    index: dict[int, dict[str, list[dict]]], pro_team_id: int | None, scoring_period_id: int
) -> list[dict]:
    """The games a team plays in a scoring period: none on a day off, two in a doubleheader."""
    if pro_team_id is None:
        return []
    return (index.get(pro_team_id) or {}).get(str(scoring_period_id)) or []


def is_pitcher(player: Player) -> bool:
    return bool(set(player.eligible_slots or []) & PITCHER_SLOTS)


def opponent_abbr(game: dict, pro_team_id: int | None) -> str:
    if not game:
        return ""
    opp = game.get("awayProTeamId") if game.get("homeProTeamId") == pro_team_id else game.get(
        "homeProTeamId"
    )
    home = game.get("homeProTeamId") == pro_team_id
    arrow = "vs" if home else "@"
    return f"{arrow} {MLB_TEAM_ABBREVS.get(opp, '?')}"


def starter_status(
    player: Player,
    index: dict[int, dict[str, list[dict]]],
    scoring_period_id: int,
) -> dict[str, Any]:
    """Resolve a pitcher's start status for a scoring period.

    Returns ``{"status", "opponent", "game_id", "plays"}`` where ``status`` is
    "PROBABLE", "NOTSTARTING", or None (team off / not a tracked starter).
    """
    games = team_games(index, player.pro_team_id, scoring_period_id)
    if not games:
        return {"status": None, "opponent": "", "game_id": None, "plays": False}
    statuses = player.starter_status_by_pro_game or {}
    # in a doubleheader, report the game he starts
    game = next((g for g in games if statuses.get(str(g.get("id"))) == PROBABLE), games[0])
    return {
        "status": statuses.get(str(game.get("id"))),
        "opponent": opponent_abbr(game, player.pro_team_id),
        "game_id": game.get("id"),
        "plays": True,
    }


def status_badge(status: str | None, plays: bool) -> str:
    """Short display token for tables: P (probable), -- (off), · (plays, not starting)."""
    if not plays:
        return "off"
    if status == PROBABLE:
        return "P"
    if status == NOTSTARTING:
        return "NS"
    return ""  # plays but no starter signal (relievers / position players)
