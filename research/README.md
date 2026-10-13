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
| Ridge, 80% minimum | 83.65% | 93.5 | −532.17 |

The unrestricted model improved on staying in by $398.65 per day but trailed immediate exit by $208.02. Its daily gross markout was −$49.95. Gas consumed $116.83 and rebalancing cost $42.32. Even removing gas from those same trades left −$92.27 per day. Starting outside gives zero under this accounting and has a different opening condition.

**What if the provider must remain active?** After examining the initial results, we added an illustrative 80% minimum at every point during the day. The model improved on the calendar by $169.14 per day on average and beat it on all four days. It improved on staying in by $75.58 on average, beating it on three days. It still lost on all four. The policies differed in total active time and switch counts. The comparison does not isolate forecasting skill.

An exact calculation with advance knowledge of every trade gave +$22.37 per day with one permanent exit, +$116.40 with one closed pause, and +$474.72 with unrestricted switching. Those are hindsight benchmarks for a position that starts active, without the 80% constraint. They say how much perfect information could buy on these paths. No implementable policy here earned those amounts.

### Could a better forecast have reached break-even?

The [dynamic program and column generation calculation](methods.md#pricing-the-cost-of-the-commitment) bracket the best possible net flow markout under the 80% mandate. The lower endpoint comes from a feasible schedule using hindsight. The upper endpoint comes from pricing participation shortfalls. Both allow pauses of any length. These are optimization bounds on the recorded paths, not confidence intervals.

| September 2026 | Ridge with mandate | Feasible hindsight | Upper bound with mandate | Best without mandate |
|---|---:|---:|---:|---:|
| 23 | −$789.97 | +$316.89 | +$327.99 | +$503.65 |
| 24 | −$442.70 | +$826.63 | +$830.80 | +$1,070.33 |
| **25** | **−$824.44** | **−$18.63** | **−$14.42** | **+$174.15** |
| 26 | −$71.56 | +$135.52 | +$138.46 | +$150.76 |

September 25 is a useful counterexample within this simulation. Even switching with perfect information, every feasible path lost at least about $14.42. The other dates do not imply that any trader could have identified the profitable switches in time. The calculation assumes the same recorded trades regardless of the simulated provider's decisions. Changing inclusion, gas, the range or the flow model may change the conclusion.

## Reproduction

Run these from the repository root. Versions are in [requirements.txt](requirements.txt).

```powershell
python -B -m pytest -q -p no:cacheprovider research/tests
python -B -m research.lp_study
python -B -m research.validate
python -B -m research.figure
```

* The LP run requires the existing compiled replay in `liquidity/build`, cached main-pool development opening state, daily events and Binance bars for September 15–26. The first hour of the first day is excluded for warmup. Each day's clock, continuity, fee assumption and response to a future price shock are checked. The separate [full development replay](../liquidity/reports/replay-main-dev.json) recorded zero discrepancies against the chain snapshot over 40 days.
* The scripts use cached public data. No keys, order placement or network calls are required. The JSON report contains model choices and local file hashes. Binary and archive hashes can differ after a rebuild. Run validation before replacing outputs to check an existing run, and archive old outputs before a replication.
* Without the large caches, the synthetic tests, evidence search, saved results and figure script still work. The original data collection steps live under [liquidity](../liquidity/collect.py). This study never calls a holdout stage.

## Find evidence for a claim

The [offline index](sources.json) holds 6 source records with author, venue, locator, summary, limitation and relevance to the experiment. [BM25 retrieval](evidence.py) ranks lexical matches. It searches the curated records, including some abstract-only summaries. It cannot establish priority or exhaustive coverage. The methods note links each important comparison back to a source. No paper text enters the trading features.

```powershell
python -B -X utf8 -m research.evidence "exit re-entry gas markout" --topic liquidity --limit 3
```

## Scope

I had already seen these dates. The study doesn't establish a live advantage or a basis for deploying capital.
