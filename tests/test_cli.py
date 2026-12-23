"""The ``fb`` command from end to end, against the made-up league in ``demo.py``."""

from __future__ import annotations

import json

import httpx
import pytest

import demo

READS = [
    "whoami", "league", "teams", "standings", "roster --starts", "probables --free-agents",
    "optimize --days 3", "streamers", "matchup", "scoreboard", "schedule", "injuries",
    "trade-eval --send Plimpton --receive Halvorsen", "playoff-odds --sims 20",
    "freeagents --pos SP", "player Fennimore", "news Fennimore", "draft", "transactions", "season",
    "mlb 20260620",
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


@pytest.mark.parametrize("already_changed", [
    [],
    [(97, 111, 5), (97, 106, 16)],  # two outfielders already swapped from day 97 on
    [(98, 111, 5), (98, 106, 16)],
])
def test_apply_makes_the_previewed_changes(fb, league, already_changed):
    league.moves = already_changed
    preview = json.loads(fb("optimize", "--days", "3", "--json")[1])["periods"]
    _, out, _ = fb("optimize", "--days", "3", "--apply", "--yes")
    planned = {day["scoring_period_id"]: day["moves"] for day in preview if day["moves"]}
    sent = {
        body["scoringPeriodId"]: [
            [i["playerId"], i["fromLineupSlotId"], i["toLineupSlotId"]] for i in body["items"]]
        for body in league.posted
    }
    assert sent == planned
    # the result names what was changed on each day
    applied = out.split("Result")[1]
    for day in preview:
        assert all(change["name"] in applied for change in day["changes"])


def test_preview_adds_no_moves_to_a_day_that_is_already_right(fb, league):
    # day 96 needs changes, and day 97 already has the ones it needs
    league.moves = [(97, 110, 2), (97, 103, 16)]
    days = json.loads(fb("optimize", "--days", "2", "--json")[1])["periods"]
    assert len(days[0]["moves"]) == 4
    assert days[1]["moves"] == []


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


@pytest.mark.parametrize("command", [
    "move Farthingale 2B --dry-run",
    "move Farthingale 2B --yes",
    "add Halvorsen --drop Tillery --dry-run",
    "add Halvorsen --drop Tillery --yes",  # the made-up league refuses this one
    "trade --to 2 --send 101 --receive 204 --dry-run",
    "trade --to 2 --send 101 --receive 204 --yes",  # and this one
])
def test_writes_show_the_request_but_not_your_swid(fb, command):
    _, out, err = fb(*command.split())
    assert '"memberId": "<your SWID>"' in out
    assert demo.SWID.strip("{}") not in out + err


def test_failed_apply_exits_nonzero(fb, league, monkeypatch):
    monkeypatch.setattr(league, "_transaction", lambda body: httpx.Response(409, text="locked"))
    code, out, _ = fb("optimize", "--days", "1", "--apply", "--yes")
    assert code == 1
    assert "FAILED" in out


def test_apply_with_json_is_refused(fb, league):
    code, out, err = fb("optimize", "--apply", "--yes", "--json")
    assert (code, out) == (2, "")
    assert "--json" in err
    assert league.posted == []


def test_trade_eval_needs_every_player(fb):
    code, out, err = fb("trade-eval", "--send", "Plimpton", "--receive", "Ives")
    assert code == 1
    assert "Verdict" not in out
    assert "'Ives'" in err


def test_unknown_position_is_an_error(fb):
    with pytest.raises(SystemExit) as error:
        fb("freeagents", "--pos", "goalie")
    assert error.value.code == 2


@pytest.mark.parametrize(("respond", "message"), [
    (lambda request: httpx.Response(401, text="not signed in"), "ESPN API error: 401"),
    (lambda request: (_ for _ in ()).throw(httpx.ConnectError("no route")), "could not reach ESPN"),
])
@pytest.mark.parametrize("command", ["standings", "player Fennimore"])
def test_connection_problems_are_reported(fb, league, monkeypatch, respond, message, command):
    monkeypatch.setattr(league, "respond", respond)
    code, _, err = fb(*command.split())
    assert code == 1
    assert message in err


@pytest.mark.parametrize("command", [
    "playoff-odds --sims 0",
    "playoff-odds --sims -5",
    "optimize --days 0",
    "streamers --days -1",
    "trade-eval --send Plimpton",
    "trade --to 2 --send 101",
    "trade --to 2 --send Plimpton --receive 204",
])
def test_bad_arguments_are_refused(fb, league, command):
    with pytest.raises(SystemExit) as error:
        fb(*command.split())
    assert error.value.code == 2


def test_a_bid_needs_a_waiver_claim(fb, league):
    code, out, err = fb("add", "Halvorsen", "--bid", "12", "--dry-run")
    assert (code, out) == (2, "")
    assert "--waiver" in err


def test_no_playoff_odds_before_the_first_week_is_over(fb, league):
    for game in league.schedule:
        game["winner"] = "UNDECIDED"
    code, out, err = fb("playoff-odds")
    assert (code, out) == (1, "")
    assert "no finished weeks" in err
