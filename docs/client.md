# Client methods

```python
from espn_fantasy_baseball import EspnFantasyBaseball

with EspnFantasyBaseball(league_id=12345, season_id=2026, swid="{...}", espn_s2="...") as espn:
    ...
```

Reading a public league needs no cookies. Private leagues and every change need both.

Unless noted, methods return a `LeagueEnvelope`. ESPN fills in different parts of it for each request, so every field is optional. Fields ESPN adds later are kept in `model_extra`.

## Reading

| Method | Returns |
|---|---|
| `get_settings()` | league settings, status, teams, members |
| `get_teams()` | teams with records and points |
| `get_team(team_id, scoring_period_id=None)` | one team with its roster, now or on a given day |
| `get_roster(team_id, scoring_period_id=None)` | the roster without the team details |
| `get_scoreboard(scoring_period_id=None)` | matchup scores |
| `get_matchup(matchup_period_id)` | matchup detail |
| `get_schedule()` | the season's matchups |
| `get_standings()` | standings |
| `get_draft_recap()` | draft picks and settings |
| `get_transactions()` | past and pending transactions |
| `get_players(filter=FantasyFilter(...))` | players, scored for your league |
| `get_free_agents(limit=50, slot_ids=None)` | free agents and players on waivers, most owned first |
| `get_player_card(player_id)` | one player's stats, projections and outlook |
| `get_season_state()` | `SeasonGameState` with today's scoring period |
| `get_pro_team_schedules()` | `ProTeamSchedules`, every MLB team's games by day |
| `get_all_players()` | a list of dicts with the name and id of every active player |
| `get_player_news(player_ids, days=None)` | `SitePlayersNews` |
| `get_mlb_games(date_yyyymmdd)` | a dict of the MLB games on a date |
| `get_league_raw(views=[...])` | any combination of ESPN's views |

A scoring period is one day, counted from the start of the season. A matchup period is one week of the fantasy schedule.

## Changing

| Method | Does |
|---|---|
| `set_lineup(team_id, moves, scoring_period_id=, future=)` | moves players between slots. Each move is `(player_id, from_slot, to_slot)`. Set `future=True` for any day but today |
| `add_drop(team_id, scoring_period_id=, add_player_id=, drop_player_id=, waiver=, bid_amount=)` | adds a player, drops one, or both |
| `propose_trade(from_team_id=, to_team_id=, scoring_period_id=, send_player_ids=, receive_player_ids=)` | proposes a trade |

These send the change straight away. The preview and the question before each change are part of the `fb` command, not the client.
