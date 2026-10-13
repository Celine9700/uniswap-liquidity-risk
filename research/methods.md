# Measuring the value of a delayed decision

How much improvement over a simple feasible policy survives delayed information, costly action and an operational constraint? The [exploratory results](README.md) apply that question to liquidity provision.

## Liquidity under a participation requirement

[Fan et al.](https://doi.org/10.4230/LIPIcs.AFT.2023.25) already model costly dynamic allocation. [Agarwal and Gobet](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5422975) analyze optimal exit under a stochastic model. [Sadeghi et al.](https://arxiv.org/abs/2609.37963v2) report an active–passive gap across concentrated liquidity pools. [Likassi](https://doi.org/10.2139/ssrn.6748740) studies toxicity features and tail performance at hourly frequency. These precedents make a generic claim about predicting adverse flow insufficient. The candidate contribution is to measure the remaining value of **timing** when an operator owes liquidity, faces inclusion delays and must cover the inventory difference on return.

### Accounting and information

Let $x_i$ equal one if the position is active during block $i$. Let $r_i$ be the signed USD value of a share of that block's swap flows, including fees net of the protocol share, marked 12 seconds after each trade. The position's own liquidity dilutes its share. Let $q_i$ be the ETH quantity corresponding to the range immediately before block $i$, $p_i$ the prior block's available ETH price, and $g_i$ the estimated gas cost at the effective block. With paired exit and return blocks $(j,i)$, the daily score is

$$
R(x)=\sum_i x_i r_i-\sum_{i>0}g_i|x_i-x_{i-1}|-
10^{-4}\sum_{(j,i)}p_i|q_i-q_j|.
