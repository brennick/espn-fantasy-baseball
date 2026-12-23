"""Tests for probable-starter resolution."""

from __future__ import annotations

from espn_fantasy_baseball.cli import probables
from espn_fantasy_baseball.cli.helpers import position_label
from espn_fantasy_baseball.models import Player


def test_is_pitcher_uses_eligibility():
    hitter = Player(id=1, full_name="Kyle Tucker", default_position_id=9,
                    eligible_slots=[10, 5, 12, 16, 17])
    pitcher = Player(id=2, full_name="Chris Sale", default_position_id=1,
                     eligible_slots=[13, 14, 16, 17])
    assert not probables.is_pitcher(hitter)
    assert probables.is_pitcher(pitcher)
    assert (position_label(9), position_label(1), position_label(11)) == ("RF", "SP", "RP")


def test_starter_status_maps_game_to_probable():
    index = {12: {"76": [{"id": 999, "homeProTeamId": 1, "awayProTeamId": 12}]}}
    p = Player(id=2, full_name="Emerson Hancock", pro_team_id=12,
               eligible_slots=[13, 14], starter_status_by_pro_game={"999": "PROBABLE"})
    st = probables.starter_status(p, index, 76)
    assert st["status"] == "PROBABLE"
    assert st["plays"] is True
    assert st["opponent"] == "@ Bal"  # away team -> @
    assert probables.status_badge(st["status"], st["plays"]) == "P"


def test_starter_status_team_off():
    index = {12: {"76": []}}  # no game that period
    p = Player(id=2, pro_team_id=12, eligible_slots=[13, 14])
    st = probables.starter_status(p, index, 76)
    assert st["status"] is None and st["plays"] is False
    assert probables.status_badge(st["status"], st["plays"]) == "off"


def test_status_badge_notstarting():
    assert probables.status_badge("NOTSTARTING", True) == "NS"
    assert probables.status_badge(None, True) == ""  # plays, no starter signal


def test_doubleheader_uses_the_game_he_starts():
    index = {12: {"76": [{"id": 1, "homeProTeamId": 12, "awayProTeamId": 1},
                         {"id": 2, "homeProTeamId": 12, "awayProTeamId": 1}]}}
    p = Player(id=2, pro_team_id=12, eligible_slots=[13, 14],
               starter_status_by_pro_game={"2": "PROBABLE"})
    st = probables.starter_status(p, index, 76)
    assert (st["status"], st["game_id"]) == ("PROBABLE", 2)
