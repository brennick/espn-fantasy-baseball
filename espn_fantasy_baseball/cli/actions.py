"""Reusable command logic over the SDK.

Every function takes an :class:`EspnFantasyBaseball` client and returns plain
Python data (dicts / lists), never printing. The CLI renders the results; an
MCP server (or any other caller) can consume the same return values directly.
"""

from __future__ import annotations

from typing import Any

from espn_fantasy_baseball import writes
from espn_fantasy_baseball.cli.helpers import (
    SLOT_BY_NAME,
    entry_player,
    entry_row,
    find_team,
    resolve_player,
    resolve_player_in_roster,
    slot_label,
    team_abbr,
    team_label,
)
from espn_fantasy_baseball.cli.probables import (
    PROBABLE,
    build_game_index,
    is_pitcher,
    starter_status,
    status_badge,
)
from espn_fantasy_baseball.client import EspnFantasyBaseball
from espn_fantasy_baseball.constants import resolve_stat
from espn_fantasy_baseball.models import Player

# ----------------------------------------------------------------------- #
# Read actions
# ----------------------------------------------------------------------- #


def current_scoring_period(client: EspnFantasyBaseball) -> int:
    state = client.get_season_state()
    sp = state.current_scoring_period.id if state.current_scoring_period else None
    return sp or 1


def league_summary(client: EspnFantasyBaseball) -> dict[str, Any]:
    env = client.get_settings()
    s = env.settings
    scoring = s.scoring_settings.scoring_type if s and s.scoring_settings else None
    return {
        "name": s.name if s else None,
        "size": s.size if s else None,
        "scoring_type": scoring,
        "season_id": env.season_id,
        "current_matchup_period": env.status.current_matchup_period if env.status else None,
        "current_scoring_period": env.status.latest_scoring_period if env.status else None,
        "is_active": env.status.is_active if env.status else None,
        "members": len(env.members or []),
    }


def teams(client: EspnFantasyBaseball) -> list[dict[str, Any]]:
    env = client.get_teams()
    out = []
    for t in env.teams or []:
        rec = t.record.overall if t.record and t.record.overall else None
        out.append(
            {
                "id": t.id,
                "name": team_label(t),
                "abbrev": t.abbrev,
                "wins": rec.wins if rec else None,
                "losses": rec.losses if rec else None,
                "ties": rec.ties if rec else None,
                "points": t.points,
                "seed": t.playoff_seed,
            }
        )
    return out


def standings(client: EspnFantasyBaseball) -> list[dict[str, Any]]:
    env = client.get_standings()
    rows = []
    for t in env.teams or []:
        rec = t.record.overall if t.record and t.record.overall else None
        rows.append(
            {
                "seed": t.playoff_seed or 999,
                "name": team_label(t),
                "wins": rec.wins if rec else None,
                "losses": rec.losses if rec else None,
                "ties": rec.ties if rec else None,
                "pct": round(rec.percentage, 3) if rec and rec.percentage is not None else None,
                "gb": rec.games_back if rec else None,
                "pf": rec.points_for if rec else None,
                "pa": rec.points_against if rec else None,
            }
        )
    rows.sort(key=lambda r: r["seed"])
    return rows


def roster(
    client: EspnFantasyBaseball,
    team_id: int,
    *,
    scoring_period_id: int | None = None,
    starts: bool = False,
) -> dict[str, Any]:
    env = client.get_team(team_id)
    team = find_team(env.teams or [], team_id)
    if team is None:
        return {"team_id": team_id, "name": None, "entries": []}
    entries = team.roster.entries if team.roster and team.roster.entries else []
    rows = [entry_row(e) for e in entries]
    if starts:
        sp = scoring_period_id or current_scoring_period(client)
        index = build_game_index(client)
        by_id = {entry_player(e).id: e for e in entries if entry_player(e)}
        for r in rows:
            p = entry_player(by_id[r["player_id"]]) if r["player_id"] in by_id else None
            if p and is_pitcher(p):
                st = starter_status(p, index, sp)
                r["start"] = status_badge(st["status"], st["plays"])
                r["opp"] = st["opponent"]
            else:
                r["start"] = ""
                r["opp"] = ""
    # active slots first, then bench, then IL; preserve slot order roughly
    rows.sort(key=lambda r: (not r["starting"], r["slot_id"] or 99))
    return {"team_id": team_id, "name": team_label(team), "entries": rows}


