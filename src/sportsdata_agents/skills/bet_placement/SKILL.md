---
name: bet_placement
description: Propose a bet for human approval; never place from the model, and never retry a placement.
triggers: [place a bet, place bet, bet slip, propose a bet, put it on, approval, open bets, account balance]
---
# Proposing a bet

Real money moves only after the policy, a fresh price, and — by default — a human yes
that names the book, the selections, the odds, the stake and the potential return.

## Procedure
1. `book_capabilities` — if the book cannot place here yet, quote and say so.
2. `sgm_request` or the book's price slip. If the price moved, the proposal uses the
   fresh number.
3. `bet_propose` with book, legs, odds and edge. Read back `confirmation` and
   `proposal_id`. Tell the owner nothing has been placed.
4. After they approve and place, `bet_status` / `open_bets`. If the placement timed
   out, read the account. Do not send the bet again.

## Defaults
- Policy mode is `paper`.
- `require_bet_approval` is on. Opt-out is explicit:
  `SPORTSDATA_REQUIRE_BET_APPROVAL=false` or `agents bet set require_bet_approval=false`.
- Stake caps, daily cap and exposure still apply after an opt-out.
- SGM and multi bets use the book's normal `*_place_bet`.
- Cash-out quotes are reads. Cash-out execution is unverified and off by default.
- `bet_approval_status` reports whether approval is currently required.
