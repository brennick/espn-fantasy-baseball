"""Models against ESPN-shaped responses: the made-up league, and real captures if you have any."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from espn_fantasy_baseball import LeagueEnvelope, ProTeamSchedules, SeasonGameState
from espn_fantasy_baseball.constants import MLB_TEAM_ABBREVS, resolve_stat
from espn_fantasy_baseball.filters import FantasyFilter

ALL_VIEWS = {"mSettings", "mTeam", "mRoster", "mMatchupScore", "mDraftDetail"}
CAPTURES = sorted((Path(__file__).parent / "fixtures").glob("lm_api_reads*.json"))


@pytest.fixture
def envelope(league) -> LeagueEnvelope:
    return LeagueEnvelope.model_validate(league.league(ALL_VIEWS))


def test_league_envelope(envelope):
    assert envelope.season_id == 2026
    assert envelope.status and envelope.status.is_active is True
    assert envelope.teams and len(envelope.teams) == 8
    assert envelope.members and len(envelope.members) == 8
    assert envelope.teams[0].record.overall.wins is not None
    assert envelope.teams[0].transaction_counter
    assert envelope.draft_detail.picks[0].overall_pick_number == 1


def test_settings(envelope):
    s = envelope.settings
    assert s.scoring_settings.scoring_type == "H2H_POINTS"
    assert s.roster_settings.lineup_slot_counts["13"] == 5
    assert s.draft_settings.type
    assert s.trade_settings.revision_hours is not None


def test_roster_has_nested_players(envelope):
    entry = envelope.teams[0].roster.entries[0]
    player = entry.player_pool_entry.player
    assert entry.player_id == player.id
    assert player.full_name
    assert player.eligible_slots
    assert player.stats


def test_matchup_has_points_by_day(envelope):
    m = envelope.schedule[0]
    assert m.home and m.away
    assert m.home.points_by_scoring_period
    assert m.winner in {"HOME", "AWAY", "TIE", "UNDECIDED"}


def test_unknown_fields_survive():
    env = LeagueEnvelope.model_validate({"id": 1, "teams": [{"id": 1, "brandNewField": 7}]})
    assert env.teams[0].model_extra == {"brandNewField": 7}


@pytest.mark.skipif(not CAPTURES, reason="needs your own capture, see README")
def test_captured_responses_parse():
    """Real responses are private, so this only runs where someone has captured their own."""
    for path in CAPTURES:
        data = json.loads(path.read_text())
        if "leagues" in path.name:
            env = LeagueEnvelope.model_validate(data)
            assert env.teams and env.schedule and env.settings and env.settings.name
        elif "proteamschedules" in path.name:
            for team in ProTeamSchedules.model_validate(data).teams:
                assert MLB_TEAM_ABBREVS[team.id] == team.abbrev
        elif "game_state" in path.name:
            assert SeasonGameState.model_validate(data).current_scoring_period.id


def test_constants_resolve_stat():
    assert resolve_stat(5) == "HR"
    assert resolve_stat("5") == "HR"
    # 34 is outs (innings are outs / 3) and 47 is ERA
    assert resolve_stat(34) == "OUTS"
    assert resolve_stat(47) == "ERA"
    assert resolve_stat(48) == "K"
    assert resolve_stat(99999) is None
    assert resolve_stat("not_a_number") is None


def test_fantasy_filter_serializes_to_camel():
    header = FantasyFilter.for_player_ids([1, 2, 3]).to_header()
    assert "filterIds" in header
    assert '"value":[1,2,3]' in header.replace(" ", "")


def test_fantasy_filter_free_agents():
    header = FantasyFilter.free_agents(season_id=2026, limit=25, slot_ids=[13, 14]).to_header()
    assert "filterStatus" in header
    assert '"limit":25' in header.replace(" ", "")
    assert "filterSlotIds" in header
    assert "sortPercOwned" in header
    assert "sortDraftRanks" in header
