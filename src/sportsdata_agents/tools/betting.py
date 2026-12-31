"""Native betting tools — the only route from an agent to a bookmaker money path.

Raw MCP placement tools are refused by the harness. These wrappers quote, request a
price, read an account, and PROPOSE a bet. Whether a proposal is recorded, asked, or
(after a human yes) placed is the betting policy, not the model.

Stake is never taken as a free instruction to place: the policy sizes the bet. The
model may suggest a combination; it does not get to send `*_place_bet`.
"""

from __future__ import annotations

from typing import Any

from sportsdata_agents.agents.harness import ToolDef
from sportsdata_agents.betting.approval import confirmation_lines
from sportsdata_agents.betting.approval import required as approval_required
from sportsdata_agents.betting.books import (
    APPROVAL_STATUS_TOOL,
    catalogue,
    quote_sgm,
    read_balance,
    read_history,
    read_open_bets,
    request_price,
)
from sportsdata_agents.betting.money_actions import propose_or_run
from sportsdata_agents.betting.transport import dispatch
from sportsdata_agents.quant.market_signal import signal as market_signal


async def _mcp_call(name: str, args: dict[str, Any], groups: list[str]) -> Any:
    from sportsdata_agents.config import get_settings
    from sportsdata_agents.mcp.manager import MCPManager

    async with MCPManager(groups=groups, command=get_settings().mcp_command) as manager:
        return await manager.call_tool(name, args)


def _groups_for(book: str, *, write: bool = False, account: bool = False) -> list[str]:
    from sportsdata_agents.betting.books import canonical
    from sportsdata_agents.betting.live import PRICING_GROUPS, REPRICE_GROUPS

    b = canonical(book)
    groups: list[str] = []
    groups.extend(PRICING_GROUPS.get(b, [f"{b}.sport", f"{b}.sports"]))
    if account:
        groups.extend(REPRICE_GROUPS.get(b, []))
        groups.append(f"{b}.account")
    if write:
        groups.append(f"{b}.write")
    # Unique, stable order.
    seen: list[str] = []
    for g in groups:
        if g not in seen:
            seen.append(g)
    return seen


def _caller(groups: list[str]):
    async def call(tool: str, /, **kwargs: Any) -> Any:
        return await _mcp_call(tool, kwargs, groups)

    return call


async def book_capabilities(args: dict[str, Any]) -> Any:
    """Which books this plane can quote, place, or read, and which MCP tools it will try."""
    return {
        "books": catalogue(),
        "approval_required": approval_required(),
        "cashout_execute": False,
        "cashout_execute_unverified": True,
        "mcp_approval_status_tool": APPROVAL_STATUS_TOOL,
    }


async def bet_approval_status_tool(args: dict[str, Any]) -> Any:
    """Report the agents approval lock, and the MCP server's matching status when present."""
    local = {
        "require_bet_approval": approval_required(),
        "env": "SPORTSDATA_REQUIRE_BET_APPROVAL",
        "default": True,
        "source": "sportsdata-agents",
    }
    try:
        mcp_status = await _mcp_call(APPROVAL_STATUS_TOOL, {}, [])
    except Exception as exc:
        return {
            **local,
            "mcp": None,
            "mcp_reason": (
                f"{APPROVAL_STATUS_TOOL} is not available on this data plane "
                f"({type(exc).__name__}: {exc}). Agents approval still defaults on."
            ),
        }
    return {**local, "mcp": mcp_status, "mcp_tool": APPROVAL_STATUS_TOOL}


async def sgm_quote_tool(args: dict[str, Any]) -> Any:
    """Price a same-game multi (or multi) at one book, or at every book that can quote."""
    books = args.get("books") or ([args["book"]] if args.get("book") else None)
    if not books:
        books = [
            "sportsbet", "tab", "entain", "unibet", "pointsbet", "betr",
            "dabble", "palmerbet", "picklebet",
        ]
    payload = dict(args.get("params") or {})
    # Allow top-level kwargs besides book/books/params.
    for key, value in args.items():
        if key not in {"book", "books", "params"}:
            payload.setdefault(key, value)

    results = []
    for book in books:
        groups = _groups_for(str(book))
        result = await quote_sgm(_caller(groups), str(book), **payload)
        results.append({
            "book": book,
            "ok": result.ok,
            "tool": result.tool,
            "quote": result.payload,
            "reason": result.reason,
            "tried": result.tried,
        })
    priced = [r for r in results if r["ok"]]
    return {
        "quoted": len(priced),
        "results": results,
        "note": "Quotes only. Nothing was placed. Request a fresh price immediately before any proposal.",
    }


