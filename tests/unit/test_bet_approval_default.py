"""Default-on human approval before any real-money placement.

Paper mode and stake caps still apply. These tests pin the extra lock: auto without
an opt-out asks, a missing approval never reaches the book, and the documented
opt-out actually places.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from sportsdata_agents.betting import runner
from sportsdata_agents.betting.approval import ENV_NAME, required
from sportsdata_agents.betting.approvals import Store
from sportsdata_agents.betting.execute import Intent, run_intent
from sportsdata_agents.betting.ledger import Ledger
from sportsdata_agents.betting.policy import BettingPolicy, Verdict

pytestmark = pytest.mark.unit

NOON = datetime(2026, 8, 27, 12, 0, tzinfo=UTC)


class Calls:
    def __init__(self, answers: dict | None = None) -> None:
        self.answers = answers or {}
        self.seen: list[str] = []

    async def __call__(self, tool: str, /, **kwargs):
        self.seen.append(tool)
        return self.answers.get(tool, {})


def intent() -> Intent:
    return Intent(
        book="sportsbet",
        legs=[{"market": "h2h", "selection": "Bulldogs"}],
        odds=3.0,
        edge=0.10,
        payload={"betItems": [{"betNo": 1}]},
    )


def test_approval_is_required_by_default(monkeypatch) -> None:
    monkeypatch.delenv(ENV_NAME, raising=False)
    assert required() is True
    assert required(BettingPolicy()) is True
    d = BettingPolicy(book_modes={"sportsbet": "auto"}, books=["sportsbet"]).decide(
        book="sportsbet", edge=0.20, odds=3.0, now=NOON)
    assert d.verdict is Verdict.ASK
    assert "approval required" in d.reason


def test_policy_flag_opts_out(monkeypatch) -> None:
    monkeypatch.delenv(ENV_NAME, raising=False)
    p = BettingPolicy(book_modes={"sportsbet": "auto"}, books=["sportsbet"],
                      require_bet_approval=False)
    assert required(p) is False
    assert p.decide(book="sportsbet", edge=0.20, odds=3.0, now=NOON).verdict is Verdict.PLACE


def test_env_false_opts_out_even_when_policy_flag_is_on(monkeypatch) -> None:
    monkeypatch.setenv(ENV_NAME, "false")
    p = BettingPolicy(book_modes={"sportsbet": "auto"}, books=["sportsbet"],
                      require_bet_approval=True)
    assert required(p) is False
    assert p.decide(book="sportsbet", edge=0.20, odds=3.0, now=NOON).verdict is Verdict.PLACE


def test_env_true_forces_approval_even_when_policy_opts_out(monkeypatch) -> None:
    monkeypatch.setenv(ENV_NAME, "true")
    p = BettingPolicy(book_modes={"sportsbet": "auto"}, books=["sportsbet"],
                      require_bet_approval=False)
    assert required(p) is True
    assert p.decide(book="sportsbet", edge=0.20, odds=3.0, now=NOON).verdict is Verdict.ASK


def test_an_unrecognised_env_value_fails_closed(monkeypatch) -> None:
    monkeypatch.setenv(ENV_NAME, "maybe")
    assert required(BettingPolicy(require_bet_approval=False)) is True


def test_paper_mode_still_places_nothing_when_approval_is_opted_out(monkeypatch) -> None:
    monkeypatch.setenv(ENV_NAME, "false")
    d = BettingPolicy(require_bet_approval=False).decide(
        book="sportsbet", edge=0.50, odds=3.0, now=NOON)
    assert d.verdict is Verdict.PAPER


@pytest.mark.asyncio
async def test_default_auto_does_not_call_the_bookmaker(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv(ENV_NAME, raising=False)
    calls = Calls(answers={"sportsbet_place_bet": {"betId": "B1"}})
    policy = BettingPolicy(book_modes={"sportsbet": "auto"}, books=["sportsbet"])
    out = await run_intent(intent(), policy=policy, ledger=Ledger(tmp_path / "l.jsonl"),
                           call=calls, now=NOON)
    assert out.status == "asked"
    assert calls.seen == []


@pytest.mark.asyncio
async def test_opt_out_lets_auto_place(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(ENV_NAME, "false")
    calls = Calls(answers={"sportsbet_place_bet": {"betId": "B1"}})
    policy = BettingPolicy(book_modes={"sportsbet": "auto"}, books=["sportsbet"])
    out = await run_intent(intent(), policy=policy, ledger=Ledger(tmp_path / "l.jsonl"),
                           call=calls, now=NOON)
    assert out.status == "placed"
    assert calls.seen == ["sportsbet_place_bet"]


@pytest.mark.asyncio
async def test_human_approval_still_places_while_the_lock_is_on(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv(ENV_NAME, raising=False)
    store = Store(tmp_path / "p.json")
    from sportsdata_agents.betting.approvals import new_proposal

    p = store.add(new_proposal(
        book="sportsbet", fixture_id="f1", summary="Bulldogs",
        legs=[{"selection": "Bulldogs"}], stake=1.0, odds=3.0, edge=0.1,
        edge_basis="relative", payload={"betItems": [{}]},
        context={"reprice_args": {}},
    ))
    store.approve(p.id[:8], now=NOON)
    calls = Calls(answers={"sportsbet_place_bet": {"betId": "B7"}})
    outcomes = await runner.place_approved(
        store=store, policy=BettingPolicy(), ledger=Ledger(tmp_path / "l.jsonl"),
        call=calls, now=NOON)
    assert outcomes[0].status == "placed"
    assert "sportsbet_place_bet" in calls.seen
