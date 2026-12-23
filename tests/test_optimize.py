"""Tests for the lineup optimizer (assignment, incumbency, diff)."""

from __future__ import annotations

import demo
from espn_fantasy_baseball.cli import actions
from espn_fantasy_baseball.cli import optimize as opt
from espn_fantasy_baseball.models import Player

# 9 hitting slots (C,1B,2B,3B,SS,OF*3,UTIL) + 7 P
SLOT_COUNTS = {"0": 1, "1": 1, "2": 1, "3": 1, "4": 1, "5": 3, "12": 1, "13": 7,
               "16": 4, "17": 3}


def _p(pid, slots, team=1):
    return Player(id=pid, full_name=f"P{pid}", eligible_slots=slots, pro_team_id=team)


def test_expand_hitting_slots():
    assert opt.expand_hitting_slots(SLOT_COUNTS) == [0, 1, 2, 3, 4, 5, 5, 5, 12]
    assert opt.expand_pitching_slots(SLOT_COUNTS) == [13] * 7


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
    assert target[1] == 13   # reliever starts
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
    assert target[1] == 13  # probable starter wins the lone slot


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
    assert target[2] == 13  # the other probable starts


def test_il_players_pinned():
    il_player = _p(1, [13, 14, 17], team=1)
    current = {1: 17}
    target = opt.optimize_period([il_player], current, {"13": 7, "17": 3}, {1: {}}, 10)
    assert target[1] == 17  # stays on IL


# Two MLB teams, 1 and 2, that both play on day 10.
BOTH_PLAY = {
    1: {"10": [{"id": 100, "homeProTeamId": 1, "awayProTeamId": 9}]},
    2: {"10": [{"id": 200, "homeProTeamId": 2, "awayProTeamId": 8}]},
}


def test_leagues_with_separate_sp_and_rp_slots():
    counts = {"0": 1, "13": 1, "14": 2, "15": 1, "16": 4}
    pitchers = [
        Player(id=1, eligible_slots=[13, 14], pro_team_id=1),  # in SP, not starting
        Player(id=2, eligible_slots=[13, 14], pro_team_id=1),  # in SP, not starting
        Player(id=3, eligible_slots=[13, 15], pro_team_id=1),  # in RP
        Player(id=4, eligible_slots=[13, 15], pro_team_id=2),  # in P
        Player(id=5, eligible_slots=[13, 14], pro_team_id=2,   # on the bench, starting
               starter_status_by_pro_game={"200": "PROBABLE"}),
    ]
    current = {1: 14, 2: 14, 3: 15, 4: 13, 5: 16}
    target = opt.optimize_period(pitchers, current, counts, BOTH_PLAY, 10)
    assert target[5] == 14                         # the starter takes an SP slot
    assert (target[3], target[4]) == (15, 13)      # both relievers stay where they were
    assert sorted((target[1], target[2])) == [14, 16]


def test_injured_starter_gives_way_to_a_healthy_bench_player():
    hurt = _p(1, [2, 12])
    hurt.injury_status = "FIFTEEN_DAY_DL"
    healthy = _p(2, [2, 12])
    target = opt.optimize_period([hurt, healthy], {1: 2, 2: 16}, {"2": 1, "16": 4}, BOTH_PLAY, 10)
    assert target == {1: opt.BENCH, 2: 2}
    # questionable players still count as playing
    hurt.injury_status = "DAY_TO_DAY"
    target = opt.optimize_period([hurt, healthy], {1: 2, 2: 16}, {"2": 1, "16": 4}, BOTH_PLAY, 10)
    assert target == {1: 2, 2: opt.BENCH}


def test_two_way_player_bats_unless_he_is_starting():
    counts = {"12": 1, "13": 1, "16": 4}
    two_way = Player(id=1, eligible_slots=[11, 12, 13, 14], pro_team_id=1)
    reliever = Player(id=2, eligible_slots=[13, 15], pro_team_id=2)
    players, current = [two_way, reliever], {1: 12, 2: 13}
    assert opt.optimize_period(players, current, counts, BOTH_PLAY, 10) == {1: 12, 2: 13}

    two_way.starter_status_by_pro_game = {"100": "PROBABLE"}
    target = opt.optimize_period(players, current, counts, BOTH_PLAY, 10)
    assert target == {1: 13, 2: opt.BENCH}
    # over the limit on starts, he can still bat
    target = opt.optimize_period(
        players, current, counts, BOTH_PLAY, 10, exclude_from_start={1})
    assert target == {1: 12, 2: 13}


def test_start_cap_keeps_the_best_starts_by_points_per_start(league, monkeypatch):
    # a cap of 2 over days 96 to 98, when four of our starters are due to pitch
    monkeypatch.setattr(demo, "STARTS_PER_DAY", 2 / 7)
    plan = actions.optimize_week(league.client(), demo.MY_TEAM, days=3)
    assert (plan["start_cap"], plan["projected_starts"]) == (2, 4)
    started = [name for day in plan["periods"] for name in day["probable_sp_started"]]
    by_value = sorted(
        (p for p in demo.PLAYERS if p.slot is not None and set(p.starts) & {96, 97, 98}),
        key=lambda p: -p.projected / (p.projected // 14),
    )
    assert sorted(started) == sorted(p.name for p in by_value[:2])


def test_pitcher_on_the_il_does_not_use_up_a_start(league, monkeypatch):
    monkeypatch.setattr(demo, "STARTS_PER_DAY", 4 / 7)
    ace = demo.DemoPlayer(130, "Ozias Pemberton", "Phi", (13, 14), 700, slot=17, starts=(96,))
    monkeypatch.setattr(demo, "PLAYERS", [*demo.PLAYERS, ace])
    plan = actions.optimize_week(league.client(), demo.MY_TEAM, days=3)
    assert (plan["start_cap"], plan["projected_starts"]) == (4, 4)
    assert sum(len(day["probable_sp_started"]) for day in plan["periods"]) == 4
