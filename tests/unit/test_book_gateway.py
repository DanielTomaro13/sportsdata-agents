"""MCP tool resolution for MarketMover-shaped book capabilities."""

from __future__ import annotations

import pytest

from sportsdata_agents.betting.books import (
    APPROVAL_STATUS_TOOL,
    BOOKS,
    call_first,
    canonical,
    catalogue,
    catalogue_tool_names,
    quote_sgm,
    read_balance,
    request_price,
)
from sportsdata_agents.quant.market_signal import exchange_net_odds, signal

pytestmark = pytest.mark.unit

#: Names that must never appear: they are not on sportsdata-mcp 0.35.0.
ABSENT_ON_MCP = frozenset({
    "unibet_balance",
    "unibet_account_balance",
    "unibet_bet_history",
    "unibet_open_bets",
    "picklebet_balance",
    "pointsbet_multi_price",
    "pointsbet_cashout_bet",
    "pointsbet_cashout",
    "betr_cashout_bet",
    "betr_cashout",
    "palmerbet_cashout_bet",
    "betfair_replace_orders",
    "betfair_update_orders",
    "sportsbet_account_balance",
    "tab_account_balance",
    "tab_account_history",
    "entain_account_balance",
    "betfair_bet_history",
})


class Calls:
    def __init__(self, answers: dict | None = None, missing: set[str] | None = None) -> None:
        self.answers = answers or {}
        self.missing = missing or set()
        self.seen: list[str] = []

    async def __call__(self, tool: str, /, **kwargs):
        self.seen.append(tool)
        if tool in self.missing or tool not in self.answers:
            raise RuntimeError(f"unknown tool {tool!r}")
        return self.answers[tool]


def test_ladbrokes_and_neds_alias_to_entain() -> None:
    assert canonical("Ladbrokes") == "entain"
    assert canonical("neds") == "entain"


def test_catalogue_covers_marketmover_books() -> None:
    names = {row["book"] for row in catalogue()}
    assert {"sportsbet", "tab", "entain", "unibet", "pointsbet", "betr",
            "dabble", "betfair", "palmerbet", "picklebet"} <= names
    sportsbet = next(r for r in catalogue() if r["book"] == "sportsbet")
    assert sportsbet["place"] is True
    pointsbet = next(r for r in catalogue() if r["book"] == "pointsbet")
    assert pointsbet["sgm_quote"] is True
    assert pointsbet["place"] is True
    assert BOOKS["pointsbet"].multi_price == ("pointsbet_preprice_multis",)
    betfair = next(r for r in catalogue() if r["book"] == "betfair")
    assert betfair["lay"] is True
    assert betfair["modify"] is False
    assert all(row["cashout_execute"] is False for row in catalogue())
    assert all(row["cashout_execute_unverified"] is True for row in catalogue())


def test_catalogue_does_not_name_tools_the_server_lacks() -> None:
    named = catalogue_tool_names()
    assert ABSENT_ON_MCP.isdisjoint(named)
    assert APPROVAL_STATUS_TOOL in named
    assert "tab_cashout_offers" in named
    assert "betr_cashout_quote" in named
    assert "picklebet_cashout_quote" in named
    assert "palmerbet_place_bet" in named
    assert "palmerbet_sgm_price" in named
    assert "palmerbet_srm_price" in named
    assert "palmerbet_balance" in named
    assert "palmerbet_bet_history" in named
    assert "palmerbet_bet_status" in named
    assert "picklebet_place_bet" in named
    assert "picklebet_sgm_price" in named
    assert "picklebet_bet_history" in named
    assert "picklebet_bet_status" in named
    assert BOOKS["unibet"].balance == ()
    assert BOOKS["unibet"].history == ()
    assert BOOKS["unibet"].open_bets == ()
    assert BOOKS["picklebet"].balance == ()


@pytest.mark.asyncio
async def test_quote_uses_the_live_sgm_tool() -> None:
    calls = Calls(answers={"sportsbet_sgm_price": {"price": 4.5}})
    result = await quote_sgm(calls, "sportsbet", eventId=1)
    assert result.ok and result.tool == "sportsbet_sgm_price"
    assert result.payload["price"] == 4.5


@pytest.mark.asyncio
async def test_missing_mcp_tool_is_reported_not_raised() -> None:
    calls = Calls(missing={"pointsbet_place_bet", "palmerbet_balance"})
    result = await call_first(calls, ("palmerbet_balance",))
    assert result.ok is False
    assert "no MCP tool available" in result.reason


@pytest.mark.asyncio
async def test_sportsbet_balance_uses_the_real_tool_name() -> None:
    calls = Calls(answers={"sportsbet_balance": {"available": 12.5}})
    result = await read_balance(calls, "sportsbet")
    assert result.ok and result.tool == "sportsbet_balance"
    assert calls.seen == ["sportsbet_balance"]


@pytest.mark.asyncio
async def test_unibet_has_no_balance_tool() -> None:
    calls = Calls()
    result = await read_balance(calls, "unibet")
    assert result.ok is False
    assert "no balance tool" in result.reason
    assert calls.seen == []


@pytest.mark.asyncio
async def test_price_request_prefers_the_slip_over_the_anonymous_pricer() -> None:
    calls = Calls(answers={"sportsbet_price_slip": {"ok": True}})
    result = await request_price(calls, "sportsbet", betItems=[])
    assert result.tool == "sportsbet_price_slip"


def test_market_signal_uses_public_consensus_and_exchange_commission() -> None:
    out = signal(
        selection="Bulldogs",
        book_prices=[{"book": "sportsbet", "odds": 2.10}, {"book": "tab", "odds": 2.00}],
        exchange_back=2.20,
        commission=0.05,
    )
    assert out["best_book"] == "sportsbet"
    assert out["basis"].startswith("public")
    assert exchange_net_odds(2.20, 0.05) == pytest.approx(1 + 1.20 * 0.95)
    assert "exchange_net_odds" in out