def roster_probables(
    client: EspnFantasyBaseball, team_id: int, *, scoring_period_id: int | None = None
) -> dict[str, Any]:
    """Pitchers on a team with their start status for a scoring period."""
    sp = scoring_period_id or current_scoring_period(client)
    index = build_game_index(client)
    env = client.get_team(team_id)
    team = find_team(env.teams or [], team_id)
    out: list[dict[str, Any]] = []
    for e in (team.roster.entries if team and team.roster and team.roster.entries else []):
        p = entry_player(e)
        if not p or not is_pitcher(p):
            continue
        st = starter_status(p, index, sp)
        out.append(
            {
                "slot": slot_label(e.lineup_slot_id),
                "name": p.full_name,
                "team": team_abbr(p.pro_team_id),
                "opponent": st["opponent"] or "(off)",
                "status": st["status"] or ("PLAYS" if st["plays"] else "OFF"),
                "player_id": p.id,
                "benched": e.lineup_slot_id in (16, 17),
            }
        )
    # probable starters first
    out.sort(key=lambda r: (r["status"] != PROBABLE, not r["benched"]))
    return {"team_id": team_id, "scoring_period_id": sp, "pitchers": out}


def free_agent_probables(
    client: EspnFantasyBaseball,
    *,
    scoring_period_id: int | None = None,
    limit: int = 75,
) -> dict[str, Any]:
    """Available free-agent starting pitchers who are PROBABLE for a period."""
    sp = scoring_period_id or current_scoring_period(client)
    index = build_game_index(client)
    env = client.get_free_agents(limit=limit, slot_ids=[14])  # SP slot
    players = env.model_extra.get("players") if env.model_extra else None
    out: list[dict[str, Any]] = []
    for item in players or []:
        pdict = item.get("player") if isinstance(item, dict) else None
        if not pdict:
            continue
        p = Player.model_validate(pdict)
        st = starter_status(p, index, sp)
        if st["status"] != PROBABLE:
            continue
        owned = (p.ownership or {}).get("percentOwned")
        out.append(
            {
                "name": p.full_name,
                "team": team_abbr(p.pro_team_id),
                "opponent": st["opponent"],
                "pct_owned": round(owned, 1) if owned is not None else None,
                "player_id": p.id,
            }
        )
    out.sort(key=lambda r: -(r["pct_owned"] or 0))
    return {"scoring_period_id": sp, "probables": out}


# ----------------------------------------------------------------------- #
# Lineup optimization (multi-day)
# ----------------------------------------------------------------------- #


def _roster_state(client: EspnFantasyBaseball, team_id: int, sp: int):
    """Return (players, current_slot, quality, names) for a team at a period."""
    env = (
        client.get_team(team_id)
        if sp is None
        else client.get_roster(team_id, scoring_period_id=sp)
    )
    team = find_team(env.teams or [], team_id)
    players: list[Player] = []
    current_slot: dict[int, int] = {}
    quality: dict[int, float] = {}
    names: dict[int, str] = {}
    for e in (team.roster.entries if team and team.roster and team.roster.entries else []):
        p = entry_player(e)
        if not p or p.id is None:
            continue
        players.append(p)
        current_slot[p.id] = e.lineup_slot_id
        # percentOwned is the reliable quality proxy; applied_stat_total is noisy
        # on future-day reads (it's that single day's projection, ~0 for many).
        own = (p.ownership or {}).get("percentOwned")
        quality[p.id] = float(own) if own is not None else 0.0
        names[p.id] = p.full_name or str(p.id)
    return players, current_slot, quality, names


def _summarize_day(opt, index, starter_status, is_pitcher, sp, players, names, target, moves):
    starters_playing = 0
    for pid, slot in target.items():
        if slot in (opt.BENCH, opt.IL):
            continue
        p = next((x for x in players if x.id == pid), None)
        if p and starter_status(p, index, sp)["plays"]:
            starters_playing += 1
    changes = [
        {"player_id": pid, "name": names.get(pid, str(pid)),
         "from": slot_label(frm), "to": slot_label(to)}
        for pid, frm, to in moves
    ]
    probable_starts = [
        names.get(pid) for pid, slot in target.items()
        if slot == opt.P_SLOT
        and (p := next((x for x in players if x.id == pid), None))
        and is_pitcher(p) and starter_status(p, index, sp)["status"] == "PROBABLE"
    ]
    return {
        "scoring_period_id": sp,
        "moves": moves,
        "changes": changes,
        "starters_playing": starters_playing,
        "probable_sp_started": [n for n in probable_starts if n],
    }


