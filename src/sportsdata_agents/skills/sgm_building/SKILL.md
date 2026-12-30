---
name: sgm_building
description: Build and price a same-game multi from the book's own pricer, never by multiplying legs.
triggers: [sgm, same game multi, same-game multi, bet builder, multi, sgm price, price a multi]
---
# Building and pricing a same-game multi

A same-game multi is not the product of its legs. Books shade correlated outcomes, so
the only price you may quote is the one the book returns for that exact combination.

## Procedure
1. Name the fixture and every leg (market, selection, line). Drop a book that does not
   offer a leg rather than substituting a neighbour.
2. Call `sgm_quote` for each book that can price the combination. Record book, decimal
   odds, and any redundant-leg warning the book returned.
3. Call `sgm_request` immediately before proposing — the quote you show a human must be
   the one you would bet.
4. Compare books on the same combination. Do not de-vig a single SGM as if it were a
   complete market.
5. If the owner wants to act, `bet_propose` with the quoted odds and the scout's edge.
   Stop there. Approval is on by default.

## Do not
- Multiply leg prices and call the product an SGM price.
- Place, or tell the owner a bet is on, without a history/status read.
- Copy a price from one book onto another book's slip.
