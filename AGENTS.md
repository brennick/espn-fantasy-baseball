# Operating guide for agents

This repo is a typed ESPN Fantasy Baseball SDK plus a CLI (`fb`). If you are an
AI agent driving a user's fantasy team, read this first.

## Architecture (where to make changes)

- `espn_fantasy_baseball/client.py` — HTTP client. Read methods hit
  `lm-api-reads`; write methods (`set_lineup`, `add_drop`, `propose_trade`) POST
  to `lm-api-writes`.
- `espn_fantasy_baseball/writes.py` — pure builders for write payloads. Edit
  here to change a transaction's shape; everything is a plain dict.
- `espn_fantasy_baseball/cli/actions.py` — **the reusable command layer**. Every
  function takes a client and returns plain data (no printing). An MCP server
  should wrap these, not the CLI. This is the seam to build new front-ends on.
- `espn_fantasy_baseball/cli/main.py` — argparse + rendering only.
- `espn_fantasy_baseball/cli/probables.py` — probable-starter resolution (the
  app's "P" badge), pitcher detection, value tiers.
- `espn_fantasy_baseball/cli/optimize.py` — daily lineup solver (bipartite matching,
  pitcher tiers, incumbency, SP-start-cap exclusion).
- `espn_fantasy_baseball/cli/stats.py` — stat lines, points per start, and
  `start_cap()` (reads the league's GS limit from settings).
- `demo.py` — a made-up league. `python -m demo <command>` runs any `fb` command
  against it, and the tests use it. Try things here before a real league.

## How to drive it from the shell

Prefer `--json` on every read so you get structured data:

```
fb standings --json
fb roster --json
fb freeagents --pos SP --limit 20 --json
fb player "Tarik Skubal" --json
```

## Write safety — the rules

1. **Reads are free. Writes mutate the user's real team.** Never run a write the
   user did not ask for.
2. **Always preview with `--dry-run` first.** It prints the JSON body that would be
   POSTed, with the user's SWID cookie masked. Show that to the user before executing.
3. **Resolution fails loud.** If a player name is ambiguous, the command lists
   candidate ids and exits non-zero — it will not guess. Re-run with the exact
   player id.
4. **In a non-interactive shell, writes refuse to run without `--yes`.** Pass
   `--yes` only when the user has explicitly approved the previewed payload.
5. **The HTTP 2xx response is not proof.** After a write, verify by re-reading:
   `fb roster` (lineup/add/drop) or `fb transactions` (pending claims/trades).

## Write verification status

Confirmed live: **lineup** (`ROSTER` today, `FUTURE_ROSTER` for other days) and
**free-agent add/drop** (`FREEAGENT`). Not yet exercised: **`WAIVER`** and
**`TRADE_PROPOSAL`** (built to the same protocol).

When working an unverified type, treat the first real call as verification. ESPN
rejects a bad shape with a clear JSON message (e.g. `Invalid Input`, or a 409 with
a specific reason) and **mutates nothing on failure**, so it's safe to probe. The
client's error includes the body sent, with the SWID masked. Capture a real move with
`scripts/inspect_writes.py` and reconcile `writes.py` against it.

## Common multi-step flows

- **"Who should I start today?"** → `fb roster --json` + `fb player <id> --json`
  for the bench candidates; recommend moves; apply with `fb move <player> <slot>
  --dry-run`, then `--yes` after approval.
- **"Who should I stream?"** → `fb streamers --json` (ranks free-agent SPs by
  number of starts, then projected points per start). Check the SP-start cap first —
  a pickup only helps if you have cap room. `fb optimize` reports projected starts
  against the cap, but does not know how many were already used this week.
- **"Optimize my week."** → `fb optimize --days 7` (preview), then `--apply`.

## ESPN lineup quirks worth knowing

- **Lineups carry forward.** Setting day N's lineup propagates to N+1, N+2 … until
  a game locks. So multi-day optimization must apply day-by-day against freshly
  read state (`actions.apply_optimization` does this) — a batch of precomputed
  future moves will hit `TRAN_ROSTER_SAME_SLOT`.
- **Future days need `FUTURE_ROSTER`**, the current day needs `ROSTER` (see
  `writes.lineup_transaction(future=…)`).
- **Add/drop items are one-sided:** `ADD` carries only `toTeamId`, `DROP` only
  `fromTeamId`. Including both (or a zero) → `Invalid Input`. `bidAmount` is for
  `WAIVER` only.
- **Reads lag writes.** After a write, `lm-api-reads` roster-composition reads can
  return stale data for minutes (CDN). Confirm via `get_transactions` (status
  `EXECUTED`) — the HTTP 2xx response and a stale roster read are not proof.
- **SP-start cap** lives in `roster_settings.lineupSlotStatLimits` (statId 33 = GS)
  as a per-day rate; weekly cap = `limitValue × 7`. `stats.start_cap()` reads it;
  the optimizer keeps the best `cap` starts (by points per start) in the days it
  plans and benches the rest. A matchup side's `cumulativeScore.statBySlot["22"].value`
  is the number of starts used so far this week; nothing reads it yet.
- **The start cap covers the planned days, not the matchup week.** It is exact only
  when those days are one whole matchup week.
- **Pitcher detection:** use `eligible_slots & {13,14,15}`. `default_position_id`
  (1 = SP, 11 = RP) misses two-way players, whose default position is DH. The
  optimizer bats a two-way player except on days he is a probable starter.
- **Injuries:** use the player's `injury_status`. The roster entry has one too, but it
  says `NORMAL` even for players on the IL. Values say `DL`, e.g. `TEN_DAY_DL`.
- **The current week's `totalPoints` leaves out today** until its games are final.
  `pointsByScoringPeriod` includes today.
- **Value is league-scored fantasy points, not proxies.** ESPN's `appliedTotal`
  (`stats.fantasy_points`) already applies this league's scoring weights, so it's
  comparable across hitters and pitchers — use it, NOT ERA/AVG. The optimizer
  ranks by projected fantasy points, after who plays and who already starts: it never
  benches a starter who plays for a better bench player who also plays. Under the
  **SP-start cap**, the right pitcher metric is **points per start**
  (`stats.points_per_start`), which the cap selection and `fb streamers` use.
  `fb trade-eval` shows it but compares projected totals. ERA/WHIP are context only.
  (`applied_stat_total` on roster *entries* is noisy on future reads;
  use the player's season/projected stat entry via `stats.*` instead.)
- **Stat IDs:** they are in `constants.py` — pitching (ERA=47, OUTS=34 → IP=outs/3,
  ER=45, K=48, QS=63, WHIP=41, GS=33, SVO=56, SV=57, HLD=60) and batting (AVG=2, TB=8,
  SLG=9, BB=10, OBP=17, OPS=18, R=20, RBI=21, SB=23, K=27). Other lists disagree, so
  check a new id against a player whose season you can look up. The
  headline number in a points league is fantasy points (`appliedTotal`), and the
  player-card view returns several season-split entries — pick the canonical one
  (`id == "00<season>"`); `stats.hitter_line`/`pitcher_line` do this.
- **Name resolution:** `get_all_players()` returns only ~50 without a filter —
  pass `active_only=True` (the default) for the full ~3-4k index. `resolve_player`
  relies on this; numeric ids always work.
