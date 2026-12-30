"""Public-data price signals: book vs cross-book consensus vs exchange.

MarketMover grades a proprietary model price against the market. That model is not
ported. What this repo can honestly compute from public prices is:

* vig-removed consensus across bookmakers (the field's fair probability)
* best takeable book price vs that consensus
* Betfair (or another exchange) back price, optionally shaded by commission

No collector, no fitted curves, no private model file.
"""

from __future__ import annotations

from typing import Any


def _implied(odds: float) -> float:
    if odds <= 1.0:
        raise ValueError(f"decimal odds must exceed 1.0, got {odds}")
    return 1.0 / odds


def consensus_fair(prices: list[float]) -> dict[str, float]:
    """Median implied probability of the same selection across books, as a fair price.

    Median, not mean: one stale or capped quote should not drag the field.
    """
    usable = sorted(p for p in prices if isinstance(p, int | float) and p > 1.0)
    if not usable:
        raise ValueError("need at least one decimal price above 1.0")
    mid = usable[len(usable) // 2] if len(usable) % 2 else (
        (usable[len(usable) // 2 - 1] + usable[len(usable) // 2]) / 2
    )
    # Convert via probability so the even-count average is not done in odds space.
    probs = sorted(_implied(p) for p in usable)
    fair_p = (
        probs[len(probs) // 2]
        if len(probs) % 2
        else (probs[len(probs) // 2 - 1] + probs[len(probs) // 2]) / 2
    )
    return {
        "n": float(len(usable)),
        "consensus_odds": round(1.0 / fair_p, 4),
        "consensus_probability": round(fair_p, 6),
        "median_odds": round(mid, 4),
    }


def exchange_net_odds(back: float, commission: float = 0.05) -> float:
    """Betfair-style back odds after commission on WINNINGS, not on stake.

    net = 1 + (back - 1) * (1 - commission)
    """
    if back <= 1.0:
        raise ValueError(f"exchange back odds must exceed 1.0, got {back}")
    if not 0.0 <= commission < 1.0:
        raise ValueError(f"commission must be in [0, 1), got {commission}")
    return 1.0 + (back - 1.0) * (1.0 - commission)


def signal(
    *,
    selection: str,
    book_prices: list[dict[str, Any]],
    exchange_back: float | None = None,
    exchange_lay: float | None = None,
    commission: float = 0.05,
) -> dict[str, Any]:
    """One selection, every public quote we have, and whether any book beats fair."""
    quotes: list[dict[str, Any]] = []
    for row in book_prices:
        odds = float(row["odds"])
        if odds <= 1.0:
            continue
        quotes.append({"book": str(row.get("book", "?")), "odds": odds})
    if not quotes:
        raise ValueError("book_prices must contain at least one usable decimal price")

    fair = consensus_fair([float(q["odds"]) for q in quotes])
    best = max(quotes, key=lambda q: float(q["odds"]))
    best_odds = float(best["odds"])
    edge = best_odds / fair["consensus_odds"] - 1.0

    out: dict[str, Any] = {
        "selection": selection,
        "books": quotes,
        "best_book": best["book"],
        "best_odds": best_odds,
        **fair,
        "best_vs_consensus": round(edge, 6),
        "best_beats_consensus": edge > 0,
        "basis": "public cross-book consensus (not a proprietary model)",
    }

    if exchange_back is not None:
        net = exchange_net_odds(float(exchange_back), commission)
        out["exchange_back"] = float(exchange_back)
        out["exchange_commission"] = commission
        out["exchange_net_odds"] = round(net, 4)
        out["exchange_beats_best_book"] = net > best_odds
        out["best_book_vs_exchange_net"] = round(best_odds / net - 1.0, 6)
    if exchange_lay is not None:
        if float(exchange_lay) <= 1.0:
            raise ValueError("exchange lay odds must exceed 1.0")
        out["exchange_lay"] = float(exchange_lay)
        # A back at the book vs a lay on the exchange is the classic convert/arb check.
        out["back_lay_gap"] = round(best_odds - float(exchange_lay), 4)
    return out
