# espn-fantasy-baseball

Typed, read-only Python SDK for the ESPN Fantasy Baseball API.

Lightweight (two runtime deps: `httpx`, `pydantic`) and built from actual traffic
captured against ESPN's web app — models reflect what the server returns, not
what docs claim. `extra='allow'` on every model means unknown fields survive
when ESPN changes the API.

## Install

```
pip install -e .
```

## Quick start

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
