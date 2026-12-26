# Can liquidity providers on Uniswap make money?

People who supply tokens to a Uniswap pool earn a fee on each trade. If the pool sells ether just before its price jumps, the loss can wipe out that fee. I studied the 0.05% USDC/WETH pool on Ethereum to see how often fees covered those losses, whether a provider could step out in time and how much a fund could raise by selling through the pool.

| Study | Main finding | Data or scenario |
|---|---|---|
| [Uniswap fees](#where-the-fees-went-on-uniswap) | Fees fell short of the pool's trading losses on all three days when measured 12 seconds after each swap. | 22,598 swaps on November 14, 17 and 19, 2026 |
| [When to provide liquidity](#can-a-liquidity-provider-leave-in-time) | Ridge regression made **$58 a day** more than staying out, but the 95% interval was −$30 to +$185. No reliable gain. | One locked test on 21 days, a $1 million position |
| [Withdrawal stress](#what-if-everyone-wants-their-money-back) | A simulated $20 million fund paid **86%** of withdrawals in six sales, versus **45%** in one sale. | Investors requested 30% of the fund, ETH fell 10% and pool liquidity halved. |

I placed no live orders for any of this.

## Where the fees went on Uniswap

On November 17, 2026, traders paid about $5 for every $10,000 they swapped in Uniswap's 0.05% USDC/WETH pool. Uniswap kept $1.25. That left $3.75 for the people who supplied the tokens.

For each swap, I used the Binance price 12 seconds after its Ethereum block to compare what the pool gave up with what it received. For every $10,000 traded that day, the pool gave up about $7.45 more than it got back before fees. That left a loss of $3.70 after fees.

I [checked 22,598 swaps](fees/README.md) across three days. The pool also lost money by that measure on November 14 and 19. Those [figures](fees/results.json) cover the whole pool. An individual provider's return depends on the price range they chose and what they paid in gas.

## Can a liquidity provider leave in time?

If the pool loses money in some stretches, a provider could try to step out before they start. I tested that with a simulated $1 million position in the same pool, covering prices 5% either side of the day's opening price.

First I needed a copy of the pool I could trust. I rewrote Uniswap's arithmetic in [C++](liquidity/cpp/pool.hpp) and replayed 279,500 swaps over 40 days. Every amount matched the blockchain exactly.

Each rule uses only information available four seconds after a block. Its decision takes effect two blocks later. The provider pays a network fee (gas) each time it leaves or returns. On return, it also pays to adjust the amount of ether it holds.

I chose the settings on two weeks in October. Then I locked everything, [wrote down my guess](liquidity/prediction.md) and ran one final test.

| Average per day | October 11 to 24 | Final test, November 20 to December 10 | Time in the pool, final test |
|---|---:|---:|---:|
| Always in | −$613.61 | −$428.20 | 100% |
| Leave when prices are volatile | −$66.28 | −$68.53 | 11% |
| Ridge regression | −$21.89 | +$58.43 | 5% |
| Boosted trees | −$0.77 | −$95.57 | 11% |
| Always out | $0 | $0 | 0% |

**I can't call it a reliable gain.** Ridge regression beat staying out by $58 a day, but the 95% interval runs from −$30 to +$185. Three volatile days in December made all of it. Without them the rule lost about $10 a day. I had guessed it would finish below zero, so I was wrong about the average.

The [liquidity study](liquidity/README.md) has the follow-up checks, including a second pool and a $10 million position that clearly lost money.

What if the provider has promised to stay? In a separate September study, I checked after every block whether the provider had been active for at least 80% of the blocks so far that day. On September 25, even a provider [who knew every future trade](research/README.md#could-a-better-forecast-have-reached-break-even) would have lost at least $14.42 under that rule.

## What if everyone wants their money back?

A fund can look healthy and still be unable to sell fast enough. I invented one with $20 million, 10% in cash and the rest in ether, and made it sell through a copy of the real pool from September 15, 2026.

Some investors ask for their money, the price of ether falls, and other providers pull out of the pool. The fund refuses to sell more than 2% below the outside price. It can sell everything at once, or in six parts over 50 minutes.

| Investors leaving | Ether falls | Pool left | Paid, selling at once | Paid, selling in six parts |
|---:|---:|---:|---:|---:|
| 10% | up to 30% | as little as 10% | 100% | 100% |
| 30% | 0% | 100% | 77% | 100% |
| 30% | 10% | 50% | 45% | 86% |
| 60% | 10% | 50% | 22% | 43% |
| 60% | 10% | 10% | 19% | 23% |

- **Cash covers a small rush.** After that, it depends on how much the pool can absorb.
- **Selling in parts helps only if someone brings the price back.** If other traders close half the gap between sales, the 86% drops to 66%.
- **An old price hurts the investors who stay.** In the 30% withdrawal case with a 10% drop in ether, using the old price raises the amount owed from $5.46 million to $6 million. The remaining investors bear that extra $540,000.

The shocks are made up, and nothing here says how likely they are. All [64 results](liquidity/reports/stress.json) and the [settings](liquidity/stress.json) are in the repository.

## Mistakes I fixed

I found two ways future prices could slip into the model. I now estimate missing block times by counting forward from an earlier time, and I drop training examples that need a price from the next day. I also fixed when a fee change takes effect within a block and made the regression ignore inputs that never change. [All four fixes](liquidity/README.md#mistakes-i-fixed) have tests.

## Run it

You need Python 3.13, CMake, Ninja and g++ with C++20 support. From the repository root:

~~~powershell
python -m pip install -r research/requirements.txt
cmake -S liquidity -B liquidity/build -DCMAKE_CXX_COMPILER=g++ -G Ninja
cmake --build liquidity/build
python -m pytest -q research/tests
cd liquidity
python -m pytest -q
python stress.py
~~~

The tests and the stress run are offline. The replay takes about 19 µs per swap on my laptop, an Intel i7-1370P.

| Folder | What's inside |
|---|---|
| [fees](fees/README.md) | Fees against trading losses, swap by swap |
| [liquidity](liquidity/README.md) | Exact C++ replay, rules for leaving and the withdrawal stress test |
| [research](research/README.md) | What perfect foresight could have earned |

## License

Copyright 2026 Celine Sana. The [Apache License 2.0](LICENSE) covers the original source code, tests and build scripts, subject to the exclusions below. See [NOTICE](NOTICE) for attribution.

The Apache license excludes research optimizers, manuscripts, documentation, reports, figures, data and third-party code. Third-party materials remain subject to their own terms.

The following files are outside the Apache license grant.

- `research/lp_study.py` contains the liquidity optimizer.
- `liquidity/cpp/pool.hpp` and `liquidity/tests/reference.py` implement the pool rules. Their licensing status requires separate review.

The [Uniswap v3 contracts](https://github.com/Uniswap/v3-core/tree/main/contracts/libraries) retain their own licenses.

## Related projects

- [When is it worth waiting to trade bitcoin?](https://github.com/Celine9700/bitcoin-execution)
- [Option prices and a bitcoin volatility surface](https://github.com/Celine9700/bitcoin-volatility-surface)
- [Why did the simpler crypto portfolio lose less?](https://github.com/Celine9700/crypto-portfolio-rebalancing)

I first built these projects in one repository, then split them. The [original commits](https://github.com/Celine9700/uniswap-liquidity-risk/commits/2d00481f99c488a211806c9c346130e590bdd67a/) keep their dates. The 652 practice commits replay the same files on simulated dates. Each commit message includes the original work dates.

Celine Sana
