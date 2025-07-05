// Rebuild a Uniswap v3 pool from its events and prove every trade to the last digit.
//
// stdin   pool <fee ppm> <spacing> <sqrt price> <tick> <liquidity>
//         tick <tick> <net> <gross>                      one per initialized tick
//         mint|burn <block> <time> <lower> <upper> <liquidity>
//         swap <block> <time> <amount0> <amount1> <sqrt price> <liquidity> <tick>
// stdout  step <block> <time> <swap number> <zero for one> <price from> <price to> <liquidity> <in> <out> <fee>
//         state / tick lines with the final pool, and a count line
#include "pool.hpp"

#include <chrono>
#include <cstdio>
#include <iostream>
#include <sstream>

using namespace pool;

namespace {

struct Target {
    Signed a0, a1;
    U256 price, liquidity;
    int tick;
};

bool same(const Pool& p, const Swap& s, const Target& t) {
    const Signed in{false, s.in}, out{true, s.out};
    return (s.zero_for_one ? in : out) == t.a0 && (s.zero_for_one ? out : in) == t.a1 && p.sqrt_price == t.price &&
           p.liquidity == t.liquidity && p.tick == t.tick;
