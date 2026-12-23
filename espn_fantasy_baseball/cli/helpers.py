"""Shared lookup/formatting helpers used by the action layer."""

from __future__ import annotations

from typing import Any

from espn_fantasy_baseball.client import EspnFantasyBaseball
from espn_fantasy_baseball.constants import (
    LINEUP_SLOT_LABELS,
    MLB_TEAM_ABBREVS,
    POSITION_LABELS,
)
from espn_fantasy_baseball.models import RosterEntry, Team

# Slot ids that count as "active" (not bench/IL) — used to flag starters.
BENCH_SLOT = 16
IL_SLOT = 17

# name -> lineup slot id, for `fb start/bench/move` targets
SLOT_BY_NAME: dict[str, int] = {
    "c": 0, "1b": 1, "2b": 2, "3b": 3, "ss": 4, "of": 5,
    "mi": 6, "ci": 7, "lf": 8, "cf": 9, "rf": 10,
    "dh": 11, "util": 12, "u": 12, "p": 13, "sp": 14, "rp": 15,
    "be": 16, "bench": 16, "bn": 16, "il": 17, "ir": 17,
}


def slot_label(slot_id: int | None) -> str:
    return LINEUP_SLOT_LABELS.get(slot_id if slot_id is not None else -1, "?")


def team_abbr(pro_team_id: int | None) -> str:
    return MLB_TEAM_ABBREVS.get(pro_team_id if pro_team_id is not None else -1, "?")


def position_label(position_id: int | None) -> str:
    return POSITION_LABELS.get(position_id if position_id is not None else -1, "?")


def team_label(team: Team) -> str:
    name = team.name or team.abbrev or f"Team {team.id}"
    return name.strip()


def find_team(teams: list[Team], team_id: int) -> Team | None:
    return next((t for t in teams if t.id == team_id), None)


def entry_player(entry: RosterEntry):
    ppe = entry.player_pool_entry
    return ppe.player if ppe else None


def entry_row(entry: RosterEntry) -> dict[str, Any]:
    """Flatten a roster entry into display-ready fields."""
    p = entry_player(entry)
    return {
        "slot": slot_label(entry.lineup_slot_id),
        "slot_id": entry.lineup_slot_id,
        "player_id": p.id if p else entry.player_id,
        "name": (p.full_name if p else None) or "?",
        "team": team_abbr(p.pro_team_id if p else None),
        "pos": position_label(p.default_position_id if p else None),
        # the entry has its own injury status, but it says NORMAL even for players on the IL
        "inj": (p.injury_status if p else None) or entry.injury_status or "",
        "starting": entry.lineup_slot_id not in (BENCH_SLOT, IL_SLOT),
    }


class Resolution:
    """Outcome of resolving a player query.

    Exactly one of these is true:
      - ``found``: a single unambiguous match (``player_id`` / ``name`` set).
      - ``ambiguous``: multiple matches (``candidates`` lists them) — callers
        should refuse to act and show the candidates rather than guess.
      - neither: no match at all.
    """

    def __init__(self, query: str, candidates: list[dict[str, Any]]):
        self.query = query
        self.candidates = candidates

    @property
    def found(self) -> bool:
        return len(self.candidates) == 1

    @property
    def ambiguous(self) -> bool:
        return len(self.candidates) > 1

    @property
    def player_id(self) -> int | None:
        return self.candidates[0]["player_id"] if self.found else None

    @property
    def name(self) -> str:
        return self.candidates[0]["name"] if self.found else self.query


def _match_rows(rows: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    """Match rows (each with player_id/name) by id, then exact name, then substring."""
    if query.isdigit():
        pid = int(query)
        return [r for r in rows if r["player_id"] == pid]
    q = query.strip().lower()
    exact = [r for r in rows if (r["name"] or "").lower() == q]
    if exact:
        return exact
    return [r for r in rows if q in (r["name"] or "").lower()]


def resolve_player_in_roster(team: Team, query: str) -> Resolution:
    """Resolve a player query against a team's roster, failing loud on ambiguity."""
    entries = team.roster.entries if team.roster and team.roster.entries else []
    rows = [entry_row(e) for e in entries]
    return Resolution(query, _match_rows(rows, query))


def resolve_player(client: EspnFantasyBaseball, query: str) -> Resolution:
    """Resolve a player query against the global player index, failing loud on ambiguity.

    Integers are taken as ids directly. Names match exact-first, then substring.
    """
    if query.isdigit():
        return Resolution(query, [{"player_id": int(query), "name": query}])
    try:
        index = client.get_all_players()
    except Exception:
        return Resolution(query, [])
    rows = [
        {"player_id": e.get("id"), "name": e.get("fullName") or e.get("name") or ""}
        for e in index
        if isinstance(e, dict) and e.get("id") is not None
    ]
    matches = _match_rows(rows, query)
    # cap absurdly long substring hits so the candidate list stays useful
    return Resolution(query, matches[:25])


def resolve_player_id(client: EspnFantasyBaseball, query: str) -> tuple[int | None, str]:
    """Back-compat convenience: best single match or (None, query)."""
    res = resolve_player(client, query)
    return (res.player_id, res.name) if res.found else (None, query)
