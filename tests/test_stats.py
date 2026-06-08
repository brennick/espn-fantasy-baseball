"""Tests for stat-line extraction and the active-player filter."""

from __future__ import annotations

from espn_fantasy_baseball.cli import stats
from espn_fantasy_baseball.filters import FantasyFilter
from espn_fantasy_baseball.models import Player, PlayerStatEntry


def _hitter_with_splits() -> Player:
    # a partial split AND the canonical full-season entry (both split 0, source 0)
    partial = PlayerStatEntry(
        id="x", season_id=2026, scoring_period_id=70, stat_source_id=0,
        stat_split_type_id=0, applied_total=170.0,
        stats={"2": 0.28, "5": 10, "20": 33, "21": 35, "11": 1, "17": 0.36, "18": 0.84},
    )
    full = PlayerStatEntry(
        id="002026", season_id=2026, scoring_period_id=0, stat_source_id=0,
        stat_split_type_id=0, applied_total=394.0,
        stats={"2": 0.295, "5": 24, "20": 81, "21": 90, "11": 7, "17": 0.367, "18": 0.869},
    )
    return Player(id=1, full_name="Freddie Freeman", eligible_slots=[3, 12],
                  stats=[partial, full])


def test_hitter_line_uses_canonical_season_entry():
    line = stats.hitter_line(_hitter_with_splits())
    assert line["FPTS"] == 394.0          # not the 170 partial
    assert line["HR"] == 24
    assert line["R"] == 90 and line["RBI"] == 81
    assert round(line["OPS"], 3) == 0.869


def test_pitcher_line_decoded_ids():
    p = Player(id=2, full_name="A Pitcher", eligible_slots=[13, 14], stats=[
        PlayerStatEntry(
            id="002026", season_id=2026, scoring_period_id=0, stat_source_id=0,
            stat_split_type_id=0, applied_total=200.0,
            # 34=outs(189 -> 63 IP), 47=ERA, 41=WHIP, 48=K, 63=QS
            stats={"34": 189.0, "47": 3.50, "41": 1.10, "48": 70, "63": 8},
        )
    ])
    line = stats.pitcher_line(p)
    assert line["IP"] == 63.0 and line["ERA"] == 3.50
    assert line["K"] == 70 and line["QS"] == 8


def test_points_per_start_and_quality_are_scoring_aware():
    # projected: 240 fantasy points over 16 GS -> 15.0 pts/start (NOT ERA-based)
    p = Player(id=3, full_name="An Ace", eligible_slots=[13, 14], stats=[
        PlayerStatEntry(
            id="102026", season_id=2026, scoring_period_id=0, stat_source_id=1,
            stat_split_type_id=0, applied_total=240.0,
            stats={"33": 16.0, "47": 5.00, "48": 200},  # high ERA, but lots of points
        )
    ])
    assert stats.points_per_start(p) == 15.0
    # pitcher_quality uses points-per-start, so a high-ERA high-K arm still ranks well
    assert stats.pitcher_quality(p) == 15.0


def test_all_active_filter_serializes():
    header = FantasyFilter.all_active().to_header()
    assert "filterActive" in header and "true" in header.lower()
