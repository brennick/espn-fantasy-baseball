"""Extract headline stat lines and league settings the optimizer cares about.

ESPN stores each player's stats as a list of entries distinguished by
``statSourceId`` (0 = real, 1 = projected) and ``statSplitTypeId`` (0 = season).
The values are a ``{statId: value}`` dict — see ``constants`` for the ids.
"""

from __future__ import annotations

from typing import Any

from espn_fantasy_baseball.client import EspnFantasyBaseball
from espn_fantasy_baseball.constants import (
    STAT_AVG,
    STAT_ERA,
    STAT_GS,
    STAT_HR,
    STAT_K,
    STAT_OBP,
    STAT_OPS,
    STAT_OUTS,
    STAT_QS,
    STAT_R,
    STAT_RBI,
    STAT_SB,
    STAT_WHIP,
)
from espn_fantasy_baseball.models import Player

SEASON_SPLIT = 0
REAL = 0
PROJECTED = 1


def _season_entry(player: Player, source_id: int):
    """The full-season cumulative stat entry for a source (real=0, projected=1).

    The player-card view can return several season-split entries (e.g. a partial
    alongside the full season). The cumulative one has the canonical id
    ``"00<season>"`` (real) / ``"10<season>"`` (projected); prefer it, then a
    scoring-period-0 entry, else the last match.
    """
    prefix = "00" if source_id == REAL else "10"
    candidates = [
        s for s in player.stats or []
        if s.stat_split_type_id == SEASON_SPLIT and s.stat_source_id == source_id
    ]
    for s in candidates:
        if s.id and s.season_id and s.id == f"{prefix}{s.season_id}":
            return s
    for s in candidates:
        if s.scoring_period_id == 0 and s.stats:
            return s
    return candidates[-1] if candidates else None


def _stat_dict(player: Player, source_id: int) -> dict | None:
    entry = _season_entry(player, source_id)
    return entry.stats if entry and entry.stats else None


def _applied_total(player: Player, source_id: int) -> float | None:
    entry = _season_entry(player, source_id)
    return entry.applied_total if entry else None


def fantasy_points(player: Player, *, projected: bool = False) -> float | None:
    """Season fantasy points (the headline number in a points league)."""
    return _applied_total(player, PROJECTED if projected else REAL)


def hitter_line(player: Player, *, projected: bool = False) -> dict[str, Any] | None:
    """Return ``{FPTS, AVG, OBP, OPS, HR, R, RBI, SB}`` for a hitter."""
    d = _stat_dict(player, PROJECTED if projected else REAL)
    if not d:
        return None
    return {
        "FPTS": fantasy_points(player, projected=projected),
        "AVG": d.get(str(STAT_AVG)),
        "OBP": d.get(str(STAT_OBP)),
        "OPS": d.get(str(STAT_OPS)),
        "HR": int(d.get(str(STAT_HR), 0)),
        "R": int(d.get(str(STAT_R), 0)),
        "RBI": int(d.get(str(STAT_RBI), 0)),
        "SB": int(d.get(str(STAT_SB), 0)),
    }


def pitcher_line(player: Player, *, projected: bool = False) -> dict[str, Any] | None:
    """Return ``{ERA, WHIP, K, QS, IP}`` for a pitcher (season real or projected)."""
    d = _stat_dict(player, PROJECTED if projected else REAL)
    if not d:
        return None
    outs = d.get(str(STAT_OUTS))
    return {
        "ERA": d.get(str(STAT_ERA)),
        "WHIP": d.get(str(STAT_WHIP)),
        "K": int(d.get(str(STAT_K), 0)),
        "QS": int(d.get(str(STAT_QS), 0)),
        "IP": round(outs / 3, 1) if outs else 0.0,
    }


def points_per_start(player: Player) -> float | None:
    """Projected fantasy points per start (projected FPTS ÷ projected games started).

    The right value metric for starters under a games-started cap: you get a fixed
    number of starts, so what matters is points *per* start, not season volume.
    Returns None for relievers / when GS is unavailable.
    """
    fpts = fantasy_points(player, projected=True)
    d = _stat_dict(player, PROJECTED)
    gs = d.get(str(STAT_GS)) if d else None
    if fpts is None or not gs:
        return None
    return fpts / gs


def pitcher_quality(player: Player) -> float:
    """Higher-is-better value for ranking a pitcher's starts under the cap.

    Uses league-scored fantasy points per start (NOT ERA — ERA isn't a scoring
    category; appliedTotal already bakes in the league's K/QS/ER/etc. weights).
    Falls back to projected then season fantasy points when GS is unavailable.
    """
    pps = points_per_start(player)
    if pps is not None:
        return pps
    fp = fantasy_points(player, projected=True)
    if fp is None:
        fp = fantasy_points(player)
    return float(fp) if fp is not None else 0.0


def start_cap(client: EspnFantasyBaseball, *, week_len: int = 7) -> int | None:
    """The max starting-pitcher starts allowed per matchup week, from settings.

    ESPN encodes it in ``lineupSlotStatLimits`` as a per-scoring-period rate on
    statId 33 (GS); the weekly cap is that rate times the days in the week (MLB
    weeks are Mon-Sun = 7). Returns None if the league sets no such limit.
    """
    rs = client.get_settings().settings.roster_settings
    limits = rs.lineup_slot_stat_limits or {}
    for entry in limits.values():
        if isinstance(entry, dict) and entry.get("statId") == STAT_GS:
            val = entry.get("limitValue")
            if val is not None:
                return round(val * week_len)
    return None