def _blocked_starts(
    players, index, week, cap, quality_fn
) -> tuple[dict[int, set[int]], int]:
    """Enforce the weekly SP-start cap: keep the best ``cap`` probable starts,
    block the rest. Returns ({scoring_period: {pitcher_ids_to_bench}}, total_starts).
    """
    from espn_fantasy_baseball.cli.probables import is_pitcher, starter_status

    events = []  # (quality, pid, sp)
    for p in players:
        if not is_pitcher(p):
            continue
        for sp in week:
            if starter_status(p, index, sp)["status"] == "PROBABLE":
                events.append((quality_fn(p), p.id, sp))
    total = len(events)
    if cap is None or total <= cap:
        return {}, total
    events.sort(key=lambda e: -e[0])  # best quality kept
    blocked: dict[int, set[int]] = {}
    for _q, pid, sp in events[cap:]:
        blocked.setdefault(sp, set()).add(pid)
    return blocked, total


def optimize_week(
    client: EspnFantasyBaseball,
    team_id: int,
    *,
    start_period: int | None = None,
    days: int = 7,
) -> dict[str, Any]:
    """Preview optimal lineups for the next ``days`` scoring periods (no writes).

    ESPN lineups carry forward (a day's lineup propagates to later days until
    they lock), so we thread each day's target lineup forward as the assumed
    starting state for the next day — otherwise the preview double-counts moves
    that an earlier day already made. Respects the league's SP-start cap.
    """
    from espn_fantasy_baseball.cli import optimize as opt
    from espn_fantasy_baseball.cli import stats
    from espn_fantasy_baseball.cli.probables import build_game_index, is_pitcher, starter_status

    current = current_scoring_period(client)
    start = start_period or (current + 1)
    week = range(start, start + days)
    slot_counts = client.get_settings().settings.roster_settings.lineup_slot_counts or {}
    index = build_game_index(client)
    cap = stats.start_cap(client)

    roster_players, _, _, _ = _roster_state(client, team_id, start)
    blocked, total_starts = _blocked_starts(
        roster_players, index, week, cap, stats.pitcher_quality
    )

    periods: list[dict[str, Any]] = []
    carried: dict[int, int] | None = None
    for sp in week:
        players, read_slot, quality, names = _roster_state(client, team_id, sp)
        current_slot = carried if carried is not None else read_slot
        target = opt.optimize_period(
            players, current_slot, slot_counts, index, sp,
            quality=lambda p, q=quality: q.get(p.id, 0.0),
            exclude_from_start=blocked.get(sp, set()),
        )
        moves = opt.diff_moves(current_slot, target)
        per = _summarize_day(
            opt, index, starter_status, is_pitcher, sp, players, names, target, moves
        )
        per["future"] = sp != current
        periods.append(per)
        carried = target  # propagate this day's lineup forward
    return {
        "team_id": team_id, "start_period": start, "days": days,
        "start_cap": cap, "projected_starts": total_starts, "periods": periods,
    }


def apply_optimization(
    client: EspnFantasyBaseball,
    team_id: int,
    *,
    start_period: int | None = None,
    days: int = 7,
) -> list[dict[str, Any]]:
    """Optimize and apply day-by-day, re-reading the carried-forward state each day.

    Because each applied day propagates forward, we recompute against fresh reads
    rather than a stale precomputed plan (which would hit "already in slot").
    Respects the league's SP-start cap.
    """
    from espn_fantasy_baseball.cli import optimize as opt
    from espn_fantasy_baseball.cli import stats
    from espn_fantasy_baseball.cli.probables import build_game_index

    current = current_scoring_period(client)
    start = start_period or (current + 1)
    week = range(start, start + days)
    slot_counts = client.get_settings().settings.roster_settings.lineup_slot_counts or {}
    index = build_game_index(client)
    cap = stats.start_cap(client)
    roster_players, _, _, _ = _roster_state(client, team_id, start)
    blocked, _ = _blocked_starts(roster_players, index, week, cap, stats.pitcher_quality)

    results = []
    for sp in week:
        players, current_slot, quality, _ = _roster_state(client, team_id, sp)
        target = opt.optimize_period(
            players, current_slot, slot_counts, index, sp,
            quality=lambda p, q=quality: q.get(p.id, 0.0),
            exclude_from_start=blocked.get(sp, set()),
        )
        moves = opt.diff_moves(current_slot, target)
        if not moves:
            results.append({"scoring_period_id": sp, "status": "no change"})
            continue
        try:
            client.set_lineup(team_id, moves, scoring_period_id=sp, future=sp != current)
            results.append({"scoring_period_id": sp, "status": "ok", "moves": len(moves)})
        except Exception as e:  # noqa: BLE001 — surface ESPN's message per day, keep going
            results.append({"scoring_period_id": sp, "status": "FAILED", "error": str(e)[-200:]})
    return results


