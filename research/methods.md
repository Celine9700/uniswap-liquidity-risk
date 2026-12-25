# Measuring the value of a delayed decision

How much improvement over a simple feasible policy survives delayed information, costly action and an operational constraint? The [exploratory results](README.md) apply that question to liquidity provision.

## Liquidity under a participation requirement

[Fan et al.](https://doi.org/10.4230/LIPIcs.AFT.2023.25) already model costly dynamic allocation. [Agarwal and Gobet](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5422975) analyze optimal exit under a stochastic model. [Sadeghi et al.](https://arxiv.org/abs/2609.37963v2) report an active–passive gap across concentrated liquidity pools. [Likassi](https://doi.org/10.2139/ssrn.6748740) studies toxicity features and tail performance at hourly frequency. These precedents make a generic claim about predicting adverse flow insufficient. The candidate contribution is to measure the remaining value of **timing** when an operator owes liquidity, faces inclusion delays and must cover the inventory difference on return.

### Accounting and information

Let $x_i$ equal one if the position is active during block $i$. Let $r_i$ be the signed USD value of a share of that block's swap flows, including fees net of the protocol share, marked 12 seconds after each trade. The position's own liquidity dilutes its share. Let $q_i$ be the ETH quantity corresponding to the range immediately before block $i$, $p_i$ the prior block's available ETH price, and $g_i$ the estimated gas cost at the effective block. With paired exit and return blocks $(j,i)$, the daily score is

$$
R(x)=\sum_i x_i r_i-\sum_{i>0}g_i|x_i-x_{i-1}|-
10^{-4}\sum_{(j,i)}p_i|q_i-q_j|.
$$

A terminal exit has no re-entry charge. Each new day resets the position, so cross-day financing and re-entry costs are absent. This flow score differs from terminal wealth and from the continuous-time loss-versus-rebalancing benchmark in [Milionis et al.](https://arxiv.org/abs/2208.06046v6). A serious capital-allocation study would reconcile token balances, external hedges, fees, hedge slippage, funding and liquidation cash flows against an explicit alternative portfolio.

At block $t$ a ridge model predicts the sum over $t+2,\ldots,t+26$. The fixed penalty is 0.01. Training uses only complete labels whose last mark is strictly before the UTC day boundary. The model sees exchange bars ending by the estimated block time plus four seconds, gas, price discrepancies, volume and fully matured historical markouts. The clock propagates forward conservatively across blocks without events. The ledger charges actual simulated switching costs when the decision takes effect. The unrestricted signal compares the forecast with positive and negative **current** gas. Inside that band it retains its prior target.

### A causal service constraint

For an illustrative minimum $u=0.8$, require $\sum_{i=0}^{k-1}x_i\ge uk$ for every prefix of length $k$. The controller tracks $C_k=5\sum_{i<k}x_i-4k$. Active blocks add one credit. Inactive blocks consume four. Two opening blocks are already committed. A 25-block pause requires 100 credits before the first inactive block and at least one active block since the previous pause.

**Feasibility.** By induction, credit cannot become negative. Each pause starts with enough credit for its entire duration, while all remaining blocks add credit. Day-end truncation preserves the prefix property. This construction needs no advance knowledge of the day's block count. The calendar pauses whenever eligible. The forecast policy additionally requires a predicted loss exceeding twice currently estimated gas. Its decision threshold omits future inventory cost, which is charged in evaluation.

Active here means the position is posted. The range can move out of the money. A real liquidity commitment should measure in-range depth and executable size at specified distances from the reference price. The 80% example was added after viewing the initial replay. It is a hypothesis generator.

### Hindsight bounds

For zero-based blocks, $B_i$ is the best accumulated score through block $i-1$ ending active. Before the delay $d$, set $B_i=\sum_{k<i}r_k$. For $i\ge d$ an exit banks $E_i=B_i-g_i$. An active state during block $i$ can continue or return from an earlier exit. Thus

$$
B_{i+1}=r_i+\max\left(B_i,\ \max_{d\le j<i}\{E_j-g_i-10^{-4}p_i|q_i-q_j|\}\right).
$$

The final value is $\max(B_n,\max_{d\le j<n} E_j)$. The empty maximum is $-\infty$. Every feasible path ending active has one of these predecessors. Conversely each predecessor constructs a valid path. This proves exactness under the stated reset, cost and delay conventions, in $O(n^2)$ time and $O(n)$ space. The [tests](tests/test_lp_study.py) compare the reconstructed path against exhaustive enumeration on short streams.

This is a perfect-information relaxation in the sense of [Brown, Smith and Sun](https://doi.org/10.1287/opre.1090.0796). The unrestricted oracle also relaxes the participation requirement. Its distance from ridge includes unpredictable future variation and, for quota policies, the cost of the relaxed constraint. The always-out policy begins in a different state.

### Pricing the cost of the commitment

We also bound the best hindsight path that meets the 80% requirement. This bound allows arbitrary pause lengths, making it valid for any qualifying 25-block rule. Let $A_k(x)=\sum_{i<k}x_i$ and $h_k=\lceil 4k/5\rceil$. For *any* nonnegative prices $\lambda_k$, the following inequality holds for every feasible path $y$.

$$
R(y)\le \max_x\left\{R(x)+\sum_{k=1}^n\lambda_k[A_k(x)-h_k]\right\}=U(\lambda).
$$

The slack term for $y$ is nonnegative. The maximum considers every possible path with the original opening delay, including $y$. To compute it, add the suffix sum $\sum_{k>i}\lambda_k$ to each active reward and subtract $\sum_k\lambda_k h_k$ from the dynamic program's value. The gas and inventory charges stay unchanged.

The [implementation](lp_study.py) uses column generation. Start with the always-active path. At each iteration, solve a small linear program over probabilities on paths already found, maximizing expected reward subject to $\mathbb{E} A_k\ge h_k$. Take its nonnegative dual prices and solve the unrestricted dynamic program with the adjusted rewards. Insert that path and keep the smallest upper bound, stopping at a mixture gap below $10^{-6}$ USD, a repeated path or 32 rounds. The bound remains valid if stopped early. The restricted mixture can combine paths that fail different prefixes, so its objective alone does not certify the best single path.

For a **lower bound on constrained hindsight**, shorten each absence from the start until cumulative inactive blocks at its end $k$ are at most $\lfloor k/5\rfloor$. This suffices because the end of an absence has the least participation credit. Recompute gas and inventory on the resulting single path and retain the best. It can see the future. The [enumeration tests](tests/test_participation.py) check both bounds against every possible schedule on short paths. Neither bound is an estimate of expected future earnings.

## What would warrant a submission?

1. **Choose one main claim before accessing new data.** Test whether a delayed controller improves net marked flow over an exposure- and turnover-matched schedule subject to executable depth.
2. **Lock a fresh sample.** Exclude all pilot, development and inspected dates and any overlapping evaluations. Fix the universe, outages, denominator, minimum useful effect, exact fees, terminal policy and number of trials. Estimate required calendar days from development-day variability and dependence, then fix the horizon. Fix the protocol version too.
3. **Identify mechanisms.** Match switch count and active depth with training-calibrated randomized schedules, simulate failed inclusion, charge cross-day costs and replay a second fee tier.
4. **Quantify uncertainty at the correct level.** Pair by day. Resample contiguous days jointly across policies, recomputing tail statistics within each draw. Report sensitivity to block length, simultaneous intervals for secondary comparisons and all excluded days.
5. **Falsify the proposed contribution.** If a schedule with the same participation and turnover closes the LP gap, attribute the improvement to lower exposure or fewer actions. Publishable novelty would require a broader prior-art search, a tight and useful bound or a generalizable empirical mechanism, and independent replication. The pilot establishes none of these on its own.
