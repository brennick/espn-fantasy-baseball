<div align="center">
  <img src="docs/logo.svg" width="88" alt="Logo: a baseball infield with one base lit up">
  <h1>espn-fantasy-baseball</h1>
  <p>A command line and Python client that runs an ESPN fantasy baseball team: it sets lineups, finds pitchers to pick up and works out your playoff odds.</p>
  <img src="docs/optimize.png" width="660" alt="Terminal output of the optimize command for three days. Each day lists the lineup changes, such as a bench hitter moving to second base, and the pitchers due to start. The second day needs no changes. It ends with 4 projected starts out of a limit of 7 and a note that this was a dry run.">
</div>

In ESPN fantasy baseball you set a lineup every day. Teams have days off, starting pitchers go every fifth day or so, and many leagues limit how many starts you can use in a week. `fb optimize` plans the days ahead and shows you the changes. Add `--apply` and it makes them.

This is an unofficial project, not affiliated with or endorsed by ESPN. It uses the same undocumented API as ESPN's website.

## Try it without an account

You need Python 3.11 or newer. Clone this repo, then from its folder:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e .

python -m demo optimize --days 3
python -m demo playoff-odds
```

`python -m demo` runs the real `fb` command against a made-up league in [demo.py](demo.py), with no network. Every `fb` command below works there, but the made-up league only accepts lineup changes, so use `--dry-run` with `add`, `drop` and `trade`.

<img src="docs/playoff-odds.png" width="660" alt="Terminal output of the playoff-odds command: eight made-up teams with their records, average points and chance of making the playoffs, from 99.3% down to 0.0%.">

## Use it with your league

```sh
fb config set --league 12345 --season 2026 --team 4
fb standings
```

The league id is in the address of your league page, and `fb teams` lists the team ids. For a private league, or to change anything, ESPN also needs two cookies from a browser that is signed in. They are called `SWID` and `espn_s2`, and you can find them in the developer tools under Application, Cookies.

```sh
fb config set --swid '{ABCD-...}' --s2 '<espn_s2 cookie>'
```

Anyone who has those cookies can act as you on ESPN, so keep them out of anything you share. They are saved in `~/.config/espn-fantasy-baseball/config.toml`, which only your user can read. You can set `ESPN_SWID` and `ESPN_S2` in the environment instead.

| Command | What it shows |
|---|---|
| `fb optimize --days 7` | lineup changes for the days ahead, starting tomorrow |
| `fb streamers --days 7` | free-agent pitchers by number of starts, then points per start |
| `fb probables --free-agents` | who is due to start today, on your team and available |
| `fb playoff-odds` | each team's chance of making the playoffs |
| `fb trade-eval --send "Name" --receive "Name"` | projected points on each side of a trade |
| `fb matchup` | your current matchup, day by day |
| `fb roster`, `fb injuries`, `fb player "Name"` | your team, who is hurt, one player's season |
| `fb freeagents --pos SP` | available players by projected points |

`fb --help` lists the rest. Read commands take `--json`.

## Making changes

```sh
fb move "Some Player" SP
fb add "Hot Pickup" --drop "Cold Bat"
fb add "Closer" --waiver --bid 12
fb trade --to 7 --send 101 --receive 204
```

Each of these prints the request it is about to send and asks first. `--dry-run` stops there and `--yes` skips the question. If a name matches more than one player it lists them and does nothing. Trades take player ids, which `fb roster` shows, or `fb roster --team 7` for the other team.

| Change | Tried on a real league? |
|---|---|
| Set a lineup, today or a future day | yes |
| Add or drop a free agent | yes |
| Waiver claim | no |
| Trade proposal | no |

[scripts/inspect_writes.py](scripts/inspect_writes.py) helps check the last two: make the move on ESPN's website while recording the network traffic, and it prints the request to compare with `--dry-run`.

## How it works

- [client.py](espn_fantasy_baseball/client.py) makes the HTTP requests and returns typed Pydantic models. [writes.py](espn_fantasy_baseball/writes.py) builds the bodies for changes as plain dicts.
- [cli/actions.py](espn_fantasy_baseball/cli/actions.py) has the logic for each command and returns plain data. [cli/main.py](espn_fantasy_baseball/cli/main.py) only parses arguments and prints.

**Player value** is fantasy points under your league's own scoring, which ESPN includes with each player. That makes hitters and pitchers comparable.

**The optimizer** treats each day as a matching problem between players and slots, since most hitters can fill several.

- Hitters whose team plays come before hitters who are off or on the injured list, so as many as possible play.
- It only replaces a starter who isn't playing. If a better hitter is on your bench and both play, it leaves your lineup alone. Season projections say little about a single day.
- Pitchers due to start come first, then relievers whose team plays, then everyone else.
- If you have more starts than the league allows, it keeps the ones worth the most projected points per start.

The preview assumes that ESPN carries a change forward to the days after it. `--apply` changes one day at a time, reads the next day again before planning it, and prints what it changed.

**Playoff odds** play out the rest of the regular season 10,000 times. Each team's weekly score is drawn from a normal distribution based on its finished weeks. The current week keeps the points already scored and only draws the days that are left.

## Use it from Python

```python
from espn_fantasy_baseball import EspnFantasyBaseball

with EspnFantasyBaseball(league_id=12345, season_id=2026) as espn:
    team = espn.get_team(4).teams[0]
    for entry in team.roster.entries:
        player = entry.player_pool_entry.player
        print(player.full_name, player.injury_status)
```

[docs/client.md](docs/client.md) lists every method. [AGENTS.md](AGENTS.md) has rules for letting an AI agent run `fb`, and notes on ESPN's API that took some finding.

## Known limits

- It is for head-to-head points leagues. The optimizer, trades and playoff odds only look at points, so they mean nothing in a category league.
- The limit on starts is counted over the days you optimize. It doesn't know about starts already used this week or where the week ends, so it is only exact when you plan one whole matchup week.
- Playoff odds assume seven-day weeks. ESPN's opening week and All-Star week are longer.
- It plans from the schedule and injury reports, not from the batting orders teams post on the day.
- `streamers` and `freeagents` rank the most-owned free agents, not all of them. Raise `--limit` to look further.
- The optimizer has only been run for real in a league with general P slots. Leagues with separate SP and RP slots are covered by tests only.
- For a few minutes after a change, ESPN may still return the old roster. `fb transactions` shows whether it went through.

## Development

```sh
pip install -e '.[dev]'
pytest
ruff check .
```

The tests use the same made-up league. One extra test checks the models against real responses. It is skipped unless you export a HAR from ESPN's site and run `python scripts/extract_fixtures.py capture.har`. A HAR contains your sign-in, so `.gitignore` keeps it and the extracted files out of git.

MIT license.
