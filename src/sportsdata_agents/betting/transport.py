"""MCP first, local book adapter second.

When sportsdata-mcp grows a tool, the gateway uses it and never opens a second
HTTP path. Until then a local adapter may run if the owner has put a session
token in the environment. Neither path logs the token.
"""

from __future__ import annotations

from typing import Any

from .books import CallResult, ToolCaller, call_first, capability
from .local_books import LocalBookError, has_local_session, local_call

ACTION_TOOLS = {
    "place": lambda cap: cap.place,
    "lay": lambda cap: cap.place,
    "sgm": lambda cap: cap.sgm_price or cap.multi_price,
    "price": lambda cap: cap.price_slip or cap.sgm_price,
    "balance": lambda cap: cap.balance,
    "history": lambda cap: cap.history or cap.open_bets,
    "open_bets": lambda cap: cap.open_bets or cap.history,
    "cashout": lambda cap: tuple(n for n in cap.cashout if "cashout_bet" in n or n.endswith("_cashout_execute")),
    "cashout_quote": lambda cap: cap.cashout,
    "cancel": lambda cap: getattr(cap, "cancel", ()),
    "modify": lambda cap: getattr(cap, "modify", ()),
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

    names: tuple[str, ...] = ()
    picker = ACTION_TOOLS.get(action)
    if picker:
        names = tuple(picker(cap) or ())

    if mcp is not None and names:
        result = await call_first(mcp, names, **kwargs)
        if result.ok:
            return result

    if has_local_session(cap.book):
        try:
            payload = await local_call(cap.book, action, client=client, **kwargs)
        except LocalBookError as exc:
            return CallResult(False, f"local:{cap.book}:{action}", reason=str(exc), tried=list(names))
        return CallResult(True, f"local:{cap.book}:{action}", payload=payload, tried=list(names))

    missing = ", ".join(names) if names else "(no MCP tool named yet)"
    token_hint = {
        "pointsbet": "POINTSBET_ACCESS_TOKEN",
        "betr": "BETR_SESSION_ID",
        "dabble": "DABBLE_ACCESS_TOKEN",
        "palmerbet": "PALMERBET_ACCESS_TOKEN",
        "picklebet": "PICKLEBET_ACCESS_TOKEN",
        "betfair": "BETFAIR_SESSION_TOKEN and BETFAIR_APP_KEY",
    }.get(cap.book)
    extra = f" or set {token_hint}" if token_hint else ""
    return CallResult(
        False, None,
        reason=(
            f"{cap.display} {action} is not available via MCP ({missing}){extra}. "
            "Nothing was sent."
        ),
        tried=list(names),
    )
