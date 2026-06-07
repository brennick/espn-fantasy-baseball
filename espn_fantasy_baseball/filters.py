"""
Typed helper for building the `x-fantasy-filter` header.

ESPN accepts a JSON filter document in that header for several views
(notably `kona_player_info`). There's no public spec — this module captures
what's worked in observed traffic. `extra='allow'` on every model means
non-modeled keys pass through, so you can always add raw dict keys.

Two distinct shapes show up in filter documents:
  - "filter" fields (filterIds, filterStatus, filterSlotIds, ...) use
    `{ value, additionalValue? }`.
  - "sort" fields (sortPercOwned, sortDraftRanks, sortAppliedStatTotal) use
    `{ sortPriority, sortAsc, value? }`.

If you try to use the wrong shape, ESPN returns HTTP 400 with no body.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _FilterValue(BaseModel):
    """`{ value, additionalValue? }` — the shape used by filter* fields."""

    model_config = ConfigDict(populate_by_name=True)

    value: Any
    additional_value: Any = Field(default=None, alias="additionalValue")


class _SortSpec(BaseModel):
    """`{ sortPriority, sortAsc, value? }` — the shape used by sort* fields."""

    model_config = ConfigDict(populate_by_name=True)

    sort_priority: int = Field(alias="sortPriority")
    sort_asc: bool = Field(alias="sortAsc")
    value: Any = None


class PlayersFilter(BaseModel):
    """The `players` section of x-fantasy-filter.

    Note that `limit` and `offset` live at this level, not inside a sub-object.
    """

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    # filter fields — `{value, additionalValue?}` shape
    filter_active: _FilterValue | None = Field(default=None, alias="filterActive")
    filter_status: _FilterValue | None = Field(default=None, alias="filterStatus")
    filter_slot_ids: _FilterValue | None = Field(default=None, alias="filterSlotIds")
    filter_position_ids: _FilterValue | None = Field(default=None, alias="filterPositionIds")
    filter_pro_team_ids: _FilterValue | None = Field(default=None, alias="filterProTeamIds")
    filter_ids: _FilterValue | None = Field(default=None, alias="filterIds")
    filter_stats_for_top_scoring_period_ids: _FilterValue | None = Field(
        default=None, alias="filterStatsForTopScoringPeriodIds"
    )
    filter_ranks_for_scoring_period_ids: _FilterValue | None = Field(
        default=None, alias="filterRanksForScoringPeriodIds"
    )
    filter_stats_for_source_ids: _FilterValue | None = Field(
        default=None, alias="filterStatsForSourceIds"
    )
    filter_stats_for_split_type_ids: _FilterValue | None = Field(
        default=None, alias="filterStatsForSplitTypeIds"
    )

    # sort fields — `{sortPriority, sortAsc, value?}` shape
    sort_applied_stat_total: _SortSpec | None = Field(
        default=None, alias="sortAppliedStatTotal"
    )
    sort_draft_ranks: _SortSpec | None = Field(default=None, alias="sortDraftRanks")
    sort_percent_owned: _SortSpec | None = Field(default=None, alias="sortPercOwned")

    limit: int | None = None
    offset: int | None = None


class FantasyFilter(BaseModel):
    """Top-level `x-fantasy-filter` document."""

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    players: PlayersFilter | None = None

    def to_header(self) -> str:
        """Serialize to the JSON string ESPN expects in `x-fantasy-filter`."""
        return self.model_dump_json(by_alias=True, exclude_none=True)

    @classmethod
    def for_player_ids(cls, player_ids: list[int]) -> FantasyFilter:
        """Convenience: filter a player lookup to a specific set of IDs."""
        return cls(
            players=PlayersFilter(
                filter_ids=_FilterValue(value=list(player_ids)),
            )
        )

    @classmethod
    def all_active(cls) -> FantasyFilter:
        """Filter the player index to all active players (not the default ~50).

        Without this, the `players_wl` view returns only a small first page.
        """
        return cls(players=PlayersFilter(filter_active=_FilterValue(value=True)))

    @classmethod
    def free_agents(
        cls,
        *,
        season_id: int,
        limit: int = 50,
        offset: int = 0,
        slot_ids: list[int] | None = None,
    ) -> FantasyFilter:
        """Build a filter for a free-agent / waivers browse.

        ESPN requires both a sortPercOwned and sortDraftRanks spec in the filter
        document — without them, `kona_player_info` returns HTTP 400. Pass
        `season_id` so the draft-rank `value` references the right year.
        """
        players = PlayersFilter(
            filter_status=_FilterValue(value=["FREEAGENT", "WAIVERS"]),
            sort_percent_owned=_SortSpec(sortPriority=1, sortAsc=False),
            sort_draft_ranks=_SortSpec(
                sortPriority=100, sortAsc=True, value="STANDARD"
            ),
            filter_stats_for_top_scoring_period_ids=_FilterValue(
                value=2,
                additional_value=[f"00{season_id}", f"10{season_id}"],
            ),
            limit=limit,
            offset=offset,
        )
        if slot_ids is not None:
            players.filter_slot_ids = _FilterValue(value=list(slot_ids))
        return cls(players=players)


def raw_filter(document: dict[str, Any]) -> str:
    """Escape hatch: serialize an arbitrary filter dict as the header value."""
    return json.dumps(document, separators=(",", ":"))
