# Can a liquidity provider step aside in time?

People who supply tokens to a Uniswap pool earn fees and lose to traders who know the next price. I tested whether a provider could spot the losing stretches and leave for a while.

**So far, no.** On two weeks of October 2026 that I kept apart for choosing settings, every rule that took part lost money. Staying out cost nothing.

| $1 million position, 11 to 24 October | Average per day | Days with a gain, of 14 |
|---|---:|---:|
| Always in | −$613.61 | 1 |
| Leave when prices are volatile | −$66.28 | 3 |
| Ridge regression | −$21.89 | 5 |
| Boosted trees | −$0.77 | 3 |
| Always out | $0 | 0 |

The better a rule did, the more it stayed away. Each result values the position's trades at the Binance price 12 seconds later, adds fees, and subtracts gas and rebalancing.

**The final test is still sealed.** The [protocol](protocol.json) sets aside 20 November to 10 December. I haven't downloaded the main pool for those dates or looked at them. The table above comes from the [development stage](reports/development.json) only.

A [separate study](../research/README.md) asks what a provider could have earned with perfect foresight.
