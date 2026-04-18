"""Season-scoped endpoints: `kona_game_state` and `proTeamSchedules_wl`."""

from __future__ import annotations

from typing import Any

from espn_fantasy_baseball.models._base import FantasyModel


class ScoringPeriodState(FantasyModel):
    id: int | None = None


class SeasonGameState(FantasyModel):
    """Response from `GET /seasons/{seasonId}?view=kona_game_state`."""

    current_scoring_period: ScoringPeriodState | None = None
    settings: dict[str, Any] | None = None


class ProTeam(FantasyModel):
    id: int | None = None
    abbrev: str | None = None
    location: str | None = None
    name: str | None = None
    bye_week: int | None = None
    universe_id: int | None = None
    pro_games_by_scoring_period: dict[str, Any] | None = None


class _ProTeamSchedulesSettings(FantasyModel):
    pro_teams: list[ProTeam] | None = None


class ProTeamSchedules(FantasyModel):
    """Response from `GET /seasons/{seasonId}?view=proTeamSchedules_wl`."""

    display: Any | None = None  # ESPN returns bool here, not the object you'd expect
    settings: _ProTeamSchedulesSettings | None = None

    @property
    def teams(self) -> list[ProTeam]:
        """Convenience accessor for the pro-team list."""
        if self.settings and self.settings.pro_teams:
            return self.settings.pro_teams
        return []