def streamers(
    client: EspnFantasyBaseball,
    *,
    start_period: int | None = None,
    days: int = 7,
    limit: int = 120,
) -> dict[str, Any]:
    """Rank available free-agent SPs for the week by probable starts + real ERA.

    Surfaces actual performance (ERA/WHIP/K) alongside start count and ownership,
    so streaming picks are made on stats, not roster%.
    """
    from espn_fantasy_baseball.cli import stats
    from espn_fantasy_baseball.cli.probables import build_game_index, starter_status

    current = current_scoring_period(client)
    start = start_period or (current + 1)
    week = range(start, start + days)
    index = build_game_index(client)
    env = client.get_free_agents(limit=limit, slot_ids=[14])
    players = env.model_extra.get("players") if env.model_extra else None
    out: list[dict[str, Any]] = []
    for item in players or []:
        pdict = item.get("player") if isinstance(item, dict) else None
        if not pdict:
            continue
        p = Player.model_validate(pdict)
        starts = [
            (sp, starter_status(p, index, sp)["opponent"])
            for sp in week
            if starter_status(p, index, sp)["status"] == "PROBABLE"
        ]
        if not starts:
            continue
        line = stats.pitcher_line(p) or {}
        owned = (p.ownership or {}).get("percentOwned")
        out.append({
            "name": p.full_name, "team": team_abbr(p.pro_team_id), "player_id": p.id,
            "n_starts": len(starts),
            "start_days": [{"period": sp, "opp": opp} for sp, opp in starts],
            "ERA": line.get("ERA"), "WHIP": line.get("WHIP"),
            "K": line.get("K"), "IP": line.get("IP"),
            "pct_owned": round(owned, 1) if owned is not None else None,
        })
    # most starts first, then best (lowest) ERA among arms with enough innings
    out.sort(key=lambda r: (-r["n_starts"], r["ERA"] if r["ERA"] is not None else 99))
    return {"start_period": start, "days": days, "candidates": out}


def matchup(
    client: EspnFantasyBaseball, team_id: int, *, matchup_period_id: int | None = None
) -> dict[str, Any]:
    """Your head-to-head matchup: totals, margin, and the day-by-day flow.

    (ESPN doesn't return the per-player boxscore roster for this view, so this is
    team-level — but the daily scores are the real story of a weekly matchup.)
    """
    if matchup_period_id is None:
        status = client.get_settings().status
        matchup_period_id = status.current_matchup_period if status else 1
    env = client.get_matchup(matchup_period_id)
    names = _team_names(client)
    mine = None
    for m in env.schedule or []:
        if m.matchup_period_id != matchup_period_id:
            continue  # the envelope carries the whole season schedule
        for side, opp in ((m.home, m.away), (m.away, m.home)):
            if side and side.team_id == team_id:
                mine = (side, opp, m.winner, side is m.home)
    if mine is None:
        return {"matchup_period": matchup_period_id, "found": False}
    side, opp, winner, i_am_home = mine
    my_pts = side.total_points or 0
    opp_pts = (opp.total_points or 0) if opp else 0
    my_daily = side.points_by_scoring_period or {}
    opp_daily = (opp.points_by_scoring_period or {}) if opp else {}
    days = sorted({int(k) for k in (*my_daily, *opp_daily)})
    daily = [
        {"period": d, "mine": my_daily.get(str(d), 0.0), "theirs": opp_daily.get(str(d), 0.0)}
        for d in days
    ]
    result = "won" if winner == ("HOME" if i_am_home else "AWAY") else (
        "lost" if winner in ("HOME", "AWAY") else "in progress")
    return {
        "matchup_period": matchup_period_id,
        "found": True,
        "me": names.get(team_id, f"Team {team_id}"),
        "opponent": names.get(opp.team_id if opp else None, "?"),
        "my_points": round(my_pts, 1),
        "opp_points": round(opp_pts, 1),
        "margin": round(my_pts - opp_pts, 1),
        "leading": my_pts >= opp_pts,
        "status": result,
        "daily": daily,
    }


