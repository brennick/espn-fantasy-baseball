# espn-fantasy-baseball

Typed Python SDK **and `fb` CLI** for the ESPN Fantasy Baseball API.

Lightweight (two runtime deps: `httpx`, `pydantic`) and built from actual traffic
captured against ESPN's web app — models reflect what the server returns, not
what docs claim. `extra='allow'` on every model means unknown fields survive
when ESPN changes the API. The read SDK is the verified core; write actions
(lineup / add / drop / waiver / trade) are implemented to ESPN's web-app protocol
but should be validated on first use (see [Write actions](#write-actions)).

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
fb scoreboard                # live matchup scores
fb freeagents --pos SP --limit 15
fb player "Tarik Skubal"     # player card + recent news
fb transactions

# probable starters (the "P" badge from the app), for today or a future day:
fb probables                       # your pitchers' start status this period
fb probables --period 76 --free-agents   # + available streamers to pick up
fb roster --starts                 # roster with a P?/opp column for pitchers

# optimize your lineup for the days ahead (dry-run by default):
fb optimize --days 7               # preview the week's moves
fb optimize --days 7 --apply       # set every day's optimal lineup
```

The optimizer maximizes the number of *playing* starters each day (a player whose
team is off scores 0) and puts probable starting pitchers in the P slots, without
churning equivalent players. It applies day-by-day because ESPN lineups carry
forward; it's idempotent (re-running an already-optimal week makes no changes).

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
The write payload shapes are not yet confirmed against live ESPN traffic — see
`AGENTS.md` and `scripts/inspect_writes.py` to validate them on a real move.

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

Alpha. Every listed method was exercised against a live private league and
parsed through the typed models successfully, with the following caveats:

- `get_transactions` was not triggered during the capture session — the code
  path exists but hasn't been verified end-to-end.
- `get_player_news` response bodies were not captured; the `NewsItem` model
  is best-effort and relies on `extra='allow'` for unknown fields.

## License

MIT
