"""HTTP client for the ESPN Fantasy Baseball API."""

from __future__ import annotations

from typing import Any, Literal

import httpx

from espn_fantasy_baseball import writes
from espn_fantasy_baseball.filters import FantasyFilter
from espn_fantasy_baseball.models import (
    LeagueEnvelope,
    ProTeamSchedules,
    SeasonGameState,
    SitePlayersNews,
)

ViewName = Literal[
    "mTeam",
    "mRoster",
    "mMatchupScore",
    "mMatchup",
    "mBoxscore",
    "mSettings",
    "mStatus",
    "mSchedule",
    "mStandings",
    "mDraftDetail",
    "mLiveScoring",
    "mPendingTransactions",
    "mTransactions2",
    "mPositionalRatings",
    "mNav",
    "mTopPerformers",
    "modular",
    "kona_player_info",
    "kona_playercard",
    "players_wl",
]

DEFAULT_TIMEOUT = httpx.Timeout(15.0, connect=5.0)


class EspnFantasyBaseball:
    """Typed client for ESPN Fantasy Baseball.

    For a private league, pass `swid` and `espn_s2` (found in browser cookies).
    Reading a public league needs neither. Changing anything needs both.
    """

    LM_READS = "https://lm-api-reads.fantasy.espn.com"
    LM_WRITES = "https://lm-api-writes.fantasy.espn.com"
    SITE_API = "https://site.api.espn.com"

    def __init__(
        self,
        league_id: int,
        season_id: int,
        *,
        swid: str | None = None,
        espn_s2: str | None = None,
        timeout: httpx.Timeout | float | None = DEFAULT_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.league_id = league_id
        self.season_id = season_id
        cookies: dict[str, str] = {}
        self.swid = (swid if swid.startswith("{") else "{" + swid + "}") if swid else None
        if self.swid:
            cookies["SWID"] = self.swid
        if espn_s2:
            cookies["espn_s2"] = espn_s2
        self._client = httpx.Client(
            timeout=timeout,
            cookies=cookies,
            transport=transport,
            headers={
                "Accept": "application/json",
                "x-fantasy-source": "kona",
                "x-fantasy-platform": "espn-fantasy-web",
                "Origin": "https://fantasy.espn.com",
                "Referer": "https://fantasy.espn.com/",
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> EspnFantasyBaseball:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # ------------------------------------------------------------------ #
    # Raw endpoint plumbing
    # ------------------------------------------------------------------ #

    def _league_path(self) -> str:
        return f"/apis/v3/games/flb/seasons/{self.season_id}/segments/0/leagues/{self.league_id}"

    def _season_path(self) -> str:
        return f"/apis/v3/games/flb/seasons/{self.season_id}"

    def _get(
        self,
        url: str,
        *,
        views: list[str] | None = None,
        params: dict[str, Any] | None = None,
        filter: FantasyFilter | None = None,
    ) -> Any:
        headers: dict[str, str] = {}
        if filter is not None:
            headers["x-fantasy-filter"] = filter.to_header()
        qs: list[tuple[str, Any]] = []
        if params:
            qs.extend((k, v) for k, v in params.items() if v is not None)
        if views:
            qs.extend(("view", v) for v in views)
        resp = self._client.get(url, params=qs or None, headers=headers)
        if resp.status_code >= 400:
            body = resp.text[:500] if resp.text else "<empty body>"
            raise httpx.HTTPStatusError(
                f"{resp.status_code} {resp.reason_phrase} for {resp.request.url}\n"
                f"response body: {body}",
                request=resp.request,
                response=resp,
            )
        return resp.json()

    def get_league_raw(
        self,
        views: list[str],
        *,
        for_team_id: int | None = None,
        roster_for_team_id: int | None = None,
        scoring_period_id: int | None = None,
        matchup_period_id: int | None = None,
        filter: FantasyFilter | None = None,
    ) -> LeagueEnvelope:
        """Escape hatch: call the main league endpoint with an arbitrary view list."""
        params = {
            "forTeamId": for_team_id,
            "rosterForTeamId": roster_for_team_id,
            "scoringPeriodId": scoring_period_id,
            "matchupPeriodId": matchup_period_id,
        }
        data = self._get(
            f"{self.LM_READS}{self._league_path()}",
            views=views,
            params=params,
            filter=filter,
        )
        return LeagueEnvelope.model_validate(data)

    # ------------------------------------------------------------------ #
    # Convenience methods — one per logical read operation
    # ------------------------------------------------------------------ #

    def get_settings(self) -> LeagueEnvelope:
        """League settings, status, team metadata, and members."""
        return self.get_league_raw(["mSettings", "mStatus", "mTeam"])

    def get_teams(self) -> LeagueEnvelope:
        """All teams with records, points, and metadata (no rosters)."""
        return self.get_league_raw(["mTeam"])

    def get_team(
        self, team_id: int, scoring_period_id: int | None = None
    ) -> LeagueEnvelope:
        """A single team with its roster, now or as of a specific scoring period."""
        return self.get_league_raw(
            ["mTeam", "mRoster"],
            for_team_id=team_id,
            roster_for_team_id=team_id,
            scoring_period_id=scoring_period_id,
        )

    def get_roster(
        self, team_id: int, scoring_period_id: int | None = None
    ) -> LeagueEnvelope:
        """Team roster, optionally as of a specific scoring period."""
        return self.get_league_raw(
            ["mRoster"],
            roster_for_team_id=team_id,
            scoring_period_id=scoring_period_id,
        )

    def get_scoreboard(self, scoring_period_id: int | None = None) -> LeagueEnvelope:
        """Live scoring for all matchups in the current or given scoring period."""
        return self.get_league_raw(
            ["mMatchupScore", "mScoreboard", "mLiveScoring"],
            scoring_period_id=scoring_period_id,
        )

    def get_matchup(
        self, matchup_period_id: int, *, scoring_period_id: int | None = None
    ) -> LeagueEnvelope:
        """Full matchup/boxscore detail for a given matchup period."""
        return self.get_league_raw(
            ["mMatchupScore", "mBoxscore", "mRoster"],
            matchup_period_id=matchup_period_id,
            scoring_period_id=scoring_period_id,
        )

    def get_schedule(self) -> LeagueEnvelope:
        """Full league schedule."""
        return self.get_league_raw(["mSchedule", "mMatchupScore"])

    def get_standings(self) -> LeagueEnvelope:
        """League standings."""
        return self.get_league_raw(["mStandings", "mTeam"])

    def get_draft_recap(self) -> LeagueEnvelope:
        """Draft picks and draft settings."""
        return self.get_league_raw(["mDraftDetail", "mSettings"])

    def get_transactions(self) -> LeagueEnvelope:
        """Historical transactions."""
        return self.get_league_raw(["mTransactions2", "mPendingTransactions"])

    def get_players(
        self,
        *,
        filter: FantasyFilter | None = None,
        scoring_period_id: int | None = None,
    ) -> LeagueEnvelope:
        """League-scoped player list (applies league scoring/eligibility).

        The `kona_player_info` view requires a well-formed `x-fantasy-filter`
        header — pass either a `FantasyFilter` you built directly or use the
        `get_free_agents()` convenience method.
        """
        return self.get_league_raw(
            ["kona_player_info"],
            scoring_period_id=scoring_period_id,
            filter=filter,
        )

    def get_free_agents(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        slot_ids: list[int] | None = None,
        scoring_period_id: int | None = None,
    ) -> LeagueEnvelope:
        """Browse available free agents and waivers, sorted by percent owned."""
        f = FantasyFilter.free_agents(
            season_id=self.season_id,
            limit=limit,
            offset=offset,
            slot_ids=slot_ids,
        )
        return self.get_players(filter=f, scoring_period_id=scoring_period_id)

    def get_player_card(
        self, player_id: int, *, scoring_period_id: int | None = None
    ) -> LeagueEnvelope:
        """Detailed card for a single player (stats, projections, outlook)."""
        return self.get_league_raw(
            ["kona_playercard"],
            scoring_period_id=scoring_period_id,
            filter=FantasyFilter.for_player_ids([player_id]),
        )

    # ------------------------------------------------------------------ #
    # Season-scoped (not league-scoped) endpoints
    # ------------------------------------------------------------------ #

    def get_season_state(self) -> SeasonGameState:
        """Current scoring period and global game-state flags for the season."""
        data = self._get(
            f"{self.LM_READS}{self._season_path()}",
            views=["kona_game_state"],
        )
        return SeasonGameState.model_validate(data)

    def get_pro_team_schedules(self) -> ProTeamSchedules:
        """MLB pro team schedules and metadata (team IDs, abbreviations, bye weeks)."""
        data = self._get(
            f"{self.LM_READS}{self._season_path()}",
            views=["proTeamSchedules_wl"],
        )
        return ProTeamSchedules.model_validate(data)

    def get_all_players(
        self, scoring_period_id: int = 0, *, active_only: bool = True
    ) -> list[dict[str, Any]]:
        """Lightweight global player index (season-scoped, not league-scoped).

        Returns raw player dicts. Without a filter the `players_wl` view returns
        only a small first page (~50); ``active_only`` applies a `filterActive`
        filter to get the full active-player list (~3-4k) — needed for name
        resolution. Use `get_players(...)` for league-scoped detail.
        """
        data = self._get(
            f"{self.LM_READS}{self._season_path()}/players",
            views=["players_wl"],
            params={"scoringPeriodId": scoring_period_id},
            filter=FantasyFilter.all_active() if active_only else None,
        )
        assert isinstance(data, list)
        return data

    # ------------------------------------------------------------------ #
    # Supplementary: site.api.espn.com
    # ------------------------------------------------------------------ #

    def get_player_news(
        self, player_ids: list[int], *, days: int | None = None
    ) -> SitePlayersNews:
        """News feed for a list of players."""
        params: list[tuple[str, Any]] = [("playerId", pid) for pid in player_ids]
        if days is not None:
            params.append(("days", days))
        resp = self._client.get(
            f"{self.SITE_API}/apis/fantasy/v3/games/flb/news/players",
            params=params,
        )
        resp.raise_for_status()
        return SitePlayersNews.model_validate(resp.json())

    def get_mlb_games(self, date_yyyymmdd: str) -> dict[str, Any]:
        """MLB games scheduled on a given date (YYYYMMDD)."""
        resp = self._client.get(
            f"{self.SITE_API}/apis/fantasy/v2/games/flb/games",
            params={
                "lang": "en",
                "region": "us",
                "useMap": "true",
                "dates": date_yyyymmdd,
                "pbpOnly": "true",
            },
        )
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------ #
    # Write operations (require auth) — POST to the writes host
    # ------------------------------------------------------------------ #

    def _post_transaction(self, body: dict[str, Any]) -> dict[str, Any]:
        """POST a transaction body to the league transactions endpoint.

        Requires SWID + espn_s2 auth. Raises on any non-2xx with the response
        body included (ESPN often replies 400 with an empty body on a bad shape).
        """
        if not self.swid:
            raise RuntimeError("write operations require swid + espn_s2 credentials")
        url = f"{self.LM_WRITES}{self._league_path()}/transactions/"
        resp = self._client.post(url, json=body, headers={"Content-Type": "application/json"})
        if resp.status_code >= 400:
            detail = resp.text[:500] if resp.text else "<empty body>"
            message = (
                f"{resp.status_code} {resp.reason_phrase} for {resp.request.url}\n"
                f"request body: {body}\nresponse body: {detail}"
            )
            raise httpx.HTTPStatusError(
                message.replace(self.swid, "<your SWID>"),  # it is one of the sign-in cookies
                request=resp.request,
                response=resp,
            )
        return resp.json() if resp.text else {}

    def set_lineup(
        self,
        team_id: int,
        moves: list[tuple[int, int, int]],
        *,
        scoring_period_id: int,
        execute: bool = True,
        future: bool = False,
    ) -> dict[str, Any]:
        """Apply lineup moves: list of (player_id, from_slot_id, to_slot_id).

        Set ``future=True`` when ``scoring_period_id`` is not the current period
        (ESPN requires the ``FUTURE_ROSTER`` transaction type for those).
        """
        body = writes.lineup_transaction(
            team_id=team_id,
            scoring_period_id=scoring_period_id,
            moves=moves,
            member_id=self.swid or "",
            execute=execute,
            future=future,
        )
        return self._post_transaction(body)

    def add_drop(
        self,
        team_id: int,
        *,
        scoring_period_id: int,
        add_player_id: int | None = None,
        drop_player_id: int | None = None,
        bid_amount: int = 0,
        waiver: bool = False,
        execute: bool = True,
    ) -> dict[str, Any]:
        """Add and/or drop a player (free agent or waiver claim)."""
        body = writes.free_agent_transaction(
            team_id=team_id,
            scoring_period_id=scoring_period_id,
            member_id=self.swid or "",
            add_player_id=add_player_id,
            drop_player_id=drop_player_id,
            bid_amount=bid_amount,
            waiver=waiver,
            execute=execute,
        )
        return self._post_transaction(body)

    def propose_trade(
        self,
        *,
        from_team_id: int,
        to_team_id: int,
        scoring_period_id: int,
        send_player_ids: list[int],
        receive_player_ids: list[int],
        execute: bool = False,
    ) -> dict[str, Any]:
        """Propose a trade with another team."""
        body = writes.trade_transaction(
            from_team_id=from_team_id,
            to_team_id=to_team_id,
            member_id=self.swid or "",
            scoring_period_id=scoring_period_id,
            send_player_ids=send_player_ids,
            receive_player_ids=receive_player_ids,
            execute=execute,
        )
        return self._post_transaction(body)