def injuries(client: EspnFantasyBaseball, team_id: int) -> list[dict[str, Any]]:
    """Rostered players who are not healthy (IL / day-to-day / out).

    Prefers the *player's* injury_status — the roster entry's copy is often a
    stale `NORMAL` even for players parked on IL. Anyone in an IL slot is always
    included.
    """
    healthy = {None, "ACTIVE", "NORMAL"}
    il_slot = 17
    env = client.get_team(team_id)
    team = find_team(env.teams or [], team_id)
    out = []
    for e in (team.roster.entries if team and team.roster and team.roster.entries else []):
        p = entry_player(e)
        status = (p.injury_status if p else None) or e.injury_status
        on_il = e.lineup_slot_id == il_slot
        if status in healthy and not on_il:
            continue
        out.append({
            "name": p.full_name if p else "?",
            "team": team_abbr(p.pro_team_id if p else None),
            "slot": slot_label(e.lineup_slot_id),
            "status": status if status not in healthy else "IL",
            "player_id": p.id if p else None,
        })
    return out


def scoreboard(
    client: EspnFantasyBaseball,
    *,
    scoring_period_id: int | None = None,
    matchup_period_id: int | None = None,
) -> list[dict[str, Any]]:
    """Matchups for a single matchup period (defaults to the current one).

    The scoreboard envelope contains the *whole season* schedule; ESPN doesn't
    scope it server-side, so we filter to one matchup period here.
    """
    env = client.get_scoreboard(scoring_period_id=scoring_period_id)
    if matchup_period_id is None:
        status = client.get_settings().status
        matchup_period_id = status.current_matchup_period if status else None
    name_by_id = _team_names(client)
    out = []
    for m in env.schedule or []:
        if matchup_period_id is not None and m.matchup_period_id != matchup_period_id:
            continue
        home = m.home
        away = m.away
        out.append(
            {
                "period": m.matchup_period_id,
                "home": name_by_id.get(home.team_id if home else None, "?"),
                "home_pts": home.total_points if home else None,
                "away": name_by_id.get(away.team_id if away else None, "?"),
                "away_pts": away.total_points if away else None,
                "winner": m.winner,
            }
        )
    return out


def schedule(client: EspnFantasyBaseball) -> list[dict[str, Any]]:
    env = client.get_schedule()
    name_by_id = _team_names(client)
    out = []
    for m in env.schedule or []:
        out.append(
            {
                "period": m.matchup_period_id,
                "home": name_by_id.get(m.home.team_id if m.home else None, "?"),
                "home_pts": m.home.total_points if m.home else None,
                "away": name_by_id.get(m.away.team_id if m.away else None, "?"),
                "away_pts": m.away.total_points if m.away else None,
                "winner": m.winner,
            }
        )
    return out


def free_agents(
    client: EspnFantasyBaseball,
    *,
    limit: int = 25,
    slot_ids: list[int] | None = None,
    scoring_period_id: int | None = None,
) -> list[dict[str, Any]]:
    env = client.get_free_agents(
        limit=limit, slot_ids=slot_ids, scoring_period_id=scoring_period_id
    )
    players = env.model_extra.get("players") if env.model_extra else None
    out: list[dict[str, Any]] = []
    if not isinstance(players, list):
        return out
    for item in players:
        pl = item.get("player", {}) if isinstance(item, dict) else {}
        owned = pl.get("ownership", {}) or {}
        out.append(
            {
                "id": pl.get("id"),
                "name": pl.get("fullName"),
                "team": team_abbr(pl.get("proTeamId")),
                "pos": pl.get("defaultPositionId"),
                "pct_owned": round(owned.get("percentOwned", 0), 1)
                if owned.get("percentOwned") is not None
                else None,
                "status": item.get("status") if isinstance(item, dict) else None,
            }
        )
    return out


