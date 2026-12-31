"""Human approval before any real-money bet action.

Paper mode, stake caps and the drift gate still apply. This is an extra lock on top:
even a policy set to `auto` pauses for an explicit yes unless the owner has opted out.

The opt-out is deliberate and documented:

    SPORTSDATA_REQUIRE_BET_APPROVAL=false
    agents bet set require_bet_approval=false

Unset, empty, or any value other than a clear false keeps approval ON. An unrecognised
value fails closed — a typo must not silently arm unattended placement.
"""

from __future__ import annotations

import os
from typing import Any

ENV_NAME = "SPORTSDATA_REQUIRE_BET_APPROVAL"
CASHOUT_ENV_NAME = "SPORTSDATA_ALLOW_UNVERIFIED_CASHOUT"

_FALSE = frozenset({"0", "false", "no", "off"})
_TRUE = frozenset({"1", "true", "yes", "on"})


def env_override() -> bool | None:
    """The env var as a boolean, or None when it is unset so the policy flag decides."""
    raw = os.environ.get(ENV_NAME)
    if raw is None:
        return None
    value = raw.strip().lower()
    if value == "":
        return None
    if value in _FALSE:
        return False
    if value in _TRUE:
        return True
    # Fail closed: a typo is not an opt-out.
    return True


def unverified_cashout_allowed() -> bool:
    """Cash-out execution stays off unless the owner opts in with an explicit true.

    Unset, empty, false, or any unrecognised value fails closed. Quotes are unaffected.
    """
    raw = os.environ.get(CASHOUT_ENV_NAME)
    if raw is None:
        return False
    return raw.strip().lower() in _TRUE


def required(policy: Any | None = None) -> bool:
    """True when a real-money action must wait for a human.

    Env wins when set, so an operator can force the lock on or off for a process
    without rewriting the saved policy. When the env var is unset, the policy flag
    decides, and that flag defaults to True.
    """
    override = env_override()
    if override is not None:
        return override
    if policy is None:
        return True
    return bool(getattr(policy, "require_bet_approval", True))


def confirmation_lines(
    *,
    book: str,
    selections: list[dict] | list[str],
    odds: float,
    stake: float,
) -> str:
    """The facts a human must see before saying yes. Typed fields only."""
    legs = []
    for item in selections:
        if isinstance(item, dict):
            parts = [str(item[k]) for k in ("market", "selection", "line") if item.get(k) is not None]
            legs.append(" ".join(parts) if parts else str(sorted(item)))
        else:
            legs.append(str(item))
    ret = stake * odds
    body = "\n".join(f"  • {leg}" for leg in legs) or "  • (no selections listed)"
    return (
        f"{book}\n{body}\n"
        f"stake ${stake:.2f} @ {odds:.2f}  potential return ${ret:.2f}"
    )
