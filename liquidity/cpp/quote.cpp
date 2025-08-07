// Ask "what if" of a stored Uniswap v3 pool, one command per line, one answer per line. The pool remembers each step.
//   pool <fee ppm> <spacing> <sqrt price> <tick> <liquidity>
//   tick <tick> <net> <gross>
//   depth <ppm>                     keep this share of the liquidity at every price
//   move <sqrt price>               trade until the pool reaches this price
//   undo                            take back the latest trade
