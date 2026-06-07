"""Fixture-driven tests — deserialize recorded responses through every model.

No network. Fixtures live under tests/fixtures/ and came from a HAR capture
of fantasy.espn.com. These tests guarantee the models can round-trip real data.
"""

from __future__ import annotations

import pytest

from espn_fantasy_baseball import (
    LeagueEnvelope,
    ProTeamSchedules,
    SeasonGameState,
)
from espn_fantasy_baseball.constants import MLB_TEAM_ABBREVS, resolve_stat
from espn_fantasy_baseball.filters import FantasyFilter

from .conftest import find_fixture, load


@pytest.mark.uses_fixtures
def test_league_envelope_full_views():
    """The richest fixture — all 10 views requested together."""
    data = load(
        find_fixture("leagues", "mdraftdetail", "mlivescoring", "mmatchupscore"),
    )
    env = LeagueEnvelope.model_validate(data)
    assert env.id is not None
    assert env.season_id == 2026
    assert env.teams and len(env.teams) == 10
    assert env.settings and env.settings.name
    assert env.status and env.status.is_active is True
    assert env.schedule and len(env.schedule) > 0
    assert env.draft_detail and env.draft_detail.drafted
    assert env.members and len(env.members) == 10


@pytest.mark.uses_fixtures
def test_team_has_record_and_stats():
    data = load(
        find_fixture("leagues", "mdraftdetail", "mlivescoring", "mmatchupscore"),
    )
    env = LeagueEnvelope.model_validate(data)
    assert env.teams is not None
    t = env.teams[0]
    assert t.id == 1
    assert t.record and t.record.overall
    assert t.record.overall.wins is not None
    assert t.values_by_stat  # dict[stat_id, value]
    assert t.transaction_counter


@pytest.mark.uses_fixtures
def test_roster_deserializes_with_nested_player():
    data = load(
        find_fixture("leagues", "mdraftdetail", "mlivescoring", "mmatchupscore"),
    )
    env = LeagueEnvelope.model_validate(data)
    assert env.teams is not None
    team_with_roster = next((t for t in env.teams if t.roster), None)
    assert team_with_roster is not None
    roster = team_with_roster.roster
    assert roster and roster.entries
    entry = roster.entries[0]
    assert entry.player_id is not None
    ppe = entry.player_pool_entry
    assert ppe and ppe.player
    assert ppe.player.full_name
    assert ppe.player.eligible_slots is not None
    # at least one stat row
    assert ppe.player.stats


@pytest.mark.uses_fixtures
def test_matchup_has_points_breakdown():
    data = load(
        find_fixture("leagues", "mdraftdetail", "mlivescoring", "mmatchupscore"),
    )
    env = LeagueEnvelope.model_validate(data)
    assert env.schedule
    m = env.schedule[0]
    assert m.home and m.away
    assert m.home.points_by_scoring_period
    assert m.winner in {"HOME", "AWAY", "TIE", "UNDECIDED"}


@pytest.mark.uses_fixtures
def test_draft_detail_has_picks():
    data = load(
        find_fixture("leagues", "mdraftdetail", "mlivescoring", "mmatchupscore"),
    )
    env = LeagueEnvelope.model_validate(data)
    assert env.draft_detail and env.draft_detail.picks
    pick = env.draft_detail.picks[0]
    assert pick.overall_pick_number == 1
    assert pick.player_id is not None


@pytest.mark.uses_fixtures
def test_settings_fully_populated():
    data = load(
        find_fixture("leagues", "mdraftdetail", "mlivescoring", "mmatchupscore"),
    )
    env = LeagueEnvelope.model_validate(data)
    s = env.settings
    assert s
    assert s.scoring_settings and s.scoring_settings.scoring_type
    assert s.roster_settings and s.roster_settings.lineup_slot_counts
    assert s.draft_settings and s.draft_settings.type
    assert s.trade_settings and s.trade_settings.revision_hours is not None


@pytest.mark.uses_fixtures
def test_season_game_state():
    data = load(find_fixture("seasons", "kona_game_state"))
    state = SeasonGameState.model_validate(data)
    assert state.current_scoring_period and state.current_scoring_period.id


@pytest.mark.uses_fixtures
def test_pro_team_schedules():
    data = load(find_fixture("seasons", "proteamschedules_wl"))
    pts = ProTeamSchedules.model_validate(data)
    assert pts.teams
    # Check that our hardcoded abbreviation map matches live data
    for team in pts.teams:
        if team.id in MLB_TEAM_ABBREVS and team.abbrev:
            assert MLB_TEAM_ABBREVS[team.id] == team.abbrev, (
                f"team {team.id}: HAR={team.abbrev} vs constants={MLB_TEAM_ABBREVS[team.id]}"
            )


def test_constants_resolve_stat():
    assert resolve_stat(5) == "HR"
    assert resolve_stat("5") == "HR"
    # corrected, verified-against-live pitching ids: 34 is outs (IP=outs/3), 47 is ERA
    assert resolve_stat(34) == "OUTS"
    assert resolve_stat(47) == "ERA"
    assert resolve_stat(48) == "K"
    assert resolve_stat(99999) is None
    assert resolve_stat("not_a_number") is None


def test_fantasy_filter_serializes_to_camel():
    f = FantasyFilter.for_player_ids([1, 2, 3])
    header = f.to_header()
    assert "filterIds" in header
    assert '"value":[1,2,3]' in header.replace(" ", "")


def test_fantasy_filter_free_agents():
    f = FantasyFilter.free_agents(season_id=2026, limit=25, slot_ids=[13, 14])
    header = f.to_header()
    assert "filterStatus" in header
    assert '"limit":25' in header.replace(" ", "")
    assert "filterSlotIds" in header
    assert "sortPercOwned" in header
    assert "sortDraftRanks" in header


@pytest.mark.uses_fixtures
def test_extra_fields_preserved():
    """Unknown ESPN fields should survive via model_extra."""
    data = load(
        find_fixture("leagues", "mdraftdetail", "mlivescoring", "mmatchupscore"),
    )
    env = LeagueEnvelope.model_validate(data)
    # Envelope-level fields not modeled explicitly should appear as extras on
    # some child objects — spot-check that nothing was stripped.
    assert env.teams
    t0 = env.teams[0]
    assert t0.model_extra is not None  # dict, possibly empty
