# Do Uniswap liquidity providers lose to better-informed traders?

Every swap in the Ethereum USDC/WETH 0.05% pool is valued at the Binance ETHUSDC price 0, 12, 60 and 300 seconds after its block. If the pool's side of the trade is worth less than what it gave up, the provider lost on that trade.

Run with Python 3.11 or newer. It uses the standard library and public read-only data, and takes roughly 15 seconds a day or longer when the free Ethereum endpoint limits requests.

~~~powershell
python -B lp_markout.py 2026-11-14 2026-11-17 2026-11-19
~~~

Output goes to [results.json](results.json). Figures are basis points of traded value. One basis point is 0.01%.

- `fee_bp` is the pool's fee. `protocol_cut_bp` is the part Uniswap keeps, read from the pool contract at the start of each day.
