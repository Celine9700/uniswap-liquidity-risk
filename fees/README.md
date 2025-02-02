# Do Uniswap liquidity providers lose to better-informed traders?

Every swap in the Ethereum USDC/WETH 0.05% pool is valued at the Binance ETHUSDC price 0, 12, 60 and 300 seconds after its block. If the pool's side of the trade is worth less than what it gave up, the provider lost on that trade.

Run with Python 3.11 or newer. It uses the standard library and public read-only data, and takes roughly 15 seconds a day or longer when the free Ethereum endpoint limits requests.

~~~powershell
python -B lp_markout.py 2026-11-14 2026-11-17 2026-11-19
~~~

Output goes to [results.json](results.json). Figures are basis points of traded value. One basis point is 0.01%.

- `fee_bp` is the pool's fee. `protocol_cut_bp` is the part Uniswap keeps, read from the pool contract at the start of each day.
- `lp_result_after_fees_bp` is the providers' result by horizon, after receiving their share of the fee. Negative means a loss.
- `median_abs_pool_vs_binance_bp` is a sanity check. It should stay below the 5 bp fee, because a larger gap invites arbitrage.

## Limits

- Three chosen days describe those days only. There is no significance test.
- This is the whole pool's trading result. One provider's result depends on its price range, and gas costs are not included.
- Block timestamps are 12 seconds apart, so the "0 second" price can differ from the price when the trader decided.
- Trades within five minutes of midnight are dropped because the later price falls in the next file.
- Small trades are weighted by value, so a few large trades can dominate.
