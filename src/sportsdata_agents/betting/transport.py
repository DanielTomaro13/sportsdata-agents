"""MCP first, local book adapter second.

When sportsdata-mcp has the tool, the gateway uses it and never opens a second
HTTP path. If the tool is absent, a local adapter may run when the owner has put
a session token in the environment. Neither path logs the token.

Cash-out execution is refused unless SPORTSDATA_ALLOW_UNVERIFIED_CASHOUT is an
explicit true. Quotes still go through. Modify is not a Betfair tool: cancel the
unmatched order and place a new one.
"""

from __future__ import annotations

from typing import Any

from .approval import unverified_cashout_allowed
from .books import CASHOUT_EXECUTION_UNVERIFIED, CallResult, ToolCaller, call_first, capability
from .local_books import LocalBookError, has_local_session, local_call

ACTION_TOOLS = {
    "place": lambda cap: cap.place,
    "lay": lambda cap: cap.place,
    "sgm": lambda cap: cap.sgm_price or cap.srm_price or cap.multi_price,
    "price": lambda cap: cap.price_slip or cap.sgm_price or cap.srm_price,
    "balance": lambda cap: cap.balance,
    "history": lambda cap: cap.status or cap.history or cap.open_bets,
    "open_bets": lambda cap: cap.open_bets or cap.history,
    "cashout": lambda cap: (),
    "cashout_quote": lambda cap: cap.cashout,
    "cancel": lambda cap: cap.cancel,
    "modify": lambda cap: (),
}


async def dispatch(
    book: str,
    action: str,
    *,
    mcp: ToolCaller | None = None,
    client: Any = None,
    **kwargs: Any,
) -> CallResult:
    cap = capability(book)
    if cap is None:
        return CallResult(False, None, reason=f"unknown book {book!r}")

    if action == "cashout" and not unverified_cashout_allowed():
        return CallResult(False, None, reason=CASHOUT_EXECUTION_UNVERIFIED)

    if action == "modify":
        return CallResult(
            False, None,
            reason=(
                f"{cap.display} has no modify/replace tool. Cancel the unmatched "
                "order with cancel_propose, then place a new order. Nothing was sent."
            ),
        )

    names: tuple[str, ...] = ()
    picker = ACTION_TOOLS.get(action)
    if picker:
        names = tuple(picker(cap) or ())

    if mcp is not None and names:
        result = await call_first(mcp, names, **kwargs)
        if result.ok:
            return result

    if action == "cashout" and not unverified_cashout_allowed():
        return CallResult(False, None, reason=CASHOUT_EXECUTION_UNVERIFIED, tried=list(names))

    if has_local_session(cap.book):
        try:
            payload = await local_call(cap.book, action, client=client, **kwargs)
        except LocalBookError as exc:
            return CallResult(False, f"local:{cap.book}:{action}", reason=str(exc), tried=list(names))
        return CallResult(True, f"local:{cap.book}:{action}", payload=payload, tried=list(names))

    missing = ", ".join(names) if names else "(no MCP tool named)"
    token_hint = {
        "pointsbet": "POINTSBET_ACCESS_TOKEN",
        "betr": "BETR_SESSION_ID",
        "dabble": "DABBLE_ACCESS_TOKEN",
        "palmerbet": "PALMERBET_ACCESS_TOKEN",
        "picklebet": "PICKLEBET_ACCESS_TOKEN",
        "betfair": "BETFAIR_SESSION_TOKEN and BETFAIR_APP_KEY",
    }.get(cap.book)
    extra = f" or set {token_hint}" if token_hint else ""
    if action == "balance" and not cap.balance:
        extra = ""
        missing = f"{cap.display} has no balance tool"
    if action in {"history", "open_bets"} and not names:
        extra = ""
        missing = f"{cap.display} has no {action.replace('_', '-')} tool"
    return CallResult(
        False, None,
        reason=(
            f"{cap.display} {action} is not available via MCP ({missing}){extra}. "
            "Nothing was sent."
        ),
        tried=list(names),
    )
