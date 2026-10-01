# What could perfect foresight have earned?

An exploratory study on market data from September 2026. Can a liquidity provider reduce losses while remaining available, and how much could better forecasts fix?

On September 25 even a provider with perfect foresight could not break even while remaining posted for at least 80% of blocks at every point in the day. Under the same accounting, removing that requirement let a perfect-foresight strategy earn $174.15. On the other three days, identifiable schedules could have made money with foresight.

[Mathematical methods and research plan](methods.md) · [Saved results](results/liquidity.json) · [Prior work](sources.json)

![Daily pool results at an 80 percent minimum](results/comparison.png)

## Uniswap v3 liquidity provision

Consider a hypothetical $1 million ETH/USDC position on Ethereum, centered daily with a ±5% range. Decisions use information available four seconds after a block and become effective two blocks later. The outcome measures the position's share of historical swap flows at a 12-second reference price, including fees and subtracting switching costs. It omits inventory revaluation, borrowing, hedging and the position's own effect on future trades.

The replay processed **95,355 swaps over 12 days**. We fit a fixed ridge regression on September 15–22 and compared policies on September 23–26. All four comparison days belong to the development period. The negative numbers below are short-horizon flow markouts, not total investment returns.

| Policy | Blocks active | Switches per day | Net USD per day |
|---|---:|---:|---:|
| Always active | 100.00% | 0 | −607.75 |
| Leave at first opportunity | 0.03% | 1 | −1.08 |
| Pause at high volatility | 95.13% | 15.5 | −362.00 |
| Ridge, unrestricted | 62.87% | 97 | −209.10 |
| Calendar, 80% minimum | 80.07% | 114 | −701.31 |
