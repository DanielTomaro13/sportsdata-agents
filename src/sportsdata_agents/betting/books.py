"""Bookmaker capability catalogue and MCP tool resolution.

Agents ask for a capability (quote an SGM, request a slip, place, read a balance,
list open bets) and the gateway calls the sportsdata-mcp tool that actually exists
on 0.35.0. Candidate lists contain only names the server ships. A missing tool is
a structured gap, not a guessed alias.

Nothing here talks to a bookmaker HTTP API. Credentials stay in the MCP process.
Proprietary MarketMover pricing is not used; quotes come from the books themselves
or from public cross-book / exchange prices already in this repo.

SGM and multi bets go through each book's normal `*_place_bet`. There is no
`*_place_sgm` tool. Cash-out quotes are reads. Cash-out execution is unverified
and off by default: the MCP never captured the write bodies.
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

#: MCP 0.35.0 meta-tool. Reports whether placement currently requires approval.
APPROVAL_STATUS_TOOL = "sportsdata_bet_approval_status"

CASHOUT_EXECUTION_UNVERIFIED = (
    "Cash-out execution is unverified and off by default. sportsdata-mcp 0.35.0 "
    "exposes cash-out quotes only; the write bodies were never captured. Local "
    "HTTP cash-out adapters carry the same unverified risk. Use cashout_quote. "
    "Nothing was sent."
)


@dataclass(frozen=True)
class BookCapability:
    """What this plane can ask a book to do, and which MCP tools it will try.

    Every name in these tuples is a tool sportsdata-mcp 0.35.0 actually registers.
    """

    book: str
    display: str
    sgm_price: tuple[str, ...] = ()
    srm_price: tuple[str, ...] = ()
    multi_price: tuple[str, ...] = ()
    price_slip: tuple[str, ...] = ()
    place: tuple[str, ...] = ()
    balance: tuple[str, ...] = ()
    history: tuple[str, ...] = ()
    open_bets: tuple[str, ...] = ()
    status: tuple[str, ...] = ()
    validate: tuple[str, ...] = ()
    cashout: tuple[str, ...] = ()
    cancel: tuple[str, ...] = ()
    notes: str = ""
    #: Placement adapter exists in betting.adapters / execute.PLACE_TOOL / local_books.
    can_place_here: bool = False
    can_lay: bool = False
    #: Always false until a cash-out write body is captured and verified.
    can_cashout: bool = False


BOOKS: dict[str, BookCapability] = {
    "sportsbet": BookCapability(
        book="sportsbet", display="Sportsbet",
        sgm_price=("sportsbet_sgm_price",),
        price_slip=("sportsbet_price_slip",),
        place=("sportsbet_place_bet",),
        history=("sportsbet_bet_history",),
        open_bets=("sportsbet_open_bets", "sportsbet_bet_history"),
        balance=("sportsbet_balance",),
        can_place_here=True,
        notes="SGM is one leg with several parts. Confirm via bet history; 202 is not a receipt. "
              "SGM placement uses sportsbet_place_bet.",
    ),
    "tab": BookCapability(
        book="tab", display="TAB",
        sgm_price=("tab_sgm_price",),
        multi_price=("tab_multi_builder", "tab_sgm_price"),
        price_slip=("tab_price_slip",),
        place=("tab_place_bet",),
        history=("tab_bet_history", "tab_pending_bets"),
        open_bets=("tab_open_bets", "tab_pending_bets", "tab_bet_history"),
        balance=("tab_balance",),
        cashout=("tab_cashout_offers",),
        can_place_here=True,
        notes="Account-tier price slip issues the decoTokens placement needs. "
              "tab_cashout_offers is a quote. SGM/multi placement uses tab_place_bet.",
    ),
    "entain": BookCapability(
        book="entain", display="Ladbrokes/Neds",
        sgm_price=("entain_sgm_price",),
        place=("entain_place_bet",),
        history=("entain_bet_history",),
        open_bets=("entain_open_bets", "entain_bet_history"),
        balance=("entain_balance",),
        can_place_here=True,
        notes="Unverified headless credential; auto placement asks unless allow_unverified_auto. "
              "SGM placement uses entain_place_bet.",
    ),
    "unibet": BookCapability(
        book="unibet", display="Unibet",
        sgm_price=("unibet_sgm_price",),
        place=("unibet_place_bet",),
        validate=("unibet_validate_coupon",),
        can_place_here=True,
        notes="Odds in thousandths. Validate coupon before placing. "
              "Unibet has no balance, history or open-bets tools. SGM placement uses unibet_place_bet.",
    ),
    "pointsbet": BookCapability(
        book="pointsbet", display="PointsBet",
        sgm_price=("pointsbet_sgm_price",),
        srm_price=("pointsbet_srm_price",),
        multi_price=("pointsbet_preprice_multis",),
        place=("pointsbet_place_bet",),
        history=("pointsbet_bet_history", "pointsbet_settled_bets"),
        open_bets=("pointsbet_open_bets", "pointsbet_pending_bets"),
        balance=("pointsbet_balance",),
        can_place_here=True,
        notes="SGM quoting is live. Multi price is pointsbet_preprice_multis. "
              "SGM/multi placement uses pointsbet_place_bet. Cash-out execution is not exposed.",
    ),
    "betr": BookCapability(
        book="betr", display="BetR",
        sgm_price=("betr_sgm_price",),
        place=("betr_place_bet",),
        history=("betr_bet_history",),
        open_bets=("betr_open_bets", "betr_bet_history"),
        balance=("betr_balance",),
        cashout=("betr_cashout_quote",),
        can_place_here=True,
        notes="SGM quoting is live. betr_cashout_quote is a read. "
              "SGM placement uses betr_place_bet. Cash-out execution is not exposed.",
    ),
    "dabble": BookCapability(
        book="dabble", display="Dabble",
        sgm_price=("dabble_sgm_price",),
        place=("dabble_place_bet",),
        validate=("dabble_validate_bet",),
        history=("dabble_bet_history", "dabble_resulted_bets"),
        open_bets=("dabble_open_bets", "dabble_pending_bets"),
        balance=("dabble_balance",),
        can_place_here=True,
        notes="dabble_validate_bet is the pre-placement dry run. "
              "SGM placement uses dabble_place_bet. Cash-out execution is not exposed.",
    ),
    "betfair": BookCapability(
        book="betfair", display="Betfair",
        place=("betfair_place_orders", "betfair_place_bet"),
        history=("betfair_cleared_orders",),
        open_bets=("betfair_current_orders", "betfair_open_bets"),
        balance=("betfair_balance", "betfair_account_funds"),
        cashout=("betfair_cashout",),
        cancel=("betfair_cancel_orders",),
        can_place_here=True,
        can_lay=True,
        notes="Exchange BACK and LAY via placeOrders. Unmatched orders are cancelled, "
              "then a new order is placed — there is no replace/update tool. "
              "betfair_cashout is a read of availability.",
    ),
    "palmerbet": BookCapability(
        book="palmerbet", display="Palmerbet",
        sgm_price=("palmerbet_sgm_price",),
        srm_price=("palmerbet_srm_price",),
        place=("palmerbet_place_bet",),
        history=("palmerbet_bet_history",),
        status=("palmerbet_bet_status",),
        balance=("palmerbet_balance",),
        can_place_here=True,
        notes="Shapes are unverified on the MCP. SGM/SRM placement uses palmerbet_place_bet. "
              "Cash-out is not exposed. Captcha is not bypassed.",
    ),
    "picklebet": BookCapability(
        book="picklebet", display="Picklebet",
        sgm_price=("picklebet_sgm_price",),
        place=("picklebet_place_bet",),
        history=("picklebet_bet_history",),
        status=("picklebet_bet_status",),
        cashout=("picklebet_cashout_quote",),
        can_place_here=True,
        notes="Shapes are unverified on the MCP. Picklebet has no balance tool. "
              "picklebet_cashout_quote is a read. SGM placement uses picklebet_place_bet. "
              "Login stays on the book's page.",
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
            "sgm_quote": bool(cap.sgm_price or cap.srm_price),
            "multi_quote": bool(cap.multi_price or cap.sgm_price),
            "price_slip": bool(cap.price_slip),
            "place": cap.can_place_here,
            "place_tools": list(cap.place),
            "balance_tools": list(cap.balance),
            "history_tools": list(cap.history or cap.status or cap.open_bets),
            "status_tools": list(cap.status),
            "cashout_quote": bool(cap.cashout),
            "cashout_quote_tools": list(cap.cashout),
            "lay": cap.can_lay,
            "cashout_execute": False,
            "cashout_execute_unverified": True,
            "cancel": bool(cap.cancel),
            "modify": False,
            "notes": cap.notes,
        })
    return rows


def catalogue_tool_names() -> frozenset[str]:
    """Every MCP tool name this catalogue will try."""
    names: set[str] = {APPROVAL_STATUS_TOOL}
    for cap in BOOKS.values():
        for field_name in (
            "sgm_price", "srm_price", "multi_price", "price_slip", "place",
            "balance", "history", "open_bets", "status", "validate", "cashout",
            "cancel",
        ):
            names.update(getattr(cap, field_name))
    return frozenset(names)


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
            f"no MCP tool available ({wanted}). "
            f"last error: {last_error or 'not attempted'}"
        ),
        tried=tried,
    )


async def quote_sgm(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    names = cap.sgm_price or cap.srm_price or cap.multi_price
    if not names:
        return CallResult(False, None, reason=f"{cap.display} has no SGM/multi pricer in this catalogue")
    return await call_first(call, names, **kwargs)


async def request_price(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    """Ask the book for a bettable quote BEFORE placing — slip, else SGM pricer."""
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    names = cap.price_slip or cap.sgm_price or cap.srm_price or cap.multi_price
    if not names:
        return CallResult(False, None, reason=f"{cap.display} has no price-request tool yet")
    return await call_first(call, names, **kwargs)


async def read_balance(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    if not cap.balance:
        return CallResult(False, None, reason=f"{cap.display} has no balance tool")
    return await call_first(call, cap.balance, **kwargs)


async def read_history(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    names = cap.status or cap.history or cap.open_bets
    if not names:
        return CallResult(False, None, reason=f"{cap.display} has no bet-history tool")
    return await call_first(call, names, **kwargs)


async def read_open_bets(call: ToolCaller, book: str, **kwargs: Any) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")
    names = cap.open_bets or cap.history
    if not names:
        return CallResult(False, None, reason=f"{cap.display} has no open-bets tool")
    return await call_first(call, names, **kwargs)


def placement_tool(book: str) -> str | None:
    cap = capability(book)
    if cap is None or not cap.place:
        return None
    return cap.place[0]
