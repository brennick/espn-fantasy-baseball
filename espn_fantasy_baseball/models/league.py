"""
Models for the league endpoint `/apis/v3/games/flb/seasons/{s}/segments/0/leagues/{l}`.

Every response from that endpoint shares the same envelope — the requested
`view=` parameters just determine which sections are populated. Fields here
are mostly Optional because any single call fills in a subset.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from espn_fantasy_baseball.models._base import FantasyModel

# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #


class AcquisitionSettings(FantasyModel):
    acquisition_budget: int | None = None
    acquisition_limit: int | None = None
    acquisition_type: str | None = None
    final_place_transaction_eligible: int | None = None
    is_using_acquisition_budget: bool | None = None
    matchup_acquisition_limit: float | None = None
    matchup_limit_per_scoring_period: bool | None = None
    minimum_bid: int | None = None
    transaction_locking_enabled: bool | None = None
    waiver_hours: int | None = None
    waiver_order_reset: bool | None = None
    waiver_process_days: list[str] | None = None
    waiver_process_hour: int | None = None


class DraftSettings(FantasyModel):
    auction_budget: int | None = None
    available_date: int | None = None
    date: int | None = None
    is_trading_enabled: bool | None = None
    keeper_count: int | None = None
    keeper_count_future: int | None = None
    keeper_order_type: str | None = None
    league_sub_type: str | None = None
    order_type: str | None = None
    pick_order: list[int] | None = None
    time_per_selection: int | None = None
    type: str | None = None


class FinanceSettings(FantasyModel):
    entry_fee: float | None = None
    misc_fee: float | None = None
    per_loss: float | None = None
    per_trade: float | None = None
    player_acquisition: float | None = None
    player_drop: float | None = None
    player_move_to_active: float | None = None
    player_move_to_ir: float | None = Field(default=None, alias="playerMoveToIR")


class RosterSettings(FantasyModel):
    auto_pilot_type_supported: str | None = None
    is_bench_unlimited: bool | None = None
    is_using_undroppable_list: bool | None = None
    lineup_locktime_type: str | None = None
    lineup_slot_counts: dict[str, int] | None = None
    lineup_slot_stat_limits: dict[str, Any] | None = None
    move_limit: int | None = None
    position_limits: dict[str, Any] | None = None
    roster_locktime_type: str | None = None
    universe_ids: list[int] | None = None


class ScheduleSettings(FantasyModel):
    consolation_ladder_disabled: bool | None = None
    divisions: list[dict[str, Any]] | None = None
    matchup_period_count: int | None = None
    matchup_period_length: int | None = None
    matchup_periods: dict[str, list[int]] | None = None
    period_type_id: int | None = None
    playoff_matchup_period_length: int | None = None
    playoff_reseed: bool | None = None
    playoff_seeding_rule: str | None = None
    playoff_seeding_rule_by: int | None = None
    playoff_team_count: int | None = None
    variable_playoff_matchup_period_length: bool | None = None


class ScoringItem(FantasyModel):
    is_reverse_item: bool | None = None
    league_ranking: float | None = None
    league_total: float | None = None
    points: float | None = None
    points_overrides: dict[str, float] | None = None
    stat_id: int | None = None


class ScoringSettings(FantasyModel):
    allow_out_of_position_scoring: bool | None = None
    home_team_bonus: int | None = None
    matchup_tie_rule: str | None = None
    matchup_tie_rule_by: int | None = None
    player_rank_type: str | None = None
    playoff_home_team_bonus: int | None = None
    playoff_matchup_tie_rule: str | None = None
    playoff_matchup_tie_rule_by: int | None = None
    scoring_items: list[ScoringItem] | None = None
    scoring_type: str | None = None


class TradeSettings(FantasyModel):
    allow_out_of_universe: bool | None = None
    deadline_date: int | None = None
    max: int | None = None
    revision_hours: int | None = None
    veto_votes_required: int | None = None


class Settings(FantasyModel):
    name: str | None = None
    size: int | None = None
    is_auto_reactivate: bool | None = None
    is_customizable: bool | None = None
    is_public: bool | None = None
    restriction_type: str | None = None
    acquisition_settings: AcquisitionSettings | None = None
    draft_settings: DraftSettings | None = None
    finance_settings: FinanceSettings | None = None
    roster_settings: RosterSettings | None = None
    schedule_settings: ScheduleSettings | None = None
    scoring_settings: ScoringSettings | None = None
    trade_settings: TradeSettings | None = None


# --------------------------------------------------------------------------- #
# Status / members
# --------------------------------------------------------------------------- #


class Status(FantasyModel):
    activated_date: int | None = None
    created_as_league_type: int | None = None
    current_league_type: int | None = None
    current_matchup_period: int | None = None
    final_scoring_period: int | None = None
    first_scoring_period: int | None = None
    is_active: bool | None = None
    is_expired: bool | None = None
    is_full: bool | None = None
    is_playoff_matchup_edited: bool | None = None
    is_to_be_deleted: bool | None = None
    is_viewable: bool | None = None
    is_waiver_order_edited: bool | None = None
    latest_scoring_period: int | None = None
    previous_seasons: list[int] | None = None
    standings_update_date: int | None = None
    teams_joined: int | None = None
    transaction_scoring_period: int | None = None
    waiver_last_execution_date: int | None = None
    waiver_process_status: dict[str, int] | None = None


class Member(FantasyModel):
    id: str | None = None
    display_name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    is_league_creator: bool | None = None
    is_league_manager: bool | None = None
    notification_settings: list[dict[str, Any]] | None = None


# --------------------------------------------------------------------------- #
# Players / rosters
# --------------------------------------------------------------------------- #


class PlayerStatEntry(FantasyModel):
    """One stat row — real or projected, season or period-specific."""

    id: str | None = None
    external_id: str | None = None
    pro_team_id: int | None = None
    scoring_period_id: int | None = None
    season_id: int | None = None
    stat_source_id: int | None = None
    stat_split_type_id: int | None = None
    applied_average: float | None = None
    applied_total: float | None = None
    applied_stats: dict[str, float] | None = None
    stats: dict[str, float] | None = None


class Player(FantasyModel):
    id: int | None = None
    first_name: str | None = None
    last_name: str | None = None
    full_name: str | None = None
    active: bool | None = None
    default_position_id: int | None = None
    pro_team_id: int | None = None
    eligible_slots: list[int] | None = None
    droppable: bool | None = None
    injured: bool | None = None
    injury_status: str | None = None
    last_news_date: int | None = None
    universe_id: int | None = None
    ownership: dict[str, Any] | None = None
    draft_ranks_by_rank_type: dict[str, Any] | None = None
    games_played_by_position: dict[str, Any] | None = None
    pro_game_player_detail: dict[str, Any] | None = None
    season_outlook: str | None = None
    starter_status_by_pro_game: dict[str, Any] | None = None
    stats: list[PlayerStatEntry] | None = None


class PlayerPoolEntry(FantasyModel):
    id: int | None = None
    applied_stat_total: float | None = None
    keeper_value: float | None = None
    keeper_value_future: float | None = None
    lineup_locked: bool | None = None
    on_team_id: int | None = None
    ratings: dict[str, Any] | None = None
    roster_locked: bool | None = None
    status: str | None = None
    trade_locked: bool | None = None
    player: Player | None = None


class RosterEntry(FantasyModel):
    acquisition_date: int | None = None
    acquisition_type: str | None = None
    injury_status: str | None = None
    lineup_slot_id: int | None = None
    pending_transaction_ids: list[int] | None = None
    player_id: int | None = None
    status: str | None = None
    player_pool_entry: PlayerPoolEntry | None = None


class Roster(FantasyModel):
    applied_stat_total: float | None = None
    entries: list[RosterEntry] | None = None
    # ESPN sometimes returns 0 (count) and sometimes a list here — accept either.
    trade_reserved_entries: Any | None = None


# --------------------------------------------------------------------------- #
# Teams
# --------------------------------------------------------------------------- #


class Record(FantasyModel):
    games_back: float | None = None
    losses: int | None = None
    percentage: float | None = None
    points_against: float | None = None
    points_for: float | None = None
    streak_length: int | None = None
    streak_type: str | None = None
    ties: int | None = None
    wins: int | None = None


class TeamRecord(FantasyModel):
    overall: Record | None = None
    home: Record | None = None
    away: Record | None = None
    division: Record | None = None


class TransactionCounter(FantasyModel):
    acquisition_budget_spent: int | None = None
    acquisitions: int | None = None
    drops: int | None = None
    matchup_acquisition_totals: dict[str, int] | None = None
    misc: int | None = None
    move_to_active: int | None = None
    move_to_ir: int | None = Field(default=None, alias="moveToIR")
    paid: float | None = None
    team_charges: float | None = None
    trades: int | None = None


class Team(FantasyModel):
    id: int | None = None
    abbrev: str | None = None
    name: str | None = None
    logo: str | None = None
    logo_type: str | None = None
    division_id: int | None = None
    playoff_seed: int | None = None
    points: float | None = None
    points_adjusted: float | None = None
    points_delta: float | None = None
    current_projected_rank: int | None = None
    draft_day_projected_rank: int | None = None
    rank_calculated_final: int | None = None
    rank_final: int | None = None
    waiver_rank: int | None = None
    is_active: bool | None = None
    primary_owner: str | None = None
    owners: list[str] | None = None
    record: TeamRecord | None = None
    trade_block: dict[str, Any] | None = None
    transaction_counter: TransactionCounter | None = None
    values_by_stat: dict[str, float] | None = None
    draft_strategy: dict[str, Any] | None = None
    roster: Roster | None = None


# --------------------------------------------------------------------------- #
# Matchups
# --------------------------------------------------------------------------- #


class MatchupSide(FantasyModel):
    team_id: int | None = None
    total_points: float | None = None
    tiebreak: float | None = None
    adjustment: float | None = None
    cumulative_score: dict[str, Any] | None = None
    points_by_scoring_period: dict[str, float] | None = None
    roster_for_current_scoring_period: Roster | None = None
    roster_for_matchup_period: Roster | None = None


class Matchup(FantasyModel):
    id: int | None = None
    matchup_period_id: int | None = None
    playoff_tier_type: str | None = None
    winner: str | None = None
    home: MatchupSide | None = None
    away: MatchupSide | None = None


# --------------------------------------------------------------------------- #
# Draft
# --------------------------------------------------------------------------- #


class DraftPick(FantasyModel):
    id: int | None = None
    auto_draft_type_id: int | None = None
    bid_amount: int | None = None
    keeper: bool | None = None
    lineup_slot_id: int | None = None
    member_id: str | None = None
    nominating_team_id: int | None = None
    overall_pick_number: int | None = None
    player_id: int | None = None
    reserved_for_keeper: bool | None = None
    round_id: int | None = None
    round_pick_number: int | None = None
    team_id: int | None = None
    trade_locked: bool | None = None


class DraftDetail(FantasyModel):
    complete_date: int | None = None
    drafted: bool | None = None
    in_progress: bool | None = None
    picks: list[DraftPick] | None = None


# --------------------------------------------------------------------------- #
# Top-level envelope
# --------------------------------------------------------------------------- #


class LeagueEnvelope(FantasyModel):
    """Whatever the league endpoint returns, regardless of views requested.

    Optional-everywhere: each view populates a subset, so callers should check
    which fields are present based on the views they asked for.
    """

    id: int | None = None
    game_id: int | None = None
    season_id: int | None = None
    segment_id: int | None = None
    scoring_period_id: int | None = None
    draft_detail: DraftDetail | None = None
    members: list[Member] | None = None
    schedule: list[Matchup] | None = None
    settings: Settings | None = None
    status: Status | None = None
    teams: list[Team] | None = None


# Alias — some callers prefer the shorter name
League = LeagueEnvelope