async def sgm_request_tool(args: dict[str, Any]) -> Any:
    """Ask the book for a bettable price (slip / enquiry) before proposing a placement."""
    book = str(args["book"])
    payload = dict(args.get("params") or {})
    for key, value in args.items():
        if key not in {"book", "params"}:
            payload.setdefault(key, value)
    groups = _groups_for(book, account=True)
    result = await request_price(_caller(groups), book, **payload)
    return {
        "book": book,
        "ok": result.ok,
        "tool": result.tool,
        "quote": result.payload,
        "reason": result.reason,
        "tried": result.tried,
        "note": (
            "This is a price request, not a bet. Placement still needs a proposal "
            "and, by default, a human approval."
        ),
    }


async def account_balance_tool(args: dict[str, Any]) -> Any:
    book = str(args["book"])
    result = await dispatch(book, "balance", mcp=_caller(_groups_for(book, account=True)))
    if not result.ok:
        fallback = await read_balance(_caller(_groups_for(book, account=True)), book)
        result = fallback if fallback.ok else result
    return {"book": book, "ok": result.ok, "tool": result.tool,
            "balance": result.payload, "reason": result.reason, "tried": result.tried}


async def open_bets_tool(args: dict[str, Any]) -> Any:
    book = str(args["book"])
    kwargs = {}
    if book.lower() == "sportsbet":
        kwargs["filterType"] = args.get("filterType", "PENDING")
    result = await read_open_bets(_caller(_groups_for(book, account=True)), book, **kwargs)
    return {"book": book, "ok": result.ok, "tool": result.tool,
            "bets": result.payload, "reason": result.reason, "tried": result.tried}


async def bet_status_tool(args: dict[str, Any]) -> Any:
    book = str(args["book"])
    kwargs = {}
    if args.get("bet_id"):
        kwargs["bet_id"] = args["bet_id"]
    from sportsdata_agents.betting.books import capability

    cap = capability(book)
    if cap is not None and cap.status:
        result = await dispatch(
            book, "history", mcp=_caller(_groups_for(book, account=True)), **kwargs,
        )
    else:
        result = await read_history(_caller(_groups_for(book, account=True)), book, **kwargs)
    return {"book": book, "ok": result.ok, "tool": result.tool,
            "history": result.payload, "reason": result.reason, "tried": result.tried}


async def market_fair_signal_tool(args: dict[str, Any]) -> Any:
    return market_signal(
        selection=str(args.get("selection", "")),
        book_prices=list(args["book_prices"]),
        exchange_back=args.get("exchange_back"),
        exchange_lay=args.get("exchange_lay"),
        commission=float(args.get("commission", 0.05)),
    )


async def bet_propose_tool(args: dict[str, Any]) -> Any:
    """Build a proposal for a human. Never places while approval is required (the default).

    The model supplies book, legs, odds and a summary. Stake comes from the policy.
    """
    from datetime import UTC, datetime

    from sportsdata_agents.betting.approvals import Store, new_proposal
    from sportsdata_agents.betting.ledger import Ledger
    from sportsdata_agents.betting.policy import BettingPolicy, load_policy
    from sportsdata_agents.paths import bet_ledger_path, bet_policy_path, bet_proposals_path

    book = str(args["book"]).lower()
    legs = list(args.get("legs") or [])
    odds = float(args["odds"])
    edge = float(args.get("edge", 0.0))
    summary = str(args.get("summary") or f"{book} bet")

    path = bet_policy_path()
    policy = load_policy(path) if path.exists() else BettingPolicy()
    ledger = Ledger(bet_ledger_path())
    now = datetime.now(UTC)
    today = now.date()
    canon = "entain" if book in {"ladbrokes", "neds"} else book
    decision = policy.decide(
        book=canon,
        edge=edge,
        odds=odds,
        now=now,
        staked_today=ledger.staked_on(today),
        bets_today=ledger.bets_on(today),
        open_exposure=ledger.open_exposure(),
    )

    stake = decision.stake or policy.size(edge=edge, odds=odds)
    confirm = confirmation_lines(book=book, selections=legs, odds=odds, stake=stake or 0.0)

    if decision.verdict.value == "skip":
        return {"status": "skipped", "reason": decision.reason, "confirmation": confirm}

    store = Store.load(bet_proposals_path())
    proposal = new_proposal(
        book=canon,
        fixture_id=str(args.get("fixture_id") or ""),
        summary=summary,
        legs=legs,
        stake=stake or 0.0,
        odds=odds,
        edge=edge,
        edge_basis=policy.edge_basis,
        reason=decision.reason,
        payload=dict(args.get("payload") or {}),
        context={"source": "bet_propose", "params": args.get("params") or {}},
    )
    store.add(proposal)
    return {
        "status": "proposed",
        "proposal_id": proposal.id,
        "approval_required": approval_required(policy),
        "policy_verdict": decision.verdict.value,
        "reason": decision.reason,
        "confirmation": confirm,
        "stake": proposal.stake,
        "odds": proposal.odds,
        "potential_return": round(proposal.stake * proposal.odds, 2),
        "note": (
            "NOTHING WAS PLACED. Approve with `agents bet approve <id>` then "
            "`agents bet place`. Default policy is paper; default approval lock is on."
        ),
    }


