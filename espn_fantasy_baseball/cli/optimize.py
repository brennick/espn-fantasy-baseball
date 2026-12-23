"""Daily lineup optimizer.

For a given scoring period, decide the best legal slotting of a roster. Hitters
and pitchers are placed separately, each by bipartite matching in priority order:

- **Hitters**: anyone who plays that day comes before anyone who doesn't, so the
  number of playing hitters is as high as it can be. Among players who play,
  current starters come first, then projected points. A better bench player
  therefore does **not** replace a starter who also plays.
- **Pitchers**: probable starters, then relievers whose team plays, then the
  rest. Within a group, current starters come first, then projected points.
- Players in an IL slot stay there.

The optimizer returns a target ``{player_id: slot_id}`` assignment; the caller
diffs it against the current lineup to produce the lineup moves to apply.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from espn_fantasy_baseball.cli.probables import (
    PITCHER_SLOTS,
    PROBABLE,
    is_pitcher,
    starter_status,
)
from espn_fantasy_baseball.constants import UNAVAILABLE_INJURY_STATUSES
from espn_fantasy_baseball.models import Player

BENCH = 16
IL = 17
RP_SLOT = 15  # reliever-eligible


def _expand(slot_counts: dict[str, int], wanted: Callable[[int], bool]) -> list[int]:
    return sorted(
        int(slot) for slot, count in (slot_counts or {}).items() if wanted(int(slot))
        for _ in range(count or 0)
    )


def expand_hitting_slots(slot_counts: dict[str, int]) -> list[int]:
    """List of hitting slot ids (one entry per available slot), e.g. [0,1,2,3,4,5,5,5,12]."""
    return _expand(slot_counts, lambda slot: slot not in PITCHER_SLOTS | {BENCH, IL})


def expand_pitching_slots(slot_counts: dict[str, int]) -> list[int]:
    """List of pitching slot ids: generic P slots, and SP / RP slots if the league has them."""
    return _expand(slot_counts, lambda slot: slot in PITCHER_SLOTS)


def day_status(p: Player, index: dict[int, dict[str, list[dict]]], sp: int) -> dict[str, Any]:
    """:func:`starter_status`, except that a player who is out counts as not playing.

    A probable start wins over an injury status: ESPN can list a pitcher as probable
    before his team has formally activated him.
    """
    status = starter_status(p, index, sp)
    if p.injury_status in UNAVAILABLE_INJURY_STATUSES and status["status"] != PROBABLE:
        return {**status, "plays": False}
    return status


def _match(
    players: list[Player],
    slots: list[int],
    priority: Callable[[Player], tuple],
    current_slot: dict[int, int],
    incumbents: set[int],
) -> dict[int, int]:
    """Bipartite matching (Kuhn's) of players to slot-instances.

    Players are processed in ``priority`` order (lowest first), so the most
    valuable ones claim slots. Augmenting paths move earlier players to another
    slot they can fill rather than turn a later one away. Each player prefers a
    slot-instance matching his *current* slot, minimizing pointless lineup churn.
    Returns {player_id: slot_id}.
    """
    # slot-instances indexed 0..len(slots)-1, each with a concrete slot id
    slot_owner: list[int | None] = [None] * len(slots)  # player_id in each slot-instance
    by_id = {p.id: p for p in players}

    def candidate_idxs(p: Player) -> list[int]:
        # prefer: the player's own current slot, then empty/non-incumbent slots,
        # then (last resort) displace an incumbent — all to minimize churn.
        eligible = set(p.eligible_slots or [])
        cur = current_slot.get(p.id)
        idxs = [i for i, slot in enumerate(slots) if slot in eligible]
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
            if cur is None or augment(by_id[cur], seen):
                slot_owner[idx] = p.id
                return True
        return False

    for p in sorted(players, key=priority):
        augment(p, set())
    return {owner: slots[i] for i, owner in enumerate(slot_owner) if owner is not None}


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
    if status["plays"] and RP_SLOT in set(p.eligible_slots or []):
        return 1
    return 0  # non-probable starter doesn't pitch -> same as team off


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
    ``exclude_from_start`` pitchers are kept out of the pitching slots this day —
    used to enforce the SP-start cap (a start would push you over the limit).
    """
    quality = quality or (lambda p: 0.0)
    exclude_from_start = exclude_from_start or set()
    hitting_slots = expand_hitting_slots(slot_counts)

    # Pin currently-IL players to IL (injured); they can't be started.
    target = {p.id: IL for p in players if current_slot.get(p.id) == IL}
    active_pool = [p for p in players if p.id not in target]
    # Players currently in a starting slot (not bench/IL) — incumbents.
    incumbents = {pid for pid, slot in current_slot.items() if slot not in (BENCH, IL)}

    def status_of(p: Player) -> dict[str, Any]:
        return day_status(p, game_index, scoring_period_id)

    def pitches(p: Player) -> bool:
        """Place him as a pitcher? A two-way player bats, except on days he starts."""
        if not is_pitcher(p) or not set(hitting_slots) & set(p.eligible_slots or []):
            return is_pitcher(p)
        return status_of(p)["status"] == PROBABLE and p.id not in exclude_from_start

    hitters = [p for p in active_pool if not pitches(p)]
    # capped-out pitchers are dropped from contention (fall through to bench)
    pitchers = [p for p in active_pool if pitches(p) and p.id not in exclude_from_start]

    target.update(_match(
        hitters, hitting_slots,
        lambda p: (not status_of(p)["plays"], p.id not in incumbents, -quality(p)),
        current_slot, incumbents,
    ))
    target.update(_match(
        pitchers, expand_pitching_slots(slot_counts),
        lambda p: (-pitcher_value(p, status_of(p)), p.id not in incumbents, -quality(p)),
        current_slot, incumbents,
    ))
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
