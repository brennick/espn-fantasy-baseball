"""End-to-end smoke test against a real ESPN league.

Reads credentials from environment variables:
  ESPN_LEAGUE_ID   (required)
  ESPN_SEASON_ID   (required)
  ESPN_SWID        (required for private leagues)
  ESPN_S2          (required for private leagues)
  ESPN_TEAM_ID     (optional — defaults to the first team in the league)

Usage:
  ESPN_LEAGUE_ID=... ESPN_SEASON_ID=2026 ESPN_SWID=... ESPN_S2=... \
    python scripts/smoke.py

Prints a compact summary — never prints the cookie values.
"""

from __future__ import annotations

import os
import sys
import traceback

from espn_fantasy_baseball import EspnFantasyBaseball
from espn_fantasy_baseball.constants import (
    LINEUP_SLOT_LABELS,
    MLB_TEAM_ABBREVS,
    resolve_stat,
)


def need(name: str) -> str:
    v = os.environ.get(name)
    if not v:
        print(f"error: missing env var {name}", file=sys.stderr)
        sys.exit(2)
    return v


def check(label: str, ok: bool, detail: str = "") -> None:
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {label}" + (f" — {detail}" if detail else ""))


def main() -> int:
    league_id = int(need("ESPN_LEAGUE_ID"))
    season_id = int(need("ESPN_SEASON_ID"))
    swid = os.environ.get("ESPN_SWID")
    s2 = os.environ.get("ESPN_S2")
    team_id_env = os.environ.get("ESPN_TEAM_ID")

    print(f"League {league_id}  Season {season_id}  Auth={'yes' if swid and s2 else 'no'}")

    failures = 0

    def fail(stage: str, e: Exception) -> None:
        nonlocal failures
        failures += 1
        print(f"  [FAIL] {stage}: {type(e).__name__}: {e}")
        traceback.print_exc(limit=2)

    with EspnFantasyBaseball(league_id, season_id, swid=swid, espn_s2=s2) as c:
        # 1. Season state
        print("\n-- get_season_state --")
        try:
            state = c.get_season_state()
            sp = state.current_scoring_period.id if state.current_scoring_period else None
            check("season state", sp is not None, f"scoringPeriod={sp}")
        except Exception as e:
            fail("get_season_state", e)

        # 2. Settings
        print("\n-- get_settings --")
        try:
            env = c.get_settings()
            name = env.settings.name if env.settings else None
            size = env.settings.size if env.settings else None
            scoring = (
                env.settings.scoring_settings.scoring_type
                if env.settings and env.settings.scoring_settings
                else None
            )
            check(
                "settings",
                bool(name),
                f"name={name!r}  size={size}  scoring={scoring}",
            )
            members = len(env.members or [])
            check("members", members > 0, f"{members} members")
            status_active = env.status.is_active if env.status else None
            check("status", status_active is not None, f"isActive={status_active}")
        except Exception as e:
            fail("get_settings", e)

        # 3. Teams
        print("\n-- get_teams --")
        first_team_id: int | None = None
        try:
            env = c.get_teams()
            teams = env.teams or []
            check("teams", len(teams) > 0, f"{len(teams)} teams")
            if teams:
                first_team_id = teams[0].id
                for t in teams[:3]:
                    rec = t.record.overall if t.record and t.record.overall else None
                    wins = rec.wins if rec else None
                    losses = rec.losses if rec else None
                    print(f"     team={t.id:>3} {t.name!r:<30} {wins}-{losses} pts={t.points}")
        except Exception as e:
            fail("get_teams", e)

        team_id = int(team_id_env) if team_id_env else first_team_id
        if team_id is None:
            print("\nNo team id available; skipping team-scoped tests.")
            return 1 if failures else 0

        # 4. Roster
        print(f"\n-- get_roster(team_id={team_id}) --")
        try:
            env = c.get_roster(team_id)
            team = next((t for t in (env.teams or []) if t.id == team_id), None)
            entries = team.roster.entries if team and team.roster and team.roster.entries else []
            check("roster", len(entries) > 0, f"{len(entries)} entries")
            for e in entries[:3]:
                p = e.player_pool_entry.player if e.player_pool_entry else None
                slot = LINEUP_SLOT_LABELS.get(e.lineup_slot_id or -1, "?")
                mlb = MLB_TEAM_ABBREVS.get(p.pro_team_id or -1, "?") if p else "?"
                print(
                    f"     {slot:>4}  {p.full_name if p else '?':<28}"
                    f"  {mlb}  inj={e.injury_status}"
                )
        except Exception as e:
            fail("get_roster", e)

        # 5. Scoreboard
        print("\n-- get_scoreboard --")
        try:
            env = c.get_scoreboard()
            matchups = env.schedule or []
            check("scoreboard", len(matchups) > 0, f"{len(matchups)} matchups in schedule")
            if matchups:
                m = matchups[0]
                home_pts = m.home.total_points if m.home else None
                away_pts = m.away.total_points if m.away else None
                print(f"     matchup#1: home={home_pts}  away={away_pts}  winner={m.winner}")
        except Exception as e:
            fail("get_scoreboard", e)

        # 6. Standings
        print("\n-- get_standings --")
        try:
            env = c.get_standings()
            teams = sorted(env.teams or [], key=lambda t: t.playoff_seed or 999)
            for t in teams[:5]:
                rec = t.record.overall if t.record and t.record.overall else None
                print(
                    f"     #{t.playoff_seed}  {t.name!r:<30}"
                    f"  {rec.wins if rec else '?'}-{rec.losses if rec else '?'}"
                )
            check("standings", len(teams) > 0)
        except Exception as e:
            fail("get_standings", e)

        # 7. Draft recap
        print("\n-- get_draft_recap --")
        try:
            env = c.get_draft_recap()
            picks = env.draft_detail.picks if env.draft_detail and env.draft_detail.picks else []
            check("draft picks", len(picks) > 0, f"{len(picks)} picks")
            if picks:
                p = picks[0]
                print(
                    f"     pick #{p.overall_pick_number}: "
                    f"team={p.team_id} player={p.player_id}"
                )
        except Exception as e:
            fail("get_draft_recap", e)

        # 8. Free agents (filtered) — first 5 SPs
        print("\n-- get_free_agents (SPs, limit=5) --")
        try:
            env = c.get_free_agents(limit=5, slot_ids=[14])  # SP
            players_section = env.model_extra.get("players") if env.model_extra else None
            count = len(players_section) if isinstance(players_section, list) else 0
            check("free agents", count > 0, f"{count} players returned")
            if isinstance(players_section, list):
                for p in players_section[:3]:
                    pl = p.get("player", {}) if isinstance(p, dict) else {}
                    print(f"     {pl.get('fullName')}  posId={pl.get('defaultPositionId')}")
        except Exception as e:
            fail("get_free_agents", e)

        # 9. Matchup (current period)
        print("\n-- get_matchup (current period) --")
        try:
            # first grab current matchupPeriod from status
            env_s = c.get_settings()
            mp = env_s.status.current_matchup_period if env_s.status else 1
            env = c.get_matchup(mp or 1)
            check("matchup", env.schedule is not None, f"matchupPeriod={mp}")
        except Exception as e:
            fail("get_matchup", e)

        # 10. Stat resolver sanity
        print("\n-- stat label resolution --")
        check("resolve HR", resolve_stat(5) == "HR", f"5 -> {resolve_stat(5)}")
        check("resolve IP", resolve_stat(34) == "IP", f"34 -> {resolve_stat(34)}")

    print(f"\n{'-'*50}\n{failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