def player_card(
    client: EspnFantasyBaseball, query: str, *, with_news: bool = True
) -> dict[str, Any]:
    res = resolve_player(client, query)
    if res.ambiguous:
        return {"query": query, "found": False, "ambiguous": True,
                "candidates": [{"player_id": c["player_id"], "name": c["name"]}
                               for c in res.candidates]}
    if not res.found:
        return {"query": query, "found": False}
    from espn_fantasy_baseball.cli import stats
    from espn_fantasy_baseball.cli.probables import is_pitcher

    pid, display = res.player_id, res.name
    env = client.get_player_card(pid)
    players = env.model_extra.get("players") if env.model_extra else None
    info: dict[str, Any] = {}
    line: dict[str, Any] | None = None
    if isinstance(players, list) and players:
        pl = players[0].get("player", {}) if isinstance(players[0], dict) else {}
        info = {
            "id": pl.get("id"),
            "name": pl.get("fullName") or display,
            "team": team_abbr(pl.get("proTeamId")),
            "injury_status": pl.get("injuryStatus"),
            "outlook": pl.get("seasonOutlook"),
        }
        model = Player.model_validate(pl)
        line = stats.pitcher_line(model) if is_pitcher(model) else stats.hitter_line(model)
    result: dict[str, Any] = {
        "query": query, "found": True, "player_id": pid, "info": info, "line": line,
    }
    if with_news:
        try:
            news = client.get_player_news([pid], days=30)
            items = news.feed or []
            result["news"] = [
                {"date": n.published, "headline": n.headline} for n in items[:5]
            ]
        except Exception:
            result["news"] = []
    return result


def draft(client: EspnFantasyBaseball, *, limit: int = 30) -> list[dict[str, Any]]:
    env = client.get_draft_recap()
    picks = env.draft_detail.picks if env.draft_detail and env.draft_detail.picks else []
    name_by_id = _team_names(client)
    out = []
    for p in picks[:limit]:
        out.append(
            {
                "overall": p.overall_pick_number,
                "round": p.round_id,
                "team": name_by_id.get(p.team_id, p.team_id),
                "player_id": p.player_id,
                "keeper": p.keeper,
                "bid": p.bid_amount,
            }
        )
    return out


def transactions(client: EspnFantasyBaseball, *, limit: int = 40) -> list[dict[str, Any]]:
    env = client.get_transactions()
    raw = env.model_extra.get("transactions") if env.model_extra else None
    out: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for t in raw[:limit]:
            if not isinstance(t, dict):
                continue
            out.append(
                {
                    "type": t.get("type"),
                    "status": t.get("status"),
                    "team_id": t.get("teamId"),
                    "period": t.get("scoringPeriodId"),
                    "bid": t.get("bidAmount"),
                    "items": len(t.get("items", []) or []),
                }
            )
    return out


def season_state(client: EspnFantasyBaseball) -> dict[str, Any]:
    state = client.get_season_state()
    sp = state.current_scoring_period
    return {
        "current_scoring_period": sp.id if sp else None,
        "season_id": getattr(state, "season_id", None),
    }


# ----------------------------------------------------------------------- #
# Write actions — each returns a plan dict so the CLI can show it (dry-run)
# and then execute. ``execute`` toggles EXECUTE vs PENDING/no-send.
# ----------------------------------------------------------------------- #


def _ambiguous(res, role: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": f"{role} {res.query!r} is ambiguous — {len(res.candidates)} matches",
        "candidates": [
            {"player_id": c["player_id"], "name": c["name"]} for c in res.candidates
        ],
    }


