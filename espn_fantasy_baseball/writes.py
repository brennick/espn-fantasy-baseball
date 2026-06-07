"""Builders for ESPN Fantasy Baseball write transactions.

ESPN performs every roster mutation through a single endpoint::

    POST {WRITES_HOST}/apis/v3/games/flb/seasons/{season}/segments/0/leagues/{league}/transactions/

The request body's ``type`` field selects the operation (``ROSTER`` for lineup
changes, ``FREEAGENT`` for add/drop, ``WAIVER`` for FAAB/priority claims,
``TRADE_PROPOSAL`` for trades). These builders construct those bodies as plain
dicts so the exact payload is visible (the CLI prints it under ``--dry-run``)
and unit-testable without hitting the network.

NOTE ON VERIFICATION: these payload shapes follow ESPN's documented web-app
protocol but have not yet been confirmed against a live transaction for this
project (the captured HAR contained no write requests). Treat the first real
write as a verification step — see ``scripts/capture_write.py``. ESPN responds
to a malformed body with HTTP 400 and an empty response body.
"""

from __future__ import annotations

from typing import Any

EXECUTE = "EXECUTE"
PENDING = "PENDING"


def _exec_type(execute: bool) -> str:
    return EXECUTE if execute else PENDING


def lineup_transaction(
    *,
    team_id: int,
    scoring_period_id: int,
    moves: list[tuple[int, int, int]],
    member_id: str,
    execute: bool = True,
    future: bool = False,
) -> dict[str, Any]:
    """Build a lineup-change transaction.

    ``moves`` is a list of ``(player_id, from_slot_id, to_slot_id)`` tuples.
    Slot ids come from :class:`espn_fantasy_baseball.constants.LineupSlot`
    (e.g. 16 = bench, 12 = UTIL, 14 = SP).

    Set ``future=True`` to edit a lineup for a scoring period that is **not** the
    current one (e.g. tomorrow). ESPN gates these as a distinct ``FUTURE_ROSTER``
    transaction type — a plain ``ROSTER`` for a non-current period is rejected
    with ``409 TRAN_INVALID_SCORINGPERIOD_NOT_CURRENT``. Confirmed against live
    web-app traffic.
    """
    return {
        "isLeagueManager": False,
        "teamId": team_id,
        "type": "FUTURE_ROSTER" if future else "ROSTER",
        "memberId": member_id,
        "scoringPeriodId": scoring_period_id,
        "executionType": _exec_type(execute),
        "items": [
            {
                "playerId": pid,
                "type": "LINEUP",
                "fromLineupSlotId": from_slot,
                "toLineupSlotId": to_slot,
            }
            for (pid, from_slot, to_slot) in moves
        ],
    }


def _acquisition_item(*, player_id: int, action: str, team_id: int) -> dict[str, Any]:
    """An ADD/DROP item. ESPN wants ONLY the relevant side's team id:
    ADD -> toTeamId, DROP -> fromTeamId. Including the other side (or a 0)
    is rejected as "Invalid Input". Confirmed against a live transaction."""
    item: dict[str, Any] = {"playerId": player_id, "type": action}
    if action == "ADD":
        item["toTeamId"] = team_id
    else:  # DROP
        item["fromTeamId"] = team_id
    return item


def free_agent_transaction(
    *,
    team_id: int,
    scoring_period_id: int,
    member_id: str,
    add_player_id: int | None = None,
    drop_player_id: int | None = None,
    bid_amount: int = 0,
    waiver: bool = False,
    execute: bool = True,
) -> dict[str, Any]:
    """Build an add / drop / add-drop transaction.

    Set ``waiver=True`` for a waiver claim (type ``WAIVER`` with a FAAB
    ``bidAmount``); otherwise it's an immediate free-agent move (``FREEAGENT``).
    At least one of ``add_player_id`` / ``drop_player_id`` must be given.
    """
    if add_player_id is None and drop_player_id is None:
        raise ValueError("free_agent_transaction needs an add and/or a drop player id")
    items: list[dict[str, Any]] = []
    if add_player_id is not None:
        items.append(_acquisition_item(player_id=add_player_id, action="ADD", team_id=team_id))
    if drop_player_id is not None:
        items.append(_acquisition_item(player_id=drop_player_id, action="DROP", team_id=team_id))
    body: dict[str, Any] = {
        "isLeagueManager": False,
        "teamId": team_id,
        "type": "WAIVER" if waiver else "FREEAGENT",
        "memberId": member_id,
        "scoringPeriodId": scoring_period_id,
        "executionType": _exec_type(execute),
        "items": items,
    }
    if waiver:
        body["bidAmount"] = bid_amount  # FAAB; omitted for straight free-agent moves
    return body


def trade_transaction(
    *,
    from_team_id: int,
    to_team_id: int,
    member_id: str,
    scoring_period_id: int,
    send_player_ids: list[int],
    receive_player_ids: list[int],
    execute: bool = False,
) -> dict[str, Any]:
    """Build a trade proposal.

    ``send_player_ids`` go from your team to the other team; ``receive_player_ids``
    come back. Trades are proposals (``execute=False`` → PENDING) by default.
    """
    items: list[dict[str, Any]] = []
    for pid in send_player_ids:
        items.append(
            {
                "playerId": pid,
                "type": "TRADE",
                "fromTeamId": from_team_id,
                "toTeamId": to_team_id,
                "isKeeper": False,
                "overallPickNumber": 0,
            }
        )
    for pid in receive_player_ids:
        items.append(
            {
                "playerId": pid,
                "type": "TRADE",
                "fromTeamId": to_team_id,
                "toTeamId": from_team_id,
                "isKeeper": False,
                "overallPickNumber": 0,
            }
        )
    return {
        "teamId": from_team_id,
        "type": "TRADE_PROPOSAL",
        "memberId": member_id,
        "scoringPeriodId": scoring_period_id,
        "executionType": _exec_type(execute),
        "isLeagueManager": False,
        "isPending": True,
        "items": items,
    }
