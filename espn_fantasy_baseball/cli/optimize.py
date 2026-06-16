"""Daily lineup optimizer.

For a given scoring period, decide the best legal slotting of a roster:

- **Hitters** fill the position slots (C/1B/2B/3B/SS/OF×N/UTIL). We maximize the
  number of *playing* hitters started (a hitter whose team is off scores 0),
  subject to slot eligibility, via bipartite matching with priority ordering.
- **Pitchers** fill the generic P slots. We rank probable starters first, then
  pitchers whose team plays, then the rest, and take the top N.
- Players currently on IL are left on IL (they're injured and can't be started).

The optimizer returns a target ``{player_id: slot_id}`` assignment; the caller
diffs it against the current lineup to produce the lineup moves to apply.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from espn_fantasy_baseball.cli.probables import PROBABLE, is_pitcher, starter_status
from espn_fantasy_baseball.models import Player

BENCH = 16
IL = 17
P_SLOT = 13


def expand_hitting_slots(slot_counts: dict[str, int]) -> list[int]:
    """List of hitting slot ids (one entry per available slot), e.g. [0,1,2,3,4,5,5,5,12]."""
    out: list[int] = []
    for slot_str, count in (slot_counts or {}).items():
        slot = int(slot_str)
        if slot in (P_SLOT, BENCH, IL):
            continue
        out.extend([slot] * (count or 0))
    return sorted(out)


def num_pitcher_slots(slot_counts: dict[str, int]) -> int:
    return int((slot_counts or {}).get(str(P_SLOT), 0))


def _match_hitters(
    hitters: list[Player],
    slots: list[int],
    plays: Callable[[Player], bool],
    quality: Callable[[Player], float],
    current_slot: dict[int, int] | None = None,
    incumbents: set[int] | None = None,
) -> dict[int, int]:
    """Bipartite matching (Kuhn's) of hitters to slot-instances.

    Hitters are processed in priority order (plays-first, then quality) so the
    most valuable hitters claim slots; augmenting paths still maximize how many
    playing hitters get started. Each player prefers a slot-instance matching its
    *current* slot, minimizing pointless lineup churn. Returns {player_id: slot_id}.
    """
    current_slot = current_slot or {}
    incumbents = incumbents or set()
    # slot-instances indexed 0..len(slots)-1, each with a concrete slot id
    slot_owner: list[int | None] = [None] * len(slots)  # player_id in each slot-instance

    def eligible(p: Player, idx: int) -> bool:
        return slots[idx] in set(p.eligible_slots or [])

    def candidate_idxs(p: Player) -> list[int]:
        # prefer: the player's own current slot, then empty/non-incumbent slots,
        # then (last resort) displace an incumbent — all to minimize churn.
        cur = current_slot.get(p.id)
        idxs = [i for i in range(len(slots)) if eligible(p, i)]
        idxs.sort(key=lambda i: (
            slots[i] != cur,
            slot_owner[i] is not None and slot_owner[i] in incumbents,
        ))
        return idxs

    def augment(p: Player, seen: set[int]) -> bool:
        for idx in candidate_idxs(p):
            if idx in seen:
                continue
            seen.add(idx)
            cur = slot_owner[idx]
            if cur is None or augment(_by_id[cur], seen):
                slot_owner[idx] = p.id
                return True
        return False

    _by_id = {p.id: p for p in hitters}
    # priority: plays first, then current starters (don't bench a playing starter
    # for an equally-playing benched one on a shaky quality guess), then quality.
    order = sorted(
        hitters, key=lambda p: (not plays(p), p.id not in incumbents, -quality(p))
    )
    for p in order:
        augment(p, set())

    assignment: dict[int, int] = {}
    for idx, owner in enumerate(slot_owner):
        if owner is not None:
            assignment[owner] = slots[idx]
    return assignment


RP_SLOT = 15  # reliever-eligible


def _is_reliever(p: Player) -> bool:
    return RP_SLOT in set(p.eligible_slots or [])


def pitcher_value(p: Player, status: dict[str, Any]) -> int:
    """Expected-contribution tier for a pitcher on a day.

    A probable starter throws 5-6 innings; a reliever whose team plays will likely
    appear. A starter who is NOT the probable that day scores ~0 *whether or not
    his team plays* — he doesn't pitch — so he's no better than a team-off arm
    (don't churn between them or pull one into a slot over a live reliever).
    Tiers: 2 probable SP > 1 live RP > 0 (non-probable SP / team off).
    """
    if status["status"] == PROBABLE:
        return 2
    if status["plays"] and _is_reliever(p):
        return 1
    return 0  # non-probable starter doesn't pitch -> same as team off


def _rank_pitchers(
    pitchers: list[Player],
    status_of: Callable[[Player], dict[str, Any]],
    quality: Callable[[Player], float],
    n_slots: int,
    incumbents: set[int] | None = None,
) -> dict[int, int]:
    """Pick the top N pitchers for the generic P slots by expected contribution.

    Ordered by :func:`pitcher_value` tier, then incumbency (avoid churn), then
    quality. Probable starters and live relievers fill slots ahead of starters
    who aren't pitching that day.
    """
    incumbents = incumbents or set()

    def key(p: Player) -> tuple:
        st = status_of(p)
        return (-pitcher_value(p, st), p.id not in incumbents, -quality(p))

    chosen = sorted(pitchers, key=key)[:n_slots]
    return {p.id: P_SLOT for p in chosen}


def optimize_period(
    players: list[Player],
    current_slot: dict[int, int],
    slot_counts: dict[str, int],
    game_index: dict[int, dict[str, list[dict]]],
    scoring_period_id: int,
    quality: Callable[[Player], float] | None = None,
    exclude_from_start: set[int] | None = None,
) -> dict[int, int]:
    """Compute the optimal {player_id: slot_id} for one scoring period.

    ``current_slot`` maps player_id -> their slot this period (used to keep IL
    players in place). ``players`` should exclude nothing; IL members are pinned.
    ``exclude_from_start`` pitchers are forced to the bench this day — used to
    enforce the weekly SP-start cap (a start would push you over the limit).
    """
    quality = quality or (lambda p: 0.0)
    exclude_from_start = exclude_from_start or set()

    def plays(p: Player) -> bool:
        return starter_status(p, game_index, scoring_period_id)["plays"]

    def status_of(p: Player) -> dict[str, Any]:
        return starter_status(p, game_index, scoring_period_id)

    # Pin currently-IL players to IL (injured); they can't be started.
    target: dict[int, int] = {}
    active_pool: list[Player] = []
    for p in players:
        if current_slot.get(p.id) == IL:
            target[p.id] = IL
        else:
            active_pool.append(p)

    # Players currently in a starting slot (not bench/IL) — incumbents.
    incumbents = {pid for pid, slot in current_slot.items() if slot not in (BENCH, IL)}

    hitters = [p for p in active_pool if not is_pitcher(p)]
    # capped-out pitchers are dropped from P-slot contention (fall through to bench)
    pitchers = [p for p in active_pool if is_pitcher(p) and p.id not in exclude_from_start]

    hit_assign = _match_hitters(
        hitters, expand_hitting_slots(slot_counts), plays, quality, current_slot, incumbents
    )
    pit_assign = _rank_pitchers(
        pitchers, status_of, quality, num_pitcher_slots(slot_counts), incumbents
    )

    target.update(hit_assign)
    target.update(pit_assign)
    # everyone not assigned a starting slot and not IL -> bench
    for p in active_pool:
        target.setdefault(p.id, BENCH)
    return target


def diff_moves(
    current_slot: dict[int, int], target: dict[int, int]
) -> list[tuple[int, int, int]]:
    """Lineup moves (player_id, from_slot, to_slot) to go from current to target."""
    moves = []
    for pid, to_slot in target.items():
        frm = current_slot.get(pid)
        if frm is not None and frm != to_slot:
            moves.append((pid, frm, to_slot))
    return moves
