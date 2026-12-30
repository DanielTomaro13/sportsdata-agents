# Changelog

## Unreleased

### Added
- Placement at PointsBet, BetR, Dabble, Betfair, Palmerbet and Picklebet through
  the gateway: MCP tool first, local adapter second when a session token is in
  the environment.
- Betfair LAY, unmatched-order cancel/replace, and cash-out execution where the
  book exposes it. Cash-out quotes stay reads.
- `trading_desk` agent and native tools `lay_propose`, `cashout_quote`,
  `cashout_propose`, `cancel_propose`.
- Value scout and arb hunter now carry `market_fair_signal` (book vs exchange
  back/lay).

### Safety
- Lay, cash-out execution, cancel and modify use the same default-on approval
  lock as placement.
- Default-on human approval before any real-money bet (`require_bet_approval`,
  `SPORTSDATA_REQUIRE_BET_APPROVAL`). Opt-out is explicit. Paper mode and stake caps
  still apply.
- `sgm_desk` and `bet_desk` agents, plus `sgm_building` and `bet_placement` skills.
- Native tools: `sgm_quote`, `sgm_request`, `bet_propose`, `book_capabilities`,
  `account_balance`, `open_bets`, `bet_status`, `market_fair_signal`.
- Book capability gateway covering the MarketMover AU books, calling sportsdata-mcp
  tools when they exist and reporting a structured gap when they do not.
- Public-data market signal: cross-book consensus vs best book vs exchange back/lay
  after commission. MarketMover's proprietary model is not included.

### Fixed
- Agents can no longer execute a raw `*_place_bet` tool even if it is granted.
- `agents bet place` now opens the account-tier re-price groups, not a guessed
  `<book>.sport` group.
- Docs that still claimed the platform was advisory-only / unwired to MCP.

### Safety
- Approval confirmation includes book, selections, odds, stake and potential return.
