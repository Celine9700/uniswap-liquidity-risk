# Can liquidity providers on Uniswap make money?

People who supply tokens to a Uniswap pool earn fees and lose to traders who know the next price. I looked at one busy pool, 0.05% USDC/WETH on Ethereum, and asked three questions: do the fees cover the losses, can a provider leave in time, and what happens to a fund that has to sell through the pool?

| Study | Main finding | Data or scenario |
|---|---|---|
| [Uniswap fees](#where-the-fees-went-on-uniswap) | Fees fell short of the pool's trading losses on all three days when measured 12 seconds after each swap. | 22,598 swaps on November 14, 17 and 19, 2026 |
| [When to provide liquidity](#can-a-liquidity-provider-leave-in-time) | The best active strategy lost **$0.77 a day** on average. Staying out cost nothing. | 14 days used to tune the rules. The final test is still pending. |
| [Withdrawal stress](#what-if-everyone-wants-their-money-back) | A simulated $20 million fund paid **86%** of withdrawals in six sales, versus **45%** in one sale. | Investors requested 30% of the fund, ETH fell 10% and pool liquidity halved. |

I placed no live orders for any of this.

## Where the fees went on Uniswap

On November 17, 2026, traders paid about $5 for every $10,000 they swapped in Uniswap's 0.05% USDC/WETH pool. Uniswap kept $1.25. That left $3.75 for the people who supplied the tokens.

For each swap, I used the Binance price 12 seconds after its Ethereum block to compare what the pool gave up with what it received. For every $10,000 traded that day, the pool gave up about $7.45 more than it got back before fees. That left a loss of $3.70 after fees.

I [checked 22,598 swaps](fees/README.md) across three days. The pool also lost money by that measure on November 14 and 19. Those [figures](fees/results.json) cover the whole pool. An individual provider's return depends on the price range they chose and what they paid in gas.

## Can a liquidity provider leave in time?

If the pool loses money in some stretches, a provider could try to step out before they start. I tested that with a simulated $1 million position in the same pool, covering prices 5% either side of the day's opening price.

First I needed a copy of the pool I could trust. I rewrote Uniswap's arithmetic in [C++](liquidity/cpp/pool.hpp) and replayed 279,500 swaps over 40 days. Every amount matched the blockchain exactly.

Then I compared rules for when to leave. A rule sees only what was known four seconds after a block, its decision takes effect two blocks later, and it pays gas and rebalancing costs for each move.

| October 11 to 24, 2026 | Average per day | Time in the pool |
|---|---:|---:|
| Always in | −$613.61 | 100% |
| Leave when prices are volatile | −$66.28 | 49% |
| Ridge regression | −$21.89 | 19% |
| Boosted trees | −$0.77 | 13% |
| Always out | $0 | 0% |

**The rules lost less mostly because they stayed away more.** None of them beat never joining. I also used these two weeks to pick the settings, so they flatter the rules if anything. The [final test](liquidity/README.md) covers November 20 to December 10, and I haven't opened it.

What if the provider has promised to stay? I worked out the best anyone could do while remaining in the pool for at least 80% of the day, [knowing every future trade](research/README.md#could-a-better-forecast-have-reached-break-even). On September 25, even that perfect trader would have lost at least $14.42.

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
- **An old price is the expensive mistake.** If the fund pays people at the price from before the fall, those who stay end up about $550,000 worse off in the middle case.

The shocks are made up, and nothing here says how likely they are. All [64 results](liquidity/reports/stress.json) and the [settings](liquidity/stress.json) are in the repository.

## Mistakes I fixed

On a second look I found four defects in this code, including block times that let a decision see prices from slightly in the future. [Each one](liquidity/README.md#mistakes-i-fixed) now has a test.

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

## Related projects

- [When is it worth waiting to trade bitcoin?](https://github.com/Celine9700/bitcoin-execution)
- [Option prices and a bitcoin volatility surface](https://github.com/Celine9700/bitcoin-volatility-surface)
- [Why did the simpler crypto portfolio lose less?](https://github.com/Celine9700/crypto-portfolio-rebalancing)

[The paper](https://github.com/Celine9700/bitcoin-execution/blob/main/paper/paper.pdf) covers this work and the bitcoin execution studies.

I first built these in one repository, then split them. The commits here keep their original dates, so a few messages mention work that now lives in another project.

Celine Sana
