"""Tests for write payload builders and the ambiguity-aware resolver."""

from __future__ import annotations

import httpx
import pytest

from espn_fantasy_baseball import writes
from espn_fantasy_baseball.cli import actions
from espn_fantasy_baseball.cli.helpers import Resolution, _match_rows
from espn_fantasy_baseball.client import EspnFantasyBaseball


def test_lineup_transaction_shape():
    body = writes.lineup_transaction(
        team_id=4, scoring_period_id=10, moves=[(99, 16, 14)], member_id="{SW}"
    )
    assert body["type"] == "ROSTER"
    assert body["teamId"] == 4
    assert body["executionType"] == "EXECUTE"
    item = body["items"][0]
    assert item == {
        "playerId": 99,
        "type": "LINEUP",
        "fromLineupSlotId": 16,
        "toLineupSlotId": 14,
    }


def test_free_agent_add_and_drop():
    body = writes.free_agent_transaction(
        team_id=4, scoring_period_id=10, member_id="{SW}",
        add_player_id=1, drop_player_id=2,
    )
    assert body["type"] == "FREEAGENT"
    items = {i["playerId"]: i for i in body["items"]}
    # verified live: ADD carries only toTeamId, DROP only fromTeamId
    assert items[1]["type"] == "ADD" and items[1]["toTeamId"] == 4 and "fromTeamId" not in items[1]
    assert items[2]["type"] == "DROP" and items[2]["fromTeamId"] == 4 and "toTeamId" not in items[2]
    assert "bidAmount" not in body  # omitted for straight free-agent moves


def test_waiver_sets_type_and_bid():
    body = writes.free_agent_transaction(
        team_id=4, scoring_period_id=10, member_id="{SW}",
        add_player_id=1, waiver=True, bid_amount=15,
    )
    assert body["type"] == "WAIVER"
    assert body["bidAmount"] == 15


def test_future_roster_type():
    cur = writes.lineup_transaction(
        team_id=4, scoring_period_id=10, moves=[(1, 16, 2)], member_id="x"
    )
    fut = writes.lineup_transaction(
        team_id=4, scoring_period_id=11, moves=[(1, 16, 2)], member_id="x", future=True
    )
    assert cur["type"] == "ROSTER"
    assert fut["type"] == "FUTURE_ROSTER"  # required for non-current periods


def test_pending_execution_type():
    body = writes.lineup_transaction(
        team_id=4, scoring_period_id=10, moves=[(1, 16, 12)], member_id="x", execute=False
    )
    assert body["executionType"] == "PENDING"


def test_free_agent_requires_a_player():
    with pytest.raises(ValueError):
        writes.free_agent_transaction(team_id=4, scoring_period_id=1, member_id="x")


def test_resolver_ambiguous_vs_exact():
    rows = [
        {"player_id": 1, "name": "Luis Garcia"},
        {"player_id": 2, "name": "Luis Garcia Jr."},
        {"player_id": 3, "name": "Aaron Judge"},
    ]
    assert Resolution("garcia", _match_rows(rows, "garcia")).ambiguous
    r = Resolution("aaron judge", _match_rows(rows, "aaron judge"))
    assert r.found and r.player_id == 3
    # exact-name match beats a longer substring sibling
    exact = Resolution("luis garcia", _match_rows(rows, "luis garcia"))
    assert exact.found and exact.player_id == 1


def _mock_client(handler) -> EspnFantasyBaseball:
    return EspnFantasyBaseball(
        1, 2026, swid="ABC", espn_s2="t", transport=httpx.MockTransport(handler)
    )


def test_plan_move_builds_payload_from_roster():
    def handler(req):
        if "kona_game_state" in str(req.url):
            return httpx.Response(200, json={"currentScoringPeriod": {"id": 42}})
        return httpx.Response(200, json={"teams": [{
            "id": 4, "name": "T",
            "roster": {"entries": [{
                "lineupSlotId": 16, "playerId": 7,
                "playerPoolEntry": {"player": {"id": 7, "fullName": "Tarik Skubal"}},
            }]},
        }]})

    plan = actions.plan_move(_mock_client(handler), 4, "Skubal", "SP")
    assert plan["ok"]
    assert plan["scoring_period_id"] == 42
    assert plan["payload"]["items"][0]["toLineupSlotId"] == 14
    assert plan["payload"]["memberId"] == "{ABC}"


def test_plan_move_fails_loud_on_ambiguity():
    def handler(req):
        return httpx.Response(200, json={"teams": [{
            "id": 4, "name": "T",
            "roster": {"entries": [
                {"lineupSlotId": 16, "playerId": 1,
                 "playerPoolEntry": {"player": {"id": 1, "fullName": "Luis Garcia"}}},
                {"lineupSlotId": 12, "playerId": 2,
                 "playerPoolEntry": {"player": {"id": 2, "fullName": "Luis Garcia Jr"}}},
            ]},
        }]})

    plan = actions.plan_move(_mock_client(handler), 4, "garcia", "bench", scoring_period_id=5)
    assert not plan["ok"]
    assert len(plan["candidates"]) == 2
