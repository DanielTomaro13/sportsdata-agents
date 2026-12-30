"""Bookmaker capability catalogue and MCP tool resolution.

MarketMover places and quotes across more Australian books than this plane currently
has placement adapters for. This module is the seam: agents ask for a capability
(quote an SGM, request a slip, place, read a balance, list open bets) and the gateway
calls the sportsdata-mcp tool when it exists. When the parallel MCP work lands a new
tool, the same names start working without a second rewrite.

Nothing here talks to a bookmaker HTTP API. Credentials stay in the MCP process.
Proprietary MarketMover pricing is not used; quotes come from the books themselves
or from public cross-book / exchange prices already in this repo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class ToolCaller(Protocol):
    async def __call__(self, tool: str, /, **kwargs: Any) -> Any: ...


#: Canonical book ids. Entain is one stack with two brands (Ladbrokes, Neds).
ALIASES = {
    "ladbrokes": "entain",
    "neds": "entain",
    "lb": "entain",
}


@dataclass(frozen=True)
class BookCapability:
    """What this plane can ask a book to do, and which MCP tools it will try.

    `place` / `balance` / `history` list candidate tool names in preference order so a
    newly published MCP tool is picked up by name without editing call sites.
    """

    book: str
    display: str
    sgm_price: tuple[str, ...] = ()
    multi_price: tuple[str, ...] = ()
    price_slip: tuple[str, ...] = ()
    place: tuple[str, ...] = ()
    balance: tuple[str, ...] = ()
    history: tuple[str, ...] = ()
    open_bets: tuple[str, ...] = ()
    validate: tuple[str, ...] = ()
    cashout: tuple[str, ...] = ()
    cancel: tuple[str, ...] = ()
    modify: tuple[str, ...] = ()
    notes: str = ""
    #: Placement adapter exists in betting.adapters / execute.PLACE_TOOL / local_books.
    can_place_here: bool = False
    can_lay: bool = False
    can_cashout: bool = False


BOOKS: dict[str, BookCapability] = {
    "sportsbet": BookCapability(
        book="sportsbet", display="Sportsbet",
        sgm_price=("sportsbet_sgm_price",),
        price_slip=("sportsbet_price_slip",),
        place=("sportsbet_place_bet",),
        history=("sportsbet_bet_history",),
        open_bets=("sportsbet_bet_history", "sportsbet_open_bets"),
        balance=("sportsbet_balance", "sportsbet_account_balance"),
        can_place_here=True,
        notes="SGM is one leg with several parts. Confirm via bet history; 202 is not a receipt.",
    ),
    "tab": BookCapability(
        book="tab", display="TAB",
        sgm_price=("tab_sgm_price",),
        multi_price=("tab_multi_builder", "tab_sgm_price"),
        price_slip=("tab_price_slip",),
        place=("tab_place_bet",),
        history=("tab_bet_history", "tab_account_history"),
        open_bets=("tab_open_bets", "tab_bet_history"),
        balance=("tab_balance", "tab_account_balance"),
        can_place_here=True,
        notes="Account-tier price slip issues the decoTokens placement needs.",
    ),
    "entain": BookCapability(
        book="entain", display="Ladbrokes/Neds",
        sgm_price=("entain_sgm_price",),
        place=("entain_place_bet",),
        history=("entain_bet_history",),
        open_bets=("entain_open_bets", "entain_bet_history"),
        balance=("entain_balance", "entain_account_balance"),
        can_place_here=True,
        notes="Unverified headless credential; auto placement asks unless allow_unverified_auto.",
    ),
    "unibet": BookCapability(
        book="unibet", display="Unibet",
        sgm_price=("unibet_sgm_price",),
        place=("unibet_place_bet",),
        validate=("unibet_validate_coupon",),
        history=("unibet_bet_history",),
        open_bets=("unibet_open_bets", "unibet_bet_history"),
        balance=("unibet_balance", "unibet_account_balance"),
        can_place_here=True,
        notes="Odds in thousandths. Validate coupon before placing.",
    ),
    "pointsbet": BookCapability(
        book="pointsbet", display="PointsBet",
        sgm_price=("pointsbet_sgm_price",),
        multi_price=("pointsbet_preprice_multis", "pointsbet_multi_price"),
        place=("pointsbet_place_bet",),
        history=("pointsbet_bet_history",),
        open_bets=("pointsbet_open_bets", "pointsbet_bet_history"),
        balance=("pointsbet_balance",),
        cashout=("pointsbet_cashout_bet", "pointsbet_cashout"),
        can_place_here=True,
        can_cashout=True,
        notes="SGM quoting is live. Placement and cash-out use MCP when present, else a local session token.",
    ),
    "betr": BookCapability(
        book="betr", display="BetR",
        sgm_price=("betr_sgm_price",),
        place=("betr_place_bet",),
        history=("betr_bet_history",),
        open_bets=("betr_open_bets", "betr_bet_history"),
        balance=("betr_balance",),
        cashout=("betr_cashout_bet", "betr_cashout"),
        can_place_here=True,
        can_cashout=True,
        notes="SGM quoting is live. Placement and cash-out use MCP when present, else a local session token.",
    ),
    "dabble": BookCapability(
        book="dabble", display="Dabble",
        sgm_price=("dabble_sgm_price",),
        place=("dabble_place_bet",),
        history=("dabble_bet_history",),
        open_bets=("dabble_open_bets",),
        balance=("dabble_balance",),
        can_place_here=True,
        notes="Placement uses MCP when present, else DABBLE_ACCESS_TOKEN against the public API.",
    ),
    "betfair": BookCapability(
        book="betfair", display="Betfair",
        place=("betfair_place_bet", "betfair_place_orders"),
        history=("betfair_bet_history", "betfair_current_orders"),
        open_bets=("betfair_current_orders", "betfair_open_bets"),
        balance=("betfair_balance", "betfair_account_funds"),
        cashout=("betfair_cashout",),
        cancel=("betfair_cancel_orders",),
        modify=("betfair_replace_orders", "betfair_update_orders"),
        can_place_here=True,
        can_lay=True,
        notes="Exchange BACK and LAY via placeOrders. Cancel/replace unmatched orders. "
              "betfair_cashout is a read of availability; executing a cash-out still needs approval.",
    ),
    "palmerbet": BookCapability(
        book="palmerbet", display="Palmerbet",
        sgm_price=("palmerbet_sgm_price",),
        place=("palmerbet_place_bet",),
        history=("palmerbet_bet_history",),
        balance=("palmerbet_balance",),
        cashout=("palmerbet_cashout_bet",),
        can_place_here=True,
        can_cashout=True,
        notes="Placement/cash-out use MCP when present, else PALMERBET_ACCESS_TOKEN. Captcha is not bypassed.",
    ),
    "picklebet": BookCapability(
        book="picklebet", display="Picklebet",
        sgm_price=("picklebet_sgm_price",),
        place=("picklebet_place_bet",),
        history=("picklebet_bet_history",),
        balance=("picklebet_balance",),
        can_place_here=True,
        notes="Placement uses MCP when present, else PICKLEBET_ACCESS_TOKEN. Login stays on the book's page.",
    ),
}


def canonical(book: str) -> str:
    key = (book or "").strip().lower()
    return ALIASES.get(key, key)


def capability(book: str) -> BookCapability | None:
    return BOOKS.get(canonical(book))


def catalogue() -> list[dict[str, Any]]:
    """Public capability matrix for agents and the CLI. No credentials, no endpoints."""
    rows = []
    for cap in BOOKS.values():
        rows.append({
            "book": cap.book,
            "display": cap.display,
            "sgm_quote": bool(cap.sgm_price),
            "multi_quote": bool(cap.multi_price or cap.sgm_price),
            "price_slip": bool(cap.price_slip),
            "place": cap.can_place_here,
            "place_tools": list(cap.place),
            "balance_tools": list(cap.balance),
            "history_tools": list(cap.history or cap.open_bets),
            "cashout_quote": bool(cap.cashout),
            "lay": cap.can_lay,
            "cashout_execute": cap.can_cashout,
            "cancel": bool(cap.cancel),
            "notes": cap.notes,
        })
    return rows


@dataclass
class CallResult:
    ok: bool
    tool: str | None
    payload: Any = None
    reason: str = ""
    tried: list[str] = field(default_factory=list)


def _missing_tool(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(s in text for s in ("unknown tool", "not found", "no tool", "not registered"))


async def call_first(
    call: ToolCaller,
    names: tuple[str, ...] | list[str],
    /,
    **kwargs: Any,
) -> CallResult:
    """Call the first MCP tool that exists. Missing tools are a capability gap, not a crash."""
    tried: list[str] = []
    last_error = ""
    for name in names:
        tried.append(name)
        try:
            payload = await call(name, **kwargs)
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if _missing_tool(exc):
                continue
            return CallResult(False, name, reason=last_error, tried=tried)
        if isinstance(payload, dict) and payload.get("error"):
            err = str(payload.get("error"))
            if _missing_tool(Exception(err)):
                last_error = err
                continue
        return CallResult(True, name, payload=payload, tried=tried)
    wanted = ", ".join(names) if names else "(none registered)"
    return CallResult(
        False, None,
        reason=(
            f"no MCP tool available yet ({wanted}). "
            "The sportsdata-mcp MarketMover bet/SGM PR may still be landing; "
            f"last error: {last_error or 'not attempted'}"
        ),
        tried=tried,
    )


async def quote_sgm(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    names = cap.sgm_price or cap.multi_price
    if not names:
        return CallResult(False, None, reason=f"{cap.display} has no SGM/multi pricer in this catalogue")
    return await call_first(call, names, **kwargs)


async def request_price(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    """Ask the book for a bettable quote BEFORE placing — slip, else SGM pricer."""
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    names = cap.price_slip or cap.sgm_price or cap.multi_price
    if not names:
        return CallResult(False, None, reason=f"{cap.display} has no price-request tool yet")
    return await call_first(call, names, **kwargs)


async def read_balance(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    if not cap.balance:
        return CallResult(False, None, reason=f"{cap.display} has no balance tool in this catalogue")
    return await call_first(call, cap.balance, **kwargs)


async def read_history(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    names = cap.history or cap.open_bets
    if not names:
        return CallResult(False, None, reason=f"{cap.display} has no bet-history tool yet")
    return await call_first(call, names, **kwargs)


async def read_open_bets(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    names = cap.open_bets or cap.history
    if not names:
        return CallResult(False, None, reason=f"{cap.display} has no open-bets tool yet")
    return await call_first(call, names, **kwargs)


def placement_tool(book: str) -> str | None:
    cap = capability(book)
    if cap is None or not cap.place:
        return None
    return cap.place[0]
