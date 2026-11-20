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

## The replay

[pool.hpp](cpp/pool.hpp) is a C++20 version of Uniswap v3's swap arithmetic, with the same 256-bit integers and rounding. I ran 40 days of the USDC/WETH 0.05% pool through it: 279,500 swaps and 5,009 changes in liquidity. Every amount, price and fee matched the blockchain, and so did all 1,518 price ticks at the end. The median swap took 19 µs. [Details](reports/replay-main-dev.json).

## Mistakes I fixed

A second look at this code found four defects:

| Defect | Fix |
|---|---|
| Empty Ethereum slots made some block times too late, which let a decision see newer prices | Times now run forward from a known lower bound |
| A late trade could put a validation-day price into a training label | A label needs its whole horizon inside the day |
| A protocol fee change applied to the whole block | It now applies from its place inside the block |
| A constant input broke the ridge model | Constant columns contribute nothing |

Each has a test in [tests](tests/test_model.py).

## What if everyone wants their money back?

[stress.py](stress.py) puts an invented fund on top of the real pool. The fund holds $20 million, 10% in cash and the rest in ETH that it can only sell here. Some investors ask to leave, ETH falls, and other providers pull out of the pool. The fund won't sell more than 2% below the outside price.

It can sell everything at once, or in six parts over 50 minutes while arbitrage refills the pool.

| Withdrawn | ETH falls | Pool left | Paid, all at once | Paid, six parts |
|---:|---:|---:|---:|---:|
| 10% | any | any | 100% | 100% |
| 30% | 0% | 100% | 77% | 100% |
| 30% | 10% | 50% | 45% | 86% |
| 30% | 30% | 50% | 64% | 100% |
| 60% | 0% | 100% | 38% | 100% |
| 60% | 10% | 50% | 22% | 43% |
| 60% | 10% | 10% | 19% | 23% |

- Cash covers the 10% case. Beyond that the pool decides.
- Selling in parts always paid at least as much. It works only if someone brings the price back between sales. If arbitrage closes half the gap each time, the 86% above becomes 66%.
- A larger fall isn't always harder. This pool held more liquidity 30% down than 10% down.
- If the fund still pays out at the old, higher price, the people who stay lose about $550,000 in the middle case. That dwarfs the $5,000 to $29,000 cost of selling.

**This is a simulation.** The pool is a copy of the real one at block 25979136 on 15 September 2026. The fund, the shocks and the withdrawals are made up, and nothing here says how likely they are. [All 64 results](reports/stress.json) come from [these settings](stress.json).

## Run it

From this folder, with the packages in [research/requirements.txt](../research/requirements.txt). The tests and the stress run are offline.

~~~powershell
cmake -S . -B build -DCMAKE_CXX_COMPILER=g++ -G Ninja
cmake --build build
python -m pytest -q
python stress.py
~~~

The other results need the pool's history, which comes from public data and isn't in the repository.

~~~powershell
python collect.py main dev
python study.py verify dev
python study.py develop
~~~

`freeze` and `holdout` come next and can't be undone, so I left them out on purpose.

## Limits

- One pool and one position width. No hedge, no borrowing.
- The position doesn't change what traders do.
- The stress test has one venue. A real fund could sell elsewhere, and a real panic would drain those places too.
