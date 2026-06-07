"""Tests for the lineup optimizer (assignment, incumbency, diff)."""

from __future__ import annotations

from espn_fantasy_baseball.cli import optimize as opt
from espn_fantasy_baseball.models import Player

# 9 hitting slots (C,1B,2B,3B,SS,OF*3,UTIL) + 7 P
SLOT_COUNTS = {"0": 1, "1": 1, "2": 1, "3": 1, "4": 1, "5": 3, "12": 1, "13": 7,
               "16": 4, "17": 3}


def _p(pid, slots, team=1):
    return Player(id=pid, full_name=f"P{pid}", eligible_slots=slots, pro_team_id=team)


def test_expand_hitting_slots():
    assert opt.expand_hitting_slots(SLOT_COUNTS) == [0, 1, 2, 3, 4, 5, 5, 5, 12]
    assert opt.num_pitcher_slots(SLOT_COUNTS) == 7


def test_probable_starter_pulled_off_bench():
    # one bench pitcher is PROBABLE; an active pitcher is off — should swap
    starter = Player(id=1, eligible_slots=[13, 14], pro_team_id=1)  # active, off
    probable = Player(id=2, eligible_slots=[13, 14], pro_team_id=2)  # bench, probable
    probable.starter_status_by_pro_game = {"500": "PROBABLE"}
    index = {1: {"10": []}, 2: {"10": [{"id": 500, "homeProTeamId": 2, "awayProTeamId": 9}]}}
    current = {1: 13, 2: 16}
    target = opt.optimize_period([starter, probable], current, {"13": 1, "16": 4}, index, 10)
    assert target[2] == 13  # probable promoted to P
    assert target[1] == 16  # off pitcher benched


def test_incumbent_kept_over_equal_bench_player():
    # two hitters both play; incumbent should keep the slot (no churn)
    incumbent = _p(1, [2, 12], team=1)   # currently starting at 2B
    benched = _p(2, [2, 12], team=1)      # on bench, also plays
    index = {1: {"10": [{"id": 1, "homeProTeamId": 1, "awayProTeamId": 9}]}}
    current = {1: 2, 2: 16}
    counts = {"2": 1, "12": 1, "16": 4}
    target = opt.optimize_period([incumbent, benched], current, counts, index, 10)
    assert target[1] == 2          # incumbent stays at 2B
    assert target[2] in (12, 16)   # benched player not forced into 2B


def test_reliever_starts_over_non_probable_sp():
    # 1 P slot; an RP whose team plays must beat a non-probable SP whose team plays
    rp = Player(id=1, eligible_slots=[13, 15], pro_team_id=1)       # reliever, plays
    sp = Player(id=2, eligible_slots=[13, 14], pro_team_id=2)       # starter, NOT probable
    index = {
        1: {"10": [{"id": 100, "homeProTeamId": 1, "awayProTeamId": 9}]},
        2: {"10": [{"id": 200, "homeProTeamId": 2, "awayProTeamId": 9}]},
    }
    # neither has a PROBABLE entry; both teams play
    current = {1: 16, 2: 13}  # SP currently starting, RP benched
    target = opt.optimize_period([rp, sp], current, {"13": 1, "16": 4}, index, 10)
    assert target[1] == opt.P_SLOT   # reliever starts
    assert target[2] == opt.BENCH    # dead SP benched


def test_probable_sp_beats_reliever():
    probable_sp = Player(id=1, eligible_slots=[13, 14], pro_team_id=1)
    probable_sp.starter_status_by_pro_game = {"100": "PROBABLE"}
    rp = Player(id=2, eligible_slots=[13, 15], pro_team_id=2)
    index = {
        1: {"10": [{"id": 100, "homeProTeamId": 1, "awayProTeamId": 9}]},
        2: {"10": [{"id": 200, "homeProTeamId": 2, "awayProTeamId": 9}]},
    }
    target = opt.optimize_period([probable_sp, rp], {1: 16, 2: 16}, {"13": 1, "16": 4}, index, 10)
    assert target[1] == opt.P_SLOT  # probable starter wins the lone slot


def test_diff_moves_only_real_changes():
    current = {1: 16, 2: 2}
    target = {1: 2, 2: 16}
    moves = set(opt.diff_moves(current, target))
    assert moves == {(1, 16, 2), (2, 2, 16)}
    # no-op when unchanged
    assert opt.diff_moves({1: 2}, {1: 2}) == []


def test_exclude_from_start_benches_capped_pitcher():
    # two probable SPs, one P slot; excluding the better one forces it to bench
    sp1 = Player(id=1, eligible_slots=[13, 14], pro_team_id=1)
    sp1.starter_status_by_pro_game = {"100": "PROBABLE"}
    sp2 = Player(id=2, eligible_slots=[13, 14], pro_team_id=2)
    sp2.starter_status_by_pro_game = {"200": "PROBABLE"}
    index = {
        1: {"10": [{"id": 100, "homeProTeamId": 1, "awayProTeamId": 9}]},
        2: {"10": [{"id": 200, "homeProTeamId": 2, "awayProTeamId": 9}]},
    }
    current = {1: 13, 2: 16}
    target = opt.optimize_period(
        [sp1, sp2], current, {"13": 1, "16": 4}, index, 10, exclude_from_start={1}
    )
    assert target[1] == opt.BENCH   # capped out
    assert target[2] == opt.P_SLOT  # the other probable starts


def test_il_players_pinned():
    il_player = _p(1, [13, 14, 17], team=1)
    current = {1: 17}
    target = opt.optimize_period([il_player], current, {"13": 7, "17": 3}, {1: {}}, 10)
    assert target[1] == 17  # stays on IL
