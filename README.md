# espn-fantasy-baseball

Typed Python SDK **and `fb` CLI** for the ESPN Fantasy Baseball API.

Lightweight (two runtime deps: `httpx`, `pydantic`) and built from actual traffic
captured against ESPN's web app — models reflect what the server returns, not
what docs claim. `extra='allow'` on every model means unknown fields survive
when ESPN changes the API.

Reads are the verified core. Lineup changes (including future days) and free-agent
add/drops have been **confirmed against live traffic**; waiver claims and trade
proposals are built to the same protocol but not yet exercised end-to-end (see
[Write actions](#write-actions)).

## Install

```
pip install -e .
```

This installs the `fb` (and `espn-fantasy`) command.

## CLI

```
# one-time setup — stored at ~/.config/espn-fantasy-baseball/config.toml (0600)
fb config set --league 12345 --season 2026 --team 4 \
    --swid '{ABCD-...}' --s2 '<espn_s2 cookie>'

fb standings                 # league standings
fb whoami                    # league summary + your roster
fb roster                    # your roster (or: fb roster --team 7)
fb matchup                   # your head-to-head: totals, margin, day-by-day flow
fb injuries                  # rostered players who are hurt / IL / day-to-day
fb scoreboard                # this week's matchup scores
fb freeagents --pos SP --limit 15
fb player "Freddie Freeman"  # stat line (hitter or pitcher) + outlook + news
fb transactions

# probable starters (the "P" badge from the app), for today or a future day:
fb probables                       # your pitchers' start status this period
fb probables --period 76 --free-agents   # + available streamers to pick up
fb roster --starts                 # roster with a P?/opp column for pitchers

# rank free-agent SPs to stream, by starts-this-week then real ERA/WHIP:
fb streamers --days 7              # two-start arms first, with ERA/WHIP/K

# optimize your lineup for the days ahead (dry-run by default):
fb optimize --days 7               # preview the week's moves
fb optimize --days 7 --apply       # set every day's optimal lineup

# analysis:
fb trade-eval --send "Jackson Holliday" --receive "Otto Lopez"  # value comparison
fb playoff-odds --sims 10000       # Monte-Carlo playoff probabilities
```

The optimizer each day maximizes the number of *playing* starters (a player whose
team is off scores 0) and fills the pitching slots by expected value —
**probable starter > live reliever > a starter who isn't pitching that day** —
ranking by **projected fantasy points**, without churning equivalent players. It
is **cap-aware**: it reads the league's starting-pitcher start limit from settings
and, when you'd exceed it, keeps your best starts (by ERA) and benches the rest. It
applies day-by-day because ESPN lineups carry forward, and is idempotent.

All player value is **league-scored fantasy points** (ESPN's `appliedTotal` already
applies your scoring settings — comparable across hitters and pitchers), never
proxies like ERA. Because of the SP-start cap, pitchers are valued by **points per
start**, so `streamers`, the optimizer, and `trade-eval` rank by per-start value
(ERA/WHIP shown only as context).

`trade-eval` compares projected (and season) fantasy points per side — flagging any
injured player — and gives a verdict. `playoff-odds` builds a per-team weekly-score
model from completed matchups and simulates every remaining matchup.

Every read command accepts `--json` for machine-readable output. Credentials
also come from `ESPN_LEAGUE_ID` / `ESPN_SEASON_ID` / `ESPN_TEAM_ID` /
`ESPN_SWID` / `ESPN_S2` env vars, which override the config file.

### Write actions

Writes require credentials and mutate your real team, so they preview the exact
request body and prompt for confirmation:

```
fb move "Skubal" SP                  # set a lineup slot
fb bench "Tired Reliever"
fb add "Hot Pickup" --drop "Cold Bat"
fb add "Closer" --waiver --bid 12    # FAAB waiver claim
fb trade --to 7 --send 35983 --receive 41100

# preview only (prints the JSON ESPN would receive, sends nothing):
fb move "Skubal" SP --dry-run
# skip the confirmation prompt (e.g. in scripts):
fb move "Skubal" SP --yes
```

Ambiguous player names **fail loud** with a candidate list rather than guessing.

Verification status of the write payloads:

| Action | Transaction type | Verified live? |
|---|---|---|
| Set today's lineup | `ROSTER` | ✅ |
| Set a future day's lineup | `FUTURE_ROSTER` | ✅ |
| Add / drop a free agent | `FREEAGENT` | ✅ |
| Waiver claim (FAAB) | `WAIVER` | ⚠️ built, not yet exercised |
| Propose a trade | `TRADE_PROPOSAL` | ⚠️ built, not yet exercised |

To validate an unverified type, perform it once in the web app with DevTools open,
export a HAR, and run `python scripts/inspect_writes.py capture.har` to compare the
real request body against what `writes.py` produces. ESPN rejects a bad shape with
a clear JSON message (e.g. `Invalid Input`), so nothing mutates on a failed call.

## SDK quick start

```python
from espn_fantasy_baseball import EspnFantasyBaseball

# Public leagues need no auth. Private leagues need SWID + espn_s2 cookies
# (find them in browser devtools under Application → Cookies → fantasy.espn.com).
with EspnFantasyBaseball(
    league_id=12345,
    season_id=2026,
    swid="{ABCD-...}",       # optional
    espn_s2="long-token...", # optional
) as c:
    settings = c.get_settings()
    print(settings.settings.name, settings.settings.size)

    team = c.get_team(team_id=4)
    for entry in team.teams[0].roster.entries:
        p = entry.player_pool_entry.player
        print(entry.lineup_slot_id, p.full_name, p.injury_status)

    agents = c.get_free_agents(limit=25, slot_ids=[14])  # SPs only
```

## Available methods

| Method | Returns |
|---|---|
| `get_settings()` | league settings, status, teams, members |
| `get_teams()` | all teams with records and points |
| `get_team(team_id)` | one team with its roster |
| `get_roster(team_id, scoring_period_id=None)` | roster as of a period |
| `get_scoreboard(scoring_period_id=None)` | live matchup scores |
| `get_matchup(matchup_period_id)` | full matchup detail |
| `get_schedule()` | full league schedule |
| `get_standings()` | standings |
| `get_draft_recap()` | draft picks + settings |
| `get_transactions()` | historical + pending transactions |
| `get_players(filter=FantasyFilter)` | league-scoped player list |
| `get_free_agents(limit, slot_ids, ...)` | free agents and waivers |
| `get_player_card(player_id)` | detailed player card |
| `get_season_state()` | current scoring period + game state |
| `get_pro_team_schedules()` | MLB team schedules |
| `get_all_players(scoring_period_id=0)` | lightweight full player index |
| `get_player_news(player_ids, days=None)` | news feed |
| `get_mlb_games(date_yyyymmdd)` | MLB games on a date |
| `get_league_raw(views=[...])` | escape hatch: any view combination |

Write methods (need auth; mutate your team):

| Method | Does |
|---|---|
| `set_lineup(team_id, moves, scoring_period_id, future=)` | move players between slots (`future=True` for a non-current day) |
| `add_drop(team_id, scoring_period_id, add_player_id=, drop_player_id=, waiver=, bid_amount=)` | add and/or drop a player |
| `propose_trade(from_team_id, to_team_id, send_player_ids, receive_player_ids, ...)` | propose a trade |

Higher-level helpers (CLI/MCP-ready) live in `espn_fantasy_baseball.cli.actions`
(roster, standings, probables, streamers, `optimize_week`/`apply_optimization`),
with probable-starter and optimization logic in `cli/probables.py`, `cli/optimize.py`,
and `cli/stats.py`.

## Running tests

Tests that assert on real response shape require HAR fixtures in
`tests/fixtures/` (gitignored — they contain personal league data). To regenerate:

1. Log into fantasy.espn.com and click through league home, team, scoreboard,
   standings, free agents, draft recap, matchup.
2. DevTools → Network → Export HAR (with sensitive data).
3. Save to the repo root and run the extractor:

```
python scripts/extract_fixtures.py your-capture.har
```

Tests that only validate client request shape (URL, headers, filter serialization)
run with no fixtures.

```
pytest                  # runs all; fixture-dependent tests skip if absent
```

## Status

Alpha, but exercised hard against a live private league: all reads, lineup writes
(current + future day), and free-agent add/drops have run end-to-end. Caveats:

- `WAIVER` and `TRADE_PROPOSAL` writes are built but not yet run live.
- `get_player_news` response bodies were not captured; the `NewsItem` model is
  best-effort and relies on `extra='allow'`.
- After a write, `lm-api-reads` roster reads can lag a few minutes (CDN cache);
  the `get_transactions` `EXECUTED` status is the authoritative confirmation.
- ESPN's `defaultPositionId` is unreliable in baseball (pitcher detection uses
  lineup eligibility instead), and some stat IDs in older docs are wrong — the
  ones in `constants.py` are corrected against live data.

## License

MIT