async def _money_tool(action: str, args: dict[str, Any], *, book: str) -> Any:
    from sportsdata_agents.betting.approvals import Store
    from sportsdata_agents.betting.ledger import Ledger
    from sportsdata_agents.betting.policy import BettingPolicy, load_policy
    from sportsdata_agents.paths import bet_ledger_path, bet_policy_path, bet_proposals_path

    path = bet_policy_path()
    policy = load_policy(path) if path.exists() else BettingPolicy()
    return await propose_or_run(
        action=action,
        book=book,
        selections=list(args.get("selections") or args.get("legs") or []),
        odds=float(args.get("odds") or 1.01),
        stake=float(args.get("stake") or 0.0),
        payload=dict(args.get("payload") or {}),
        policy=policy,
        ledger=Ledger(bet_ledger_path()),
        store=Store.load(bet_proposals_path()),
    )


async def lay_propose_tool(args: dict[str, Any]) -> Any:
    return await _money_tool("lay", args, book="betfair")


async def cashout_propose_tool(args: dict[str, Any]) -> Any:
    return await _money_tool("cashout", args, book=str(args["book"]))


async def cashout_quote_tool(args: dict[str, Any]) -> Any:
    book = str(args["book"])
    payload = dict(args.get("payload") or {})
    result = await dispatch(
        book, "cashout_quote",
        mcp=_caller(_groups_for(book, account=True)),
        payload=payload,
        **payload,
    )
    return {
        "book": book, "ok": result.ok, "tool": result.tool,
        "quote": result.payload, "reason": result.reason,
        "note": "Quote only. Cash-out execution is unverified and off by default.",
    }


async def cancel_propose_tool(args: dict[str, Any]) -> Any:
    return await _money_tool("cancel", args, book="betfair")


