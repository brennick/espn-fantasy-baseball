"""``fb`` — command-line interface for ESPN Fantasy Baseball.

Usage:
    fb config set --league 12345 --season 2026 --team 4 \
        --swid '{...}' --s2 '<cookie>'
    fb standings
    fb roster
    fb freeagents --pos SP --limit 15
    fb move "Skubal" SP
    fb add "Some Reliever" --drop "Tired Closer"

Read commands work against the configured league. Write commands need ESPN
credentials and prompt for confirmation (skip with --yes, preview with --dry-run).
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

import httpx

from espn_fantasy_baseball import writes
from espn_fantasy_baseball.cli import actions, config, render
from espn_fantasy_baseball.cli.helpers import SLOT_BY_NAME, resolve_player_id
from espn_fantasy_baseball.client import EspnFantasyBaseball

# --------------------------------------------------------------------------- #
# Client construction
# --------------------------------------------------------------------------- #


def _client(cfg: config.Config) -> EspnFantasyBaseball:
    league_id, season_id = config.require_league(cfg)
    return EspnFantasyBaseball(
        league_id, season_id, swid=cfg.swid, espn_s2=cfg.espn_s2
    )


def _confirm(prompt: str, *, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        render.warn("refusing to run a write without --yes in a non-interactive shell")
        return False
    try:
        return input(f"{prompt} [y/N] ").strip().lower() in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False


def _show_candidates(plan: dict[str, Any]) -> None:
    """When a player query is ambiguous, list the matches and bail loudly."""
    cands = plan.get("candidates") or []
    render.warn(plan.get("error", "ambiguous player"))
    render.warn("candidates (re-run with the exact id or a more specific name):")
    for c in cands:
        render.warn(f"    {c['player_id']}  {c['name']}")


def _show_payload(payload: dict[str, Any], cfg: config.Config) -> None:
    """Print the transaction body that will be POSTed to ESPN, with the SWID cookie masked."""
    render.echo("\nrequest payload (POST .../transactions/):")
    render.echo(config.hide_swid(render.as_json(payload), cfg))


def _show_done(response: dict[str, Any], cfg: config.Config) -> None:
    render.echo(config.hide_swid(f"done. response: {response}" if response else "done.", cfg))


# --------------------------------------------------------------------------- #
# Read command handlers
# --------------------------------------------------------------------------- #


def cmd_config_show(args: argparse.Namespace, cfg: config.Config) -> int:
    render.echo(render.kv(config.redacted(cfg)))
    render.echo(f"\nconfig file: {config.CONFIG_PATH}"
                f"  ({'exists' if config.CONFIG_PATH.exists() else 'not created yet'})")
    return 0


def cmd_config_set(args: argparse.Namespace, cfg: config.Config) -> int:
    swid = args.swid
    if swid and not swid.startswith("{"):
        swid = "{" + swid + "}"
    new = config.update(
        league_id=args.league,
        season_id=args.season,
        team_id=args.team,
        swid=swid,
        espn_s2=args.s2,
    )
    render.echo(f"saved → {config.CONFIG_PATH}")
    render.echo(render.kv(config.redacted(new)))
    return 0


def cmd_whoami(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        summary = actions.league_summary(c)
        if args.json:
            render.echo(render.as_json({"league": summary, "team_id": cfg.team_id}))
            return 0
        render.echo(render.heading("League"))
        render.echo(render.kv(summary))
        if cfg.team_id is not None:
            r = actions.roster(c, cfg.team_id)
            render.echo(render.heading(f"Your team: {r['name']} (id {cfg.team_id})"))
            _print_roster(r)
        else:
            render.echo("\n(no team_id configured — run `fb config set --team <id>`)")
    return 0


def cmd_league(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        data = actions.league_summary(c)
    _emit(args, data, lambda: render.echo(render.kv(data)))
    return 0


def cmd_teams(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        rows = actions.teams(c)
    _emit(args, rows, lambda: render.echo(render.table(
        ["id", "team", "W", "L", "T", "pts", "seed"],
        [[r["id"], r["name"], r["wins"], r["losses"], r["ties"], r["points"], r["seed"]]
         for r in rows],
    )))
    return 0


def cmd_standings(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        rows = actions.standings(c)
    _emit(args, rows, lambda: render.echo(render.table(
        ["#", "team", "W", "L", "T", "pct", "GB", "PF", "PA"],
        [[r["seed"], r["name"], r["wins"], r["losses"], r["ties"],
          r["pct"], r["gb"], r["pf"], r["pa"]] for r in rows],
    )))
    return 0


def _print_roster(r: dict[str, Any], *, starts: bool = False) -> None:
    if starts:
        rows = [[e["slot"], e["name"], e["team"], e.get("opp", ""),
                 e.get("start", ""), e["inj"], e["player_id"]] for e in r["entries"]]
        render.echo(render.table(
            ["slot", "player", "tm", "opp", "P?", "inj", "id"], rows))
    else:
        rows = [[e["slot"], e["name"], e["team"], e["inj"], e["player_id"]]
                for e in r["entries"]]
        render.echo(render.table(["slot", "player", "tm", "inj", "id"], rows))


def cmd_roster(args: argparse.Namespace, cfg: config.Config) -> int:
    team_id = args.team if args.team is not None else config.require_team(cfg)
    with _client(cfg) as c:
        r = actions.roster(c, team_id, scoring_period_id=args.period, starts=args.starts)
    _emit(args, r, lambda: (
        render.echo(render.heading(f"{r['name']} (id {team_id})")),
        _print_roster(r, starts=args.starts),
    ))
    return 0


def cmd_streamers(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        data = actions.streamers(c, start_period=args.period, days=args.days, limit=args.limit)
    if args.json:
        render.echo(render.as_json(data))
        return 0
    rows = []
    for r in data["candidates"][:args.top]:
        days = " ".join(f"SP{d['period']}{d['opp']}" for d in r["start_days"])
        rows.append([r["name"], r["team"], r["n_starts"], r["pts_per_start"],
                     r["proj_fpts"], r["ERA"], r["pct_owned"], days])
    render.echo(render.heading(
        f"Free-agent streamers — {data['days']}d from SP{data['start_period']} "
        f"(by starts × pts/start)"))
    render.echo(render.table(
        ["pitcher", "tm", "GS", "pts/GS", "projFP", "ERA", "%own", "start days"], rows))
    return 0


def cmd_probables(args: argparse.Namespace, cfg: config.Config) -> int:
    team_id = args.team if args.team is not None else config.require_team(cfg)
    with _client(cfg) as c:
        ros = actions.roster_probables(c, team_id, scoring_period_id=args.period)
        fas = (actions.free_agent_probables(c, scoring_period_id=args.period, limit=args.limit)
               if args.free_agents else None)
    if args.json:
        render.echo(render.as_json({"roster": ros, "free_agents": fas}))
        return 0
    sp = ros["scoring_period_id"]
    render.echo(render.heading(f"Your probable starters — scoring period {sp}"))
    render.echo(render.table(
        ["slot", "pitcher", "tm", "opp", "status"],
        [[p["slot"], p["name"], p["team"], p["opponent"], p["status"]] for p in ros["pitchers"]],
    ))
    if fas is not None:
        render.echo(render.heading("Available PROBABLE starters (streaming targets)"))
        render.echo(render.table(
            ["pitcher", "tm", "opp", "%own", "id"],
            [[p["name"], p["team"], p["opponent"], p["pct_owned"], p["player_id"]]
             for p in fas["probables"]],
        ))
    return 0


def cmd_optimize(args: argparse.Namespace, cfg: config.Config) -> int:
    team_id = args.team if args.team is not None else config.require_team(cfg)
    if args.apply:
        config.require_auth(cfg)
        if args.json:
            render.warn("--json only previews, so it can't be combined with --apply")
            return 2
    with _client(cfg) as c:
        plan = actions.optimize_week(c, team_id, start_period=args.period, days=args.days)
        if args.json:
            render.echo(render.as_json(plan))
            return 0
        total_moves = 0
        for per in plan["periods"]:
            sp = per["scoring_period_id"]
            hdr = f"Scoring period {sp}" + ("  (today)" if not per["future"] else "")
            render.echo(render.heading(hdr))
            if not per["changes"]:
                render.echo("  (already optimal — no changes)")
            else:
                for ch in per["changes"]:
                    render.echo(f"  {ch['name']:<22} {ch['from']:>4} → {ch['to']}")
                total_moves += len(per["changes"])
            extra = f"  {per['starters_playing']} starters playing"
            if per["probable_sp_started"]:
                extra += f"; probable SPs: {', '.join(per['probable_sp_started'])}"
            render.echo(extra)
        cap = plan.get("start_cap")
        ps = plan.get("projected_starts")
        if cap is not None:
            room = cap - ps
            note = (f"using best {cap} (capped)" if room < 0
                    else f"{room} start(s) of cap room left")
            render.echo(f"\nSP starts: {ps} projected / {cap} cap — {note}")
        render.echo(f"Total: {total_moves} moves across {len(plan['periods'])} days.")
        if not args.apply:
            render.echo("(dry-run — re-run with --apply to execute)")
            return 0
        if total_moves == 0:
            render.echo("Nothing to apply.")
            return 0
        if not _confirm(f"Apply {total_moves} lineup moves across {plan['days']} days?",
                        assume_yes=args.yes):
            render.echo("aborted")
            return 1
        results = actions.apply_optimization(
            c, team_id, start_period=args.period, days=args.days)
    render.echo("\nResult")
    for r in results:
        render.echo(f"  SP{r['scoring_period_id']}: {r['status']}"
                    + (f" ({r.get('moves')} moves)" if r.get("moves") else "")
                    + (f" — {r.get('error')}" if r.get("error") else ""))
        for ch in r.get("changes", []):
            render.echo(f"    {ch['name']:<22} {ch['from']:>4} → {ch['to']}")
    return 1 if any(r["status"] == "FAILED" for r in results) else 0


def cmd_matchup(args: argparse.Namespace, cfg: config.Config) -> int:
    team_id = args.team if args.team is not None else config.require_team(cfg)
    with _client(cfg) as c:
        data = actions.matchup(c, team_id, matchup_period_id=args.matchup_period)
    if args.json:
        render.echo(render.as_json(data))
        return 0
    if not data.get("found"):
        render.warn(f"no matchup found for team {team_id} in period {data['matchup_period']}")
        return 1
    render.echo(render.heading(
        f"Matchup period {data['matchup_period']} — {data['status']}"))
    render.echo(f"{data['me']}  {data['my_points']}   "
                f"{'leads' if data['leading'] else 'trails'} by {abs(data['margin'])}   "
                f"{data['opp_points']}  {data['opponent']}")
    render.echo("")
    render.echo(render.table(
        ["period", data["me"][:14], data["opponent"][:14], "day"],
        [[d["period"], round(d["mine"], 1), round(d["theirs"], 1),
          "✓" if d["mine"] > d["theirs"] else ("✗" if d["mine"] < d["theirs"] else "=")]
         for d in data["daily"]]))
    return 0


def cmd_trade_eval(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        data = actions.analyze_trade(c, send=args.send, receive=args.receive)
    if args.json:
        render.echo(render.as_json(data))
        return 1 if data["unresolved"] else 0
    if data["unresolved"]:
        for unr in data["unresolved"]:
            render.warn(f"no single player matches {unr!r} — use the full name or the id")
        return 1

    def side(label, lines, total):
        render.echo(render.heading(label))
        render.echo(render.table(
            ["player", "tm", "pos", "projFP", "pts/GS", "season", "injury"],
            [[x["name"], x["team"], x["kind"], x["proj_fpts"], x["pts_per_start"],
              x["season_fpts"], x.get("injury") or ""] for x in lines]))
        render.echo(f"  projected total: {total}")

    side("You send", data["send"], data["send_proj_total"])
    side("You receive", data["receive"], data["receive_proj_total"])
    render.echo(f"\nVerdict: {data['verdict']}  (Δ {data['delta']:+} projected pts)")
    return 0


def cmd_playoff_odds(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        data = actions.playoff_odds(c, sims=args.sims)
    if args.json:
        render.echo(render.as_json(data))
        return 0
    if not data["found"]:
        render.warn("no finished weeks yet, so there are no scores to base the odds on")
        return 1
    render.echo(render.heading(
        f"Playoff odds — top {data['playoff_spots']} make it, "
        f"{data['remaining_matchups']} matchups left, {data['sims']} sims"))
    render.echo(render.table(
        ["team", "record", "avg pts", "playoff %"],
        [[t["team"], t["record"], t["avg_pts"], f"{t['playoff_pct']}%"] for t in data["teams"]]))
    return 0


def cmd_injuries(args: argparse.Namespace, cfg: config.Config) -> int:
    team_id = args.team if args.team is not None else config.require_team(cfg)
    with _client(cfg) as c:
        rows = actions.injuries(c, team_id)
    if args.json:
        render.echo(render.as_json(rows))
        return 0
    if not rows:
        render.echo("No injuries — everyone's healthy. ✓")
        return 0
    render.echo(render.table(["player", "tm", "slot", "status"],
                             [[r["name"], r["team"], r["slot"], r["status"]] for r in rows]))
    return 0


def cmd_scoreboard(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        rows = actions.scoreboard(
            c, scoring_period_id=args.period, matchup_period_id=args.matchup_period
        )
    _emit(args, rows, lambda: render.echo(render.table(
        ["per", "away", "pts", "home", "pts", "winner"],
        [[r["period"], r["away"], r["away_pts"], r["home"], r["home_pts"], r["winner"]]
         for r in rows],
    )))
    return 0


def cmd_schedule(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        rows = actions.schedule(c)
    _emit(args, rows, lambda: render.echo(render.table(
        ["per", "away", "pts", "home", "pts", "winner"],
        [[r["period"], r["away"], r["away_pts"], r["home"], r["home_pts"], r["winner"]]
         for r in rows],
    )))
    return 0


def cmd_freeagents(args: argparse.Namespace, cfg: config.Config) -> int:
    slot_ids = None
    if args.pos:
        slot_ids = [SLOT_BY_NAME[args.pos]]
    with _client(cfg) as c:
        rows = actions.free_agents(c, limit=args.limit, slot_ids=slot_ids)
    _emit(args, rows, lambda: render.echo(render.table(
        ["id", "player", "tm", "pos", "projFP", "season", "%own", "status"],
        [[r["id"], r["name"], r["team"], r["pos"], r["proj_fpts"], r["season_fpts"],
          r["pct_owned"], r["status"]] for r in rows],
    )))
    return 0


def cmd_player(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        data = actions.player_card(c, args.query, with_news=not args.no_news)
    if args.json:
        render.echo(render.as_json(data))
        return 0
    if not data.get("found"):
        if data.get("ambiguous"):
            render.warn(f"{args.query!r} is ambiguous — matches:")
            for c in data.get("candidates", []):
                render.warn(f"    {c['player_id']}  {c['name']}")
        else:
            render.warn(f"no player matched {args.query!r}")
        return 1
    info = data.get("info", {})
    line = data.get("line")
    if line:
        render.echo(render.kv({k: v for k, v in line.items() if v is not None}))
        render.echo("")
    render.echo(render.kv({k: v for k, v in info.items() if not isinstance(v, (dict, list))}))
    for n in data.get("news", []) or []:
        render.echo(f"  • {n.get('date', '')[:10]}  {n.get('headline')}")
    return 0


def cmd_news(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        ids = []
        for q in args.players:
            pid, _ = resolve_player_id(c, q)
            if pid:
                ids.append(pid)
        if not ids:
            render.warn("no players resolved")
            return 1
        news = c.get_player_news(ids, days=args.days)
        items = news.feed or []
    if args.json:
        render.echo(render.as_json([i.model_dump() for i in items]))
        return 0
    for n in items:
        render.echo(f"{(n.published or '')[:10]}  {n.headline}")
    return 0


def cmd_draft(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        rows = actions.draft(c, limit=args.limit)
    _emit(args, rows, lambda: render.echo(render.table(
        ["pick", "rd", "team", "player_id", "bid"],
        [[r["overall"], r["round"], r["team"], r["player_id"], r["bid"]] for r in rows],
    )))
    return 0


def cmd_transactions(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        rows = actions.transactions(c, limit=args.limit)
    _emit(args, rows, lambda: render.echo(render.table(
        ["type", "status", "team", "per", "bid", "#items"],
        [[r["type"], r["status"], r["team_id"], r["period"], r["bid"], r["items"]]
         for r in rows],
    )))
    return 0


def cmd_season(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        data = actions.season_state(c)
    _emit(args, data, lambda: render.echo(render.kv(data)))
    return 0


def cmd_mlb(args: argparse.Namespace, cfg: config.Config) -> int:
    with _client(cfg) as c:
        data = c.get_mlb_games(args.date)
    render.echo(render.as_json(data))
    return 0


# --------------------------------------------------------------------------- #
# Write command handlers
# --------------------------------------------------------------------------- #


def cmd_move(args: argparse.Namespace, cfg: config.Config) -> int:
    config.require_auth(cfg)
    team_id = args.team if args.team is not None else config.require_team(cfg)
    with _client(cfg) as c:
        plan = actions.plan_move(c, team_id, args.player, args.slot, scoring_period_id=args.period)
        if not plan.get("ok"):
            if plan.get("candidates"):
                _show_candidates(plan)
            else:
                render.warn(f"cannot plan move: {plan.get('error')}")
            return 1
        render.echo(
            f"MOVE  {plan['player_name']} (id {plan['player_id']}): "
            f"{plan['from_slot']} → {plan['to_slot']}  "
            f"[team {team_id}, scoring period {plan['scoring_period_id']}]"
        )
        _show_payload(plan["payload"], cfg)
        if args.dry_run:
            render.echo("(dry-run — not sent)")
            return 0
        if not _confirm("Apply this lineup move?", assume_yes=args.yes):
            render.echo("aborted")
            return 1
        resp = actions.execute_move(c, plan)
    _show_done(resp, cfg)
    return 0


def cmd_bench(args: argparse.Namespace, cfg: config.Config) -> int:
    args.slot = "bench"
    return cmd_move(args, cfg)


def cmd_add(args: argparse.Namespace, cfg: config.Config) -> int:
    if args.bid and not args.waiver:
        render.warn("--bid only applies to a waiver claim, so it needs --waiver")
        return 2
    return _add_drop(args, cfg, add=args.player, drop=args.drop)


def cmd_drop(args: argparse.Namespace, cfg: config.Config) -> int:
    return _add_drop(args, cfg, add=None, drop=args.player)


def _add_drop(args: argparse.Namespace, cfg: config.Config, *, add, drop) -> int:
    config.require_auth(cfg)
    team_id = args.team if args.team is not None else config.require_team(cfg)
    with _client(cfg) as c:
        plan = actions.plan_add_drop(
            c, team_id, add=add, drop=drop,
            bid=getattr(args, "bid", 0), waiver=getattr(args, "waiver", False),
            scoring_period_id=args.period,
        )
        if not plan.get("ok"):
            if plan.get("candidates"):
                _show_candidates(plan)
            else:
                render.warn(f"cannot plan transaction: {plan.get('error')}")
            return 1
        kind = "WAIVER CLAIM" if plan["waiver"] else "FREE-AGENT MOVE"
        desc = []
        if plan["add_id"]:
            desc.append(f"ADD {plan['add_name']} (id {plan['add_id']})")
        if plan["drop_id"]:
            desc.append(f"DROP {plan['drop_name']} (id {plan['drop_id']})")
        bid = f", bid ${plan['bid']}" if plan["waiver"] else ""
        render.echo(f"{kind}: {'  '.join(desc)}  [team {team_id}, "
                    f"scoring period {plan['scoring_period_id']}{bid}]")
        _show_payload(plan["payload"], cfg)
        if args.dry_run:
            render.echo("(dry-run — not sent)")
            return 0
        if not _confirm("Submit this transaction?", assume_yes=args.yes):
            render.echo("aborted")
            return 1
        resp = actions.execute_add_drop(c, plan)
    _show_done(resp, cfg)
    return 0


def cmd_trade(args: argparse.Namespace, cfg: config.Config) -> int:
    config.require_auth(cfg)
    from_team = args.team if args.team is not None else config.require_team(cfg)
    with _client(cfg) as c:
        sp = args.period or actions.current_scoring_period(c)
        render.echo(
            f"TRADE PROPOSAL from team {from_team} to team {args.to}: "
            f"send {args.send} ↔ receive {args.receive}  [scoring period {sp}]"
        )
        trade = {
            "from_team_id": from_team, "to_team_id": args.to, "scoring_period_id": sp,
            "send_player_ids": args.send, "receive_player_ids": args.receive,
        }
        _show_payload(writes.trade_transaction(**trade, member_id=c.swid or ""), cfg)
        if args.dry_run:
            render.echo("(dry-run — not sent)")
            return 0
        if not _confirm("Send this trade proposal?", assume_yes=args.yes):
            render.echo("aborted")
            return 1
        resp = c.propose_trade(**trade)
    _show_done(resp, cfg)
    return 0


# --------------------------------------------------------------------------- #
# Output helper
# --------------------------------------------------------------------------- #


def _emit(args: argparse.Namespace, data: Any, render_fn) -> None:
    if getattr(args, "json", False):
        render.echo(render.as_json(data))
    else:
        render_fn()


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #


def _positive(text: str) -> int:
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError("must be a whole number, 1 or more")
    return int(text)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fb", description="ESPN Fantasy Baseball CLI")
    p.add_argument("--league", type=int, help="override configured league id")
    p.add_argument("--season", type=int, help="override configured season id")
    sub = p.add_subparsers(dest="command", required=True)

    # Shared flags placed on each subcommand so they work *after* the command
    # name (e.g. `fb standings --json`). Kept off the top-level parser to avoid
    # argparse clobbering them with subparser defaults.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--team", type=int, help="override configured team id")
    common.add_argument("--json", action="store_true", help="emit raw JSON")

    def add(name, handler, help_text, parents=(), **kw):
        sp = sub.add_parser(name, help=help_text, parents=[common, *parents], **kw)
        sp.set_defaults(handler=handler)
        return sp

    # config
    cfg_p = sub.add_parser("config", help="view or set configuration")
    cfg_sub = cfg_p.add_subparsers(dest="config_cmd", required=True)
    cfg_sub.add_parser("show", help="show current config").set_defaults(handler=cmd_config_show)
    cset = cfg_sub.add_parser("set", help="set config values")
    cset.add_argument("--league", type=int)
    cset.add_argument("--season", type=int)
    cset.add_argument("--team", type=int)
    cset.add_argument("--swid")
    cset.add_argument("--s2", help="the espn_s2 cookie value")
    cset.set_defaults(handler=cmd_config_set)

    add("whoami", cmd_whoami, "league summary + your roster")
    add("league", cmd_league, "league settings summary")
    add("teams", cmd_teams, "all teams with records")
    add("standings", cmd_standings, "league standings")

    rp = add("roster", cmd_roster, "show a team roster")
    rp.add_argument("--period", type=int, help="scoring period id")
    rp.add_argument("--starts", action="store_true",
                    help="show probable-starter (P) status for pitchers")

    opp = add("optimize", cmd_optimize, "optimize lineups for the next N days")
    opp.add_argument("--days", type=_positive, default=7,
                     help="how many days to optimize (default 7)")
    opp.add_argument("--period", type=int, help="start scoring period (default: tomorrow)")
    opp.add_argument("--apply", action="store_true", help="execute the moves (default: dry-run)")
    opp.add_argument("--yes", action="store_true", help="skip confirmation when applying")

    stp = add("streamers", cmd_streamers, "rank free-agent SPs by starts and points per start")
    stp.add_argument("--days", type=_positive, default=7, help="window length (default 7)")
    stp.add_argument("--period", type=int, help="start scoring period (default: tomorrow)")
    stp.add_argument("--limit", type=int, default=120, help="free-agent scan size")
    stp.add_argument("--top", type=int, default=15, help="how many to show")

    pbp = add("probables", cmd_probables, "probable starting pitchers for a period")
    pbp.add_argument("--period", type=int, help="scoring period id (default: current)")
    pbp.add_argument("--free-agents", action="store_true",
                     help="also list available PROBABLE starters to stream")
    pbp.add_argument("--limit", type=int, default=75, help="free-agent scan size")

    sbp = add("scoreboard", cmd_scoreboard, "current matchup scores")
    sbp.add_argument("--period", type=int, help="scoring period id")
    sbp.add_argument("--matchup-period", type=int, help="matchup period (default: current)")

    mup = add("matchup", cmd_matchup, "your head-to-head matchup + day-by-day flow")
    mup.add_argument("--matchup-period", type=int, help="matchup period (default: current)")

    add("injuries", cmd_injuries, "rostered players who are hurt / IL / day-to-day")

    tep = add("trade-eval", cmd_trade_eval, "evaluate a proposed trade by projected value")
    tep.add_argument("--send", nargs="+", required=True,
                     help="players you'd give up (id or name)")
    tep.add_argument("--receive", nargs="+", required=True,
                     help="players you'd get (id or name)")

    pop = add("playoff-odds", cmd_playoff_odds, "Monte-Carlo playoff probabilities")
    pop.add_argument("--sims", type=_positive, default=10000, help="simulations (default 10000)")

    add("schedule", cmd_schedule, "full league schedule")

    fap = add("freeagents", cmd_freeagents, "browse free agents / waivers")
    fap.add_argument("--pos", type=str.lower, choices=SLOT_BY_NAME, metavar="SLOT",
                     help="filter by slot (e.g. SP, RP, OF, 1B)")
    fap.add_argument("--limit", type=int, default=25)

    pp = add("player", cmd_player, "stat line + outlook + recent news")
    pp.add_argument("query", help="player id or name")
    pp.add_argument("--no-news", action="store_true")

    np_ = add("news", cmd_news, "news for one or more players")
    np_.add_argument("players", nargs="+", help="player ids or names")
    np_.add_argument("--days", type=int, default=30)

    dp = add("draft", cmd_draft, "draft recap")
    dp.add_argument("--limit", type=int, default=30)

    tp = add("transactions", cmd_transactions, "recent transactions")
    tp.add_argument("--limit", type=int, default=40)

    add("season", cmd_season, "current season/scoring-period state")

    mp = add("mlb", cmd_mlb, "MLB games on a date (YYYYMMDD)")
    mp.add_argument("date", help="YYYYMMDD")

    # --- write commands (shared flags via parent) ---
    write_parent = argparse.ArgumentParser(add_help=False)
    write_parent.add_argument("--period", type=int, help="scoring period id")
    write_parent.add_argument("--yes", action="store_true", help="skip confirmation")
    write_parent.add_argument("--dry-run", action="store_true", help="show payload, don't send")

    mvp = add("move", cmd_move, "move a player to a lineup slot", parents=[write_parent])
    mvp.add_argument("player", help="player id or name on your roster")
    mvp.add_argument("slot", help="target slot: C 1B 2B 3B SS OF UTIL SP RP BE IL ...")

    bnp = add("bench", cmd_bench, "bench a player", parents=[write_parent])
    bnp.add_argument("player")

    ap = add("add", cmd_add, "add a free agent (optionally dropping one)", parents=[write_parent])
    ap.add_argument("player", help="player id or name to add")
    ap.add_argument("--drop", help="player id or name to drop")
    ap.add_argument("--bid", type=int, default=0, help="FAAB bid (waiver)")
    ap.add_argument("--waiver", action="store_true", help="submit as a waiver claim")

    drp = add("drop", cmd_drop, "drop a player", parents=[write_parent])
    drp.add_argument("player")

    trp = add("trade", cmd_trade, "propose a trade", parents=[write_parent])
    trp.add_argument("--to", type=int, required=True, help="other team id")
    trp.add_argument("--send", nargs="+", type=int, required=True,
                     help="player ids you give up")
    trp.add_argument("--receive", nargs="+", type=int, required=True,
                     help="player ids you receive")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = config.load(
        league_id=args.league,
        season_id=args.season,
        team_id=getattr(args, "team", None),
    )
    try:
        return args.handler(args, cfg)
    except config.ConfigError as e:
        render.warn(str(e))
        return 2
    except httpx.HTTPStatusError as e:
        render.warn(f"ESPN API error: {e}")
        return 1
    except httpx.TransportError as e:
        render.warn(f"could not reach ESPN: {e or type(e).__name__}")
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
