# Can a liquidity provider step aside in time?

People who supply tokens to a Uniswap pool earn fees and lose to traders who know the next price. I tested whether a provider could spot the losing stretches and leave for a while.

**No reliable gain.** I locked the code, models and [prediction](prediction.md), then ran one test on 21 days I had kept aside. Ridge regression made $58.43 a day more than staying out, but the 95% interval runs from −$30 to +$185, so the true gain could be zero or negative.

| $1 million position, average per day | Validation, 11 to 24 October | Final test, 20 November to 10 December | Worst test day | Time in pool, test |
|---|---:|---:|---:|---:|
| Always in | −$613.61 | −$428.20 | −$4,269 | 100% |
| Leave when prices are volatile | −$66.28 | −$68.53 | −$855 | 11% |
| Ridge regression | −$21.89 | **+$58.43** | −$129 | 5% |
| Boosted trees | −$0.77 | −$95.57 | −$473 | 11% |
| Always out | $0 | $0 | $0 | 0% |

Each result values the position's trades at the Binance price 12 seconds later, adds fees, and subtracts gas and rebalancing. I chose the settings on the validation days.

- **My prediction missed on the average.** I expected ridge to finish below staying out. It finished above, though not clearly.
- **A few days made the gain.** Ridge made money on 9 of 21 days. Without 4, 5 and 7 December it lost $9.54 a day. The middle day lost $20.65. I looked at this after seeing the result.
- **Staying in had one huge day.** It made $8,125 on 5 December and lost $856 a day over the other 20. Ridge beat it on 16 days, but the interval for that difference includes zero too.

### Checks after the final test

All of these were fixed in the locked [code](study.py) before the final test. Each row changes one thing and shows ridge against staying out.

| Change | Ridge, per day | 95% interval | Without its best day |
|---|---:|---:|---:|
| Decisions take effect 1 block later, not 2 | +$640 | +$7 to +$1,792 | +$215 |
| Decisions take effect 3 blocks later | +$268 | −$31 to +$808 | +$46 |
| Trades valued after 60 seconds | +$48 | −$110 to +$284 | −$47 |
| Trades valued after 300 seconds | +$64 | −$65 to +$234 | −$11 |
| $100,000 position | +$65 | −$3 to +$188 | +$12 |
| $10 million position | −$422 | −$702 to −$180 | −$490 |
| Second pool, USDC/WETH 0.3% | +$1,853 | −$4 to +$5,257 | +$450 |

One of the seven intervals is above zero, and that result leans on a single day. Waiting three blocks did better than waiting two, which a real timing skill shouldn't do. At $10 million the rule clearly lost money. I don't read any row as proof of an edge.

[Final results](reports/holdout.json) · [Checks](reports/secondary.json) · [Validation results](reports/development.json) · [What was locked](reports/frozen.json)

**What I had already seen.** My [order-cost study](https://github.com/Celine9700/bitcoin-execution) covers 1 November to 12 December, so I knew its ETH trading costs for these dates. It says nothing about pool results. The [prediction](prediction.md) lists the rest.

A [separate study](../research/README.md) asks what a provider could have earned with perfect foresight.

## The replay

[pool.hpp](cpp/pool.hpp) is a C++20 version of Uniswap v3's swap arithmetic, with the same 256-bit integers and rounding. I ran 40 days of the USDC/WETH 0.05% pool through it: 279,500 swaps and 5,009 changes in liquidity. Every amount, price and fee matched the blockchain, and so did all 1,518 price ticks at the end. The median swap took 19 µs. [Details](reports/replay-main-dev.json).

The 21 test days matched too: 160,961 swaps in the [main pool](reports/replay-main-holdout.json) and 25,761 in the [second pool](reports/replay-transfer-holdout.json).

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

The final test has been run and the program refuses to run it again. `freeze`, `holdout` and `secondary` in [study.py](study.py) show how it was done.

## Limits

- One position width. No hedge, no borrowing.
- 21 days is a short test, and early December was unusually volatile.
- The position is reset each day at no cost, which favours staying in.
- The position doesn't change what traders do.
- The stress test has one venue. A real fund could sell elsewhere, and a real panic would drain those places too.
