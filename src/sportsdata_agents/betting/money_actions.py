"""Approval-gated lay, cash-out, cancel and modify.

These are money-moving even when they return stake rather than spend it. Default
is to pause for a human. Paper mode records and stops. The env/policy opt-out is
the same lock placement uses.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .approval import confirmation_lines, unverified_cashout_allowed
from .approval import required as approval_required
from .approvals import Store, new_proposal
from .books import CASHOUT_EXECUTION_UNVERIFIED
from .ledger import Entry, Ledger
from .policy import BettingPolicy
from .transport import dispatch

MONEY_ACTIONS = frozenset({"place", "lay", "cashout", "cancel", "modify"})


async def propose_or_run(
    *,
    action: str,
    book: str,
    selections: list[dict],
    odds: float,
    stake: float,
    payload: dict[str, Any],
    policy: BettingPolicy,
    ledger: Ledger,
    store: Store | None,
    mcp: Any = None,
    execute: bool = False,
    human_approved: bool = False,
) -> dict[str, Any]:
    if action not in MONEY_ACTIONS:
        return {"status": "refused", "reason": f"unknown money action {action!r}"}

    now = datetime.now(UTC)
    mode = policy.mode_for(book if book in policy.KNOWN_BOOKS else "sportsbet")
    confirm = confirmation_lines(book=book, selections=selections, odds=odds or 1.01, stake=stake)
    if action == "lay":
        liability = stake * max(odds - 1.0, 0.0)
        confirm += f"\nlay liability ${liability:.2f}"

    def record(status: str, reason: str) -> dict[str, Any]:
        ledger.append(Entry(
            intent_id=f"{action}-{book}",
            at=now.isoformat(),
            status=status,  # type: ignore[arg-type]
            book=book,
            reason=reason,
            legs=selections,
            stake=stake,
            odds=odds,
            edge=0.0,
            receipt={},
        ))
        return {
            "status": status,
            "reason": reason,
            "action": action,
            "confirmation": confirm,
            "approval_required": approval_required(policy),
        }

    if action == "cashout" and not unverified_cashout_allowed():
        return record("rejected", CASHOUT_EXECUTION_UNVERIFIED)
    if action == "modify":
        return record(
            "rejected",
            "Betfair has no modify/replace tool. Cancel the unmatched order, then place a new one.",
        )

    if mode == "never":
        return record("skipped", f"policy: {book} is off")
    if mode == "paper" and not execute:
        return record("paper", f"policy: paper mode — {action} recorded, nothing sent")

    needs_human = (not human_approved) and (approval_required(policy) or mode != "auto")

    if needs_human and not execute:
        proposal_id = None
        if store is not None:
            proposal = new_proposal(
                book=book, fixture_id="", summary=f"{action} at {book}",
                legs=selections, stake=stake, odds=odds or 1.01, edge=0.0,
                edge_basis=policy.edge_basis,
                reason=f"{action} requires approval",
                payload=payload,
                context={"action": action},
            )
            store.add(proposal)
            proposal_id = proposal.id
        out = record("asked", f"{action} waiting for human approval")
        out["proposal_id"] = proposal_id
        out["note"] = "NOTHING WAS SENT. Approve, then place/execute."
        return out

    result = await dispatch(book, action, mcp=mcp, payload=payload)
    if not result.ok:
        return record("rejected", result.reason)
    out = record("placed", f"{action} sent via {result.tool}")
    out["receipt"] = result.payload
    out["tool"] = result.tool
    return out
