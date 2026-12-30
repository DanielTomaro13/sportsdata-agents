"""MCP tool resolution for MarketMover-shaped book capabilities."""

from __future__ import annotations

import pytest

from sportsdata_agents.betting.books import (
    call_first,
    canonical,
    catalogue,
    quote_sgm,
    read_balance,
    request_price,
)
from sportsdata_agents.quant.market_signal import exchange_net_odds, signal

pytestmark = pytest.mark.unit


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
    betfair = next(r for r in catalogue() if r["book"] == "betfair")
    assert betfair["lay"] is True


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
    assert "no MCP tool available yet" in result.reason


@pytest.mark.asyncio
async def test_balance_falls_through_candidate_names() -> None:
    calls = Calls(
        answers={"sportsbet_account_balance": {"available": 12.5}},
        missing={"sportsbet_balance"},
    )
    result = await read_balance(calls, "sportsbet")
    assert result.ok and result.tool == "sportsbet_account_balance"
    assert calls.seen == ["sportsbet_balance", "sportsbet_account_balance"]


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
