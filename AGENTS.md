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
2. **Always preview with `--dry-run` first.** It prints the exact JSON body that
   would be POSTed. Show that to the user before executing.
3. **Resolution fails loud.** If a player name is ambiguous, the command lists
   candidate ids and exits non-zero — it will not guess. Re-run with the exact
   player id.
4. **In a non-interactive shell, writes refuse to run without `--yes`.** Pass
   `--yes` only when the user has explicitly approved the previewed payload.
5. **The HTTP 2xx response is not proof.** After a write, verify by re-reading:
   `fb roster` (lineup/add/drop) or `fb transactions` (pending claims/trades).

## ⚠️ Writes are not yet verified against live ESPN traffic

The captured HAR this SDK was built from contained only reads. The write payload
shapes in `writes.py` follow ESPN's documented web-app protocol but have not been
confirmed end-to-end. Until they are:

- Treat the first real write of each type as a verification step.
- If ESPN returns HTTP 400 with an empty body, the payload shape is wrong — the
  error message includes the exact body that was sent. Capture a real move
  (`scripts/inspect_writes.py`) and reconcile `writes.py` against it.

## Common multi-step flows

- **"Who should I start today?"** → `fb roster --json` + `fb player <id> --json`
  for the bench candidates; recommend moves; apply with `fb move <player> <slot>
  --dry-run`, then `--yes` after approval.
- **"Stream a starter."** → `fb freeagents --pos SP --json`, pick one, then
  `fb add <player> --drop <benchplayer> --dry-run`.
- **"Optimize my week."** → `fb optimize --days 7` (preview), then `--apply`.

## ESPN lineup quirks worth knowing

- **Lineups carry forward.** Setting day N's lineup propagates to N+1, N+2 … until
  a game locks. So multi-day optimization must apply day-by-day against freshly
  read state (`actions.apply_optimization` does this) — a batch of precomputed
  future moves will hit `TRAN_ROSTER_SAME_SLOT`.
- **Future days need `FUTURE_ROSTER`**, the current day needs `ROSTER` (see
  `writes.lineup_transaction(future=…)`).
- **Pitcher detection:** use `eligible_slots & {13,14,15}`, NOT
  `default_position_id` (unreliable in FLB). For player *quality*, use
  `ownership.percentOwned`, NOT `applied_stat_total` (noisy on future reads).
