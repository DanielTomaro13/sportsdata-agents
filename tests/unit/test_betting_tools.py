"""Native betting tools propose; they do not place. Agents cannot call place_bet."""

from __future__ import annotations

from typing import Any

import pytest

from sportsdata_agents.agents.harness import Harness, ToolDef
from sportsdata_agents.tools.betting import bet_propose_tool, book_capabilities
from sportsdata_agents.tools.registry import NATIVE_TOOLS
from tests.unit.test_harness import WS, ScriptedProvider, make_spec, text_reply, tool_reply

pytestmark = pytest.mark.unit


def test_betting_tools_are_registered() -> None:
    for name in ("book_capabilities", "bet_approval_status", "sgm_quote", "sgm_request",
                 "bet_propose", "account_balance", "open_bets", "bet_status",
                 "market_fair_signal", "lay_propose", "cashout_propose", "cashout_quote",
                 "cancel_propose"):
        assert name in NATIVE_TOOLS


@pytest.mark.asyncio
async def test_book_capabilities_lists_approval_default(monkeypatch) -> None:
    monkeypatch.delenv("SPORTSDATA_REQUIRE_BET_APPROVAL", raising=False)
    out = await book_capabilities({})
    assert out["approval_required"] is True
    assert out["cashout_execute"] is False
    assert any(b["book"] == "sportsbet" for b in out["books"])


@pytest.mark.asyncio
async def test_bet_approval_status_defaults_on_when_mcp_is_absent(monkeypatch) -> None:
    from sportsdata_agents.tools.betting import bet_approval_status_tool

    monkeypatch.delenv("SPORTSDATA_REQUIRE_BET_APPROVAL", raising=False)

    async def boom(*_a, **_k):
        raise RuntimeError("mcp unavailable")

    monkeypatch.setattr("sportsdata_agents.tools.betting._mcp_call", boom)
    out = await bet_approval_status_tool({})
    assert out["require_bet_approval"] is True
    assert out["mcp"] is None


@pytest.mark.asyncio
async def test_bet_propose_files_a_proposal_and_does_not_place(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SPORTSDATA_AGENTS_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SPORTSDATA_REQUIRE_BET_APPROVAL", raising=False)
    out = await bet_propose_tool({
        "book": "sportsbet",
        "legs": [{"market": "h2h", "selection": "Bulldogs"}],
        "odds": 3.2,
        "edge": 0.08,
        "summary": "Bulldogs h2h",
    })
    assert out["status"] == "proposed"
    assert out["approval_required"] is True
    assert "NOTHING WAS PLACED" in out["note"]
    assert "potential return" in out["confirmation"]
    assert out["potential_return"] == pytest.approx(out["stake"] * 3.2)


@pytest.mark.asyncio
async def test_harness_refuses_a_raw_place_bet_even_when_granted() -> None:
    executed: list[Any] = []

    async def execute(args: dict[str, Any]) -> Any:
        executed.append(args)
        return "placed"

    tool = ToolDef(name="sportsbet_place_bet", description="", parameters={"type": "object"},
                   execute=execute)
    provider = ScriptedProvider(tool_reply("sportsbet_place_bet"), text_reply("ok"))
    h = Harness(make_spec(), provider=provider, workspace=WS, tools=[tool])
    res = await h.run("place it")
    tool_msgs = [m for m in res.messages if m.get("role") == "tool"]
    assert executed == []
    assert "cannot be called by an agent" in tool_msgs[0]["content"]
