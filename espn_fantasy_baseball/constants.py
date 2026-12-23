"""
ID → name maps used across the ESPN Fantasy Baseball API.

ESPN encodes almost everything as integer IDs. These maps decode them.
Missing keys are normal — ESPN adds new IDs over time; unknown IDs return None.
"""

from __future__ import annotations

from enum import IntEnum

BASE_URL = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/flb"
SITE_API_BASE = "https://site.api.espn.com/apis"
GAME_ID = "flb"


class LineupSlot(IntEnum):
    """FLB lineup-slot IDs. `lineupSlotId` on roster entries, `filterSlotIds` in filters."""

    C = 0
    FIRST_BASE = 1
    SECOND_BASE = 2
    THIRD_BASE = 3
    SHORTSTOP = 4
    OUTFIELD = 5
    MIDDLE_INFIELD = 6
    CORNER_INFIELD = 7
    LEFT_FIELD = 8
    CENTER_FIELD = 9
    RIGHT_FIELD = 10
    DH = 11
    UTIL = 12
    PITCHER = 13
    STARTING_PITCHER = 14
    RELIEF_PITCHER = 15
    BENCH = 16
    INJURED = 17
    INFIELD = 19


LINEUP_SLOT_LABELS: dict[int, str] = {
    0: "C", 1: "1B", 2: "2B", 3: "3B", 4: "SS", 5: "OF",
    6: "2B/SS", 7: "1B/3B", 8: "LF", 9: "CF", 10: "RF",
    11: "DH", 12: "UTIL", 13: "P", 14: "SP", 15: "RP",
    16: "BE", 17: "IL", 18: "NA", 19: "IF", 21: "INV",
}


POSITION_LABELS: dict[int, str] = {
    1: "SP", 2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS",
    7: "OF", 8: "DH", 9: "SP", 10: "RP", 11: "SP/RP",
}


class StatSourceId(IntEnum):
    REAL = 0
    PROJECTED = 1


class StatSplitType(IntEnum):
    SEASON = 0
    LAST_7 = 1
    LAST_15 = 2
    LAST_30 = 3


# `player.injuryStatus` values that mean he won't play. Players who are DAY_TO_DAY,
# QUESTIONABLE, DOUBTFUL or PROBABLE still might. ESPN writes "DL" where MLB now says IL.
UNAVAILABLE_INJURY_STATUSES = frozenset({
    "OUT", "SEVEN_DAY_DL", "TEN_DAY_DL", "FIFTEEN_DAY_DL", "SIXTY_DAY_DL", "INJURY_RESERVE",
    "SUSPENSION", "BEREAVEMENT", "PATERNITY", "RESERVE_RETIRED",
})


# Verified against live FLB response bodies (2026). The previously-shipped map had
# TB/SLG/OBP/OPS/R/RBI/K mislabeled; these are corrected (some counting-stat ids
# are inferred from the league's scoring weights).
BATTING_STAT_LABELS: dict[int, str] = {
    0: "AB", 1: "H", 2: "AVG", 3: "2B", 4: "3B", 5: "HR",
    7: "BB", 8: "TB", 9: "SLG", 11: "SB", 17: "OBP", 18: "OPS",
    20: "RBI", 21: "R", 27: "K",
}

# Batting stat ids for a hitter's headline line.
STAT_AVG = 2
STAT_HR = 5
STAT_SB = 11
STAT_OBP = 17
STAT_OPS = 18
STAT_RBI = 20
STAT_R = 21

# Verified against live FLB response bodies (2026). Note stat 34 is OUTS
# recorded — innings pitched is OUTS/3. The previously-shipped map had ERA/HR/ER
# mislabeled; these are the corrected ids.
PITCHING_STAT_LABELS: dict[int, str] = {
    32: "GP", 33: "GS", 34: "OUTS", 35: "BF", 36: "P",
    37: "H", 38: "OBA", 39: "BB", 40: "IBB", 41: "WHIP",
    42: "HBP", 45: "ER", 46: "HR", 47: "ERA", 48: "K",
    53: "W", 54: "L", 55: "WPCT", 56: "SV", 57: "SVO",
    58: "BS", 59: "HLD", 63: "QS", 82: "K/BB",
}

# Stat ids needed to compute a pitcher's headline line.
STAT_OUTS = 34
STAT_WHIP = 41
STAT_ER = 45
STAT_ERA = 47
STAT_K = 48
STAT_W = 53
STAT_QS = 63
STAT_GS = 33  # games started — what the SP-start cap limits

STAT_LABELS: dict[int, str] = {**BATTING_STAT_LABELS, **PITCHING_STAT_LABELS}


def resolve_stat(stat_id: int | str) -> str | None:
    """Map a numeric stat ID to its short label. Returns None if unknown."""
    try:
        return STAT_LABELS.get(int(stat_id))
    except (TypeError, ValueError):
        return None


MLB_TEAM_ABBREVS: dict[int, str] = {
    0: "FA", 1: "Bal", 2: "Bos", 3: "LAA", 4: "ChW", 5: "Cle",
    6: "Det", 7: "KC", 8: "Mil", 9: "Min", 10: "NYY", 11: "Ath",
    12: "Sea", 13: "Tex", 14: "Tor", 15: "Atl", 16: "ChC",
    17: "Cin", 18: "Hou", 19: "LAD", 20: "Wsh", 21: "NYM",
    22: "Phi", 23: "Pit", 24: "StL", 25: "SD", 26: "SF",
    27: "Col", 28: "Mia", 29: "Ari", 30: "TB",
}


MATCHUP_WINNER = ("HOME", "AWAY", "TIE", "UNDECIDED")
SCORING_TYPE = ("H2H_POINTS", "H2H_CATEGORY", "ROTO", "H2H_MOST_CATEGORIES")