BETTING_TOOLS: dict[str, ToolDef] = {
    "book_capabilities": ToolDef(
        name="book_capabilities",
        description=(
            "List bookmaker quote/place/balance/history capabilities this plane can reach "
            "via sportsdata-mcp 0.35.0. Cash-out execution is unverified and off by default."
        ),
        parameters={"type": "object", "properties": {}},
        execute=book_capabilities,
    ),
    "sgm_quote": ToolDef(
        name="sgm_quote",
        description="Price a same-game multi or multi at one book or across books. Quote only — does not place.",
        parameters={
            "type": "object",
            "properties": {
                "book": {"type": "string"},
                "books": {"type": "array", "items": {"type": "string"}},
                "params": {"type": "object", "description": "Arguments for the book's SGM pricer"},
            },
        },
        execute=sgm_quote_tool,
    ),
    "sgm_request": ToolDef(
        name="sgm_request",
        description="Request a bettable price slip from a book before proposing a placement. Does not place.",
        parameters={
            "type": "object",
            "properties": {
                "book": {"type": "string"},
                "params": {"type": "object"},
            },
            "required": ["book"],
        },
        execute=sgm_request_tool,
    ),
    "account_balance": ToolDef(
        name="account_balance",
        description="Read the account balance at a bookmaker, when the MCP exposes a balance tool.",
        parameters={
            "type": "object",
            "properties": {"book": {"type": "string"}},
            "required": ["book"],
        },
        execute=account_balance_tool,
    ),
    "open_bets": ToolDef(
        name="open_bets",
        description="Read open/pending bets at a bookmaker from the book's own history.",
        parameters={
            "type": "object",
            "properties": {"book": {"type": "string"}, "filterType": {"type": "string"}},
            "required": ["book"],
        },
        execute=open_bets_tool,
    ),
    "bet_status": ToolDef(
        name="bet_status",
        description="Read bet history / status at a bookmaker. Use after a placement to confirm it landed.",
        parameters={
            "type": "object",
            "properties": {"book": {"type": "string"}, "bet_id": {"type": "string"}},
            "required": ["book"],
        },
        execute=bet_status_tool,
    ),
    "market_fair_signal": ToolDef(
        name="market_fair_signal",
        description=(
            "Public-data signal: vig-free cross-book consensus vs best book price, "
            "optionally vs Betfair back/lay after commission. Not a proprietary model."
        ),
        parameters={
            "type": "object",
            "properties": {
                "selection": {"type": "string"},
                "book_prices": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"book": {"type": "string"}, "odds": {"type": "number"}},
                        "required": ["odds"],
                    },
                },
                "exchange_back": {"type": "number"},
                "exchange_lay": {"type": "number"},
                "commission": {"type": "number"},
            },
            "required": ["book_prices"],
        },
        execute=market_fair_signal_tool,
    ),
    "bet_propose": ToolDef(
        name="bet_propose",
        description=(
            "Propose a bet for human approval. Never places by itself. Shows book, "
            "selections, odds, stake and potential return. Default approval lock is on."
        ),
        parameters={
            "type": "object",
            "properties": {
                "book": {"type": "string"},
                "legs": {"type": "array"},
                "odds": {"type": "number"},
                "edge": {"type": "number"},
                "stake": {"type": "number", "description": "Ignored for sizing — the policy sizes the bet"},
                "summary": {"type": "string"},
                "fixture_id": {"type": "string"},
                "payload": {"type": "object"},
            },
            "required": ["book", "legs", "odds", "edge"],
        },
        execute=bet_propose_tool,
    ),
    "lay_propose": ToolDef(
        name="lay_propose",
        description="Propose a Betfair LAY. Shows liability. Never sends without approval by default.",
        parameters={
            "type": "object",
            "properties": {
                "odds": {"type": "number"},
                "stake": {"type": "number"},
                "selections": {"type": "array"},
                "payload": {"type": "object"},
            },
            "required": ["odds", "stake", "selections"],
        },
        execute=lay_propose_tool,
    ),
    "bet_approval_status": ToolDef(
        name="bet_approval_status",
        description=(
            "Report whether real-money actions currently require human approval. "
            "Reads the agents lock and, when the data plane exposes it, "
            "sportsdata_bet_approval_status. Default is on."
        ),
        parameters={"type": "object", "properties": {}},
        execute=bet_approval_status_tool,
    ),
    "cashout_propose": ToolDef(
        name="cashout_propose",
        description=(
            "Propose cashing out an open bet. Quote first. Execution is unverified and "
            "off by default because the write bodies were never captured."
        ),
        parameters={
            "type": "object",
            "properties": {
                "book": {"type": "string"},
                "stake": {"type": "number"},
                "odds": {"type": "number"},
                "selections": {"type": "array"},
                "payload": {"type": "object"},
            },
            "required": ["book", "payload"],
        },
        execute=cashout_propose_tool,
    ),
    "cashout_quote": ToolDef(
        name="cashout_quote",
        description="Read a cash-out quote (TAB, BetR, Picklebet, Betfair availability). Does not cash out.",
        parameters={
            "type": "object",
            "properties": {"book": {"type": "string"}, "payload": {"type": "object"}},
            "required": ["book"],
        },
        execute=cashout_quote_tool,
    ),
    "cancel_propose": ToolDef(
        name="cancel_propose",
        description="Propose cancelling unmatched exchange orders. Needs approval by default.",
        parameters={
            "type": "object",
            "properties": {"payload": {"type": "object"}, "selections": {"type": "array"}},
            "required": ["payload"],
        },
        execute=cancel_propose_tool,
    ),
}