def plan_move(
    client: EspnFantasyBaseball,
    team_id: int,
    player_query: str,
    to_slot: str,
    *,
    scoring_period_id: int | None = None,
) -> dict[str, Any]:
    """Resolve a single lineup move into a plan with the exact request payload."""
    env = client.get_team(team_id)
    team = find_team(env.teams or [], team_id)
    if team is None:
        return {"ok": False, "error": f"team {team_id} not found"}
    res = resolve_player_in_roster(team, player_query)
    if res.ambiguous:
        return _ambiguous(res, "player")
    if not res.found:
        return {"ok": False, "error": f"player {player_query!r} not on roster"}
    row = res.candidates[0]
    to_slot_id = SLOT_BY_NAME.get(to_slot.lower())
    if to_slot_id is None:
        return {"ok": False, "error": f"unknown slot {to_slot!r}"}
    current = current_scoring_period(client)
    sp = scoring_period_id or current
    future = sp != current  # ESPN needs FUTURE_ROSTER for non-current periods
    move = (row["player_id"], row["slot_id"], to_slot_id)
    payload = writes.lineup_transaction(
        team_id=team_id, scoring_period_id=sp, moves=[move],
        member_id=client.swid or "", future=future,
    )
    return {
        "ok": True,
        "team_id": team_id,
        "scoring_period_id": sp,
        "future": future,
        "player_id": row["player_id"],
        "player_name": row["name"],
        "from_slot": row["slot"],
        "to_slot": slot_label(to_slot_id),
        "move": move,
        "payload": payload,
    }


def execute_move(client: EspnFantasyBaseball, plan: dict[str, Any]) -> dict[str, Any]:
    return client.set_lineup(
        plan["team_id"], [plan["move"]],
        scoring_period_id=plan["scoring_period_id"], future=plan.get("future", False),
    )


def plan_add_drop(
    client: EspnFantasyBaseball,
    team_id: int,
    *,
    add: str | None = None,
    drop: str | None = None,
    bid: int = 0,
    waiver: bool = False,
    scoring_period_id: int | None = None,
) -> dict[str, Any]:
    add_id = add_name = None
    drop_id = drop_name = None
    if add:
        res = resolve_player(client, add)
        if res.ambiguous:
            return _ambiguous(res, "add player")
        if not res.found:
            return {"ok": False, "error": f"could not resolve add player {add!r}"}
        add_id, add_name = res.player_id, res.name
    if drop:
        # prefer matching on the roster for drops (that's what can be dropped)
        env = client.get_team(team_id)
        team = find_team(env.teams or [], team_id)
        res = resolve_player_in_roster(team, drop) if team else resolve_player(client, drop)
        if res.ambiguous:
            return _ambiguous(res, "drop player")
        if not res.found:
            return {"ok": False, "error": f"could not resolve drop player {drop!r} on roster"}
        drop_id, drop_name = res.player_id, res.name
    if add_id is None and drop_id is None:
        return {"ok": False, "error": "specify --add and/or --drop"}
    sp = scoring_period_id or current_scoring_period(client)
    payload = writes.free_agent_transaction(
        team_id=team_id, scoring_period_id=sp, member_id=client.swid or "",
        add_player_id=add_id, drop_player_id=drop_id, bid_amount=bid, waiver=waiver,
    )
    return {
        "ok": True,
        "team_id": team_id,
        "scoring_period_id": sp,
        "add_id": add_id,
        "add_name": add_name,
        "drop_id": drop_id,
        "drop_name": drop_name,
        "bid": bid,
        "waiver": waiver,
        "payload": payload,
    }


def execute_add_drop(client: EspnFantasyBaseball, plan: dict[str, Any]) -> dict[str, Any]:
    return client.add_drop(
        plan["team_id"],
        scoring_period_id=plan["scoring_period_id"],
        add_player_id=plan["add_id"],
        drop_player_id=plan["drop_id"],
        bid_amount=plan["bid"],
        waiver=plan["waiver"],
    )


# ----------------------------------------------------------------------- #
# internal
# ----------------------------------------------------------------------- #

_TEAM_NAME_CACHE: dict[int, dict[int | None, str]] = {}


def _team_names(client: EspnFantasyBaseball) -> dict[int | None, str]:
    key = id(client)
    if key not in _TEAM_NAME_CACHE:
        env = client.get_teams()
        _TEAM_NAME_CACHE[key] = {t.id: team_label(t) for t in (env.teams or [])}
    return _TEAM_NAME_CACHE[key]


def stat_line(stats: dict[str, float] | None) -> str:
    """Render a {stat_id: value} dict as 'HR:12 RBI:40 ...' for display."""
    if not stats:
        return ""
    parts = []
    for sid, val in stats.items():
        label = resolve_stat(sid) or str(sid)
        parts.append(f"{label}:{val:g}")
    return " ".join(parts)
