"""The ``fb`` command from end to end, against the made-up league in ``demo.py``."""

from __future__ import annotations

import json

import pytest

READS = [
    "whoami", "league", "teams", "standings", "roster --starts", "probables --free-agents",
    "optimize --days 3", "streamers", "matchup", "scoreboard", "schedule", "injuries",
    "trade-eval --send Plimpton --receive Halvorsen", "playoff-odds --sims 20",
    "freeagents --pos SP", "player Fennimore", "news Fennimore", "draft", "transactions", "season",
]


@pytest.mark.parametrize("command", READS)
def test_read_commands(fb, league, command):
    code, out, err = fb(*command.split())
    assert (code, err) == (0, "")
    code, out, err = fb(*command.split(), "--json")
    assert (code, err) == (0, "")
    json.loads(out)
    assert league.posted == []


def test_optimize_is_a_preview_until_apply(fb, league):
    code, out, _ = fb("optimize", "--days", "3")
    assert code == 0
    assert "Cormac Delacruz-Hill     BE → P" in out  # starting that day, was on the bench
    assert "Nico Farthingale         BE → 2B" in out  # the regular's team is off
    # 13 are in the lineup, but one hitter is off and one pitcher is not starting that day
    assert "11 starters playing; probable SPs: Cormac Delacruz-Hill" in out
    assert "SP starts: 4 projected / 7 cap" in out
    assert "dry-run" in out
    assert league.posted == []


def test_applying_twice_changes_nothing_the_second_time(fb, league):
    code, out, _ = fb("optimize", "--days", "3", "--apply", "--yes")
    assert code == 0
    assert "FAILED" not in out
    assert {body["type"] for body in league.posted} == {"FUTURE_ROSTER"}
    applied = len(league.posted)

    code, out, _ = fb("optimize", "--days", "3", "--apply", "--yes")
    assert code == 0
    assert "Nothing to apply." in out
    assert len(league.posted) == applied


def test_writes_need_yes_when_nobody_can_answer(fb, league):
    code, _, err = fb("move", "Farthingale", "2B")
    assert code == 1
    assert "refusing to run a write without --yes" in err
    assert league.posted == []


def test_move_sends_the_previewed_request(fb, league):
    code, _, _ = fb("move", "Farthingale", "2B", "--dry-run")
    assert code == 0
    assert league.posted == []
    code, _, _ = fb("move", "Farthingale", "2B", "--yes")
    assert code == 0
    assert league.posted[0]["items"] == [
        {"playerId": 110, "type": "LINEUP", "fromLineupSlotId": 16, "toLineupSlotId": 2}
    ]


def test_ambiguous_name_lists_candidates(fb, league):
    code, _, err = fb("add", "Ives", "--yes")
    assert code == 1
    assert "Desmond Ives" in err and "Gideon Ives" in err
    assert league.posted == []


def test_roster_shows_the_requested_day(fb, league):
    fb("move", "Farthingale", "2B", "--period", "97", "--yes")

    def slot(*argv: str) -> str:
        roster = json.loads(fb("roster", "--json", *argv)[1])
        return next(e["slot"] for e in roster["entries"] if e["name"] == "Nico Farthingale")

    assert slot() == "BE"
    assert slot("--period", "97") == "2B"
    # and a move on that day starts from the slot he has then, not from today's
    fb("move", "Farthingale", "3B", "--period", "97", "--yes")
    assert league.posted[-1]["items"][0]["fromLineupSlotId"] == 2


def test_roster_starts_with_the_catcher_and_shows_injuries(fb):
    entries = json.loads(fb("roster", "--json")[1])["entries"]
    assert entries[0]["slot"] == "C"
    assert {e["name"]: e["inj"] for e in entries if e["inj"] != "ACTIVE"} == {
        "August Pellerin": "TEN_DAY_DL"
    }


def test_matchup_gives_the_margin_once(fb):
    assert "trails by 41.0 " in fb("matchup")[1]
