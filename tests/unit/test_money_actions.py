"""Lay, cash-out and cancel stay behind the default approval lock."""

from __future__ import annotations

import pytest

from sportsdata_agents.betting.approval import ENV_NAME
from sportsdata_agents.betting.ledger import Ledger
from sportsdata_agents.betting.money_actions import propose_or_run
from sportsdata_agents.betting.policy import BettingPolicy
from sportsdata_agents.betting.transport import dispatch
from sportsdata_agents.mcp.manager import moves_money

pytestmark = pytest.mark.unit


@pytest.mark.asyncio
async def test_lay_asks_by_default_and_does_not_send(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv(ENV_NAME, raising=False)
    sent: list[str] = []

    async def mcp(tool: str, /, **kwargs):
        sent.append(tool)
        return {"result": {"status": "SUCCESS"}}

    out = await propose_or_run(
        action="lay", book="betfair",
        selections=[{"selection": "Horse 4"}],
        odds=4.2, stake=10.0, payload={"marketId": "1.23"},
        policy=BettingPolicy(book_modes={"betfair": "auto"}, books=["betfair"]),
        ledger=Ledger(tmp_path / "l.jsonl"), store=None, mcp=mcp,
    )
    assert out["status"] == "asked"
    assert sent == []
    assert "liability" in out["confirmation"]


@pytest.mark.asyncio
async def test_cashout_opt_out_can_send_when_auto(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(ENV_NAME, "false")

    async def mcp(tool: str, /, **kwargs):
        return {"ok": True, "tool": tool}

    out = await propose_or_run(
        action="cashout", book="pointsbet",
        selections=[{"selection": "open bet"}],
        odds=1.5, stake=5.0, payload={"globalBetId": "G1"},
        policy=BettingPolicy(book_modes={"pointsbet": "auto"}, books=["pointsbet"],
                             require_bet_approval=False),
        ledger=Ledger(tmp_path / "l.jsonl"), store=None, mcp=mcp,
    )
    assert out["status"] == "placed"
    assert out["tool"] == "pointsbet_cashout_bet"


@pytest.mark.asyncio
async def test_paper_never_sends_a_cancel(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(ENV_NAME, "false")
    sent: list[str] = []

    async def mcp(tool: str, /, **kwargs):
        sent.append(tool)
        return {}

    out = await propose_or_run(
        action="cancel", book="betfair",
        selections=[], odds=2.0, stake=0.0, payload={"marketId": "1.23"},
        policy=BettingPolicy(require_bet_approval=False),
        ledger=Ledger(tmp_path / "l.jsonl"), store=None, mcp=mcp,
    )
    assert out["status"] == "paper"
    assert sent == []


@pytest.mark.asyncio
async def test_dispatch_prefers_mcp_over_local(monkeypatch) -> None:
    monkeypatch.setenv("POINTSBET_ACCESS_TOKEN", "should-not-be-used")

    async def mcp(tool: str, /, **kwargs):
        return {"from": "mcp", "tool": tool}

    result = await dispatch("pointsbet", "place", mcp=mcp, payload={"stakeInCents": 50})
    assert result.ok and result.tool == "pointsbet_place_bet"
    assert result.payload["from"] == "mcp"


@pytest.mark.asyncio
async def test_dispatch_fails_closed_without_mcp_or_token(monkeypatch) -> None:
    monkeypatch.delenv("DABBLE_ACCESS_TOKEN", raising=False)
    result = await dispatch("dabble", "place", mcp=None, payload={})
    assert result.ok is False
    assert "Nothing was sent" in result.reason


def test_cashout_execute_is_a_money_mover_but_availability_is_not() -> None:
    assert moves_money("pointsbet_cashout_bet")
    assert moves_money("betfair_place_orders")
    assert moves_money("betfair_cancel_orders")
    assert not moves_money("betfair_cashout")
