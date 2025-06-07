// Uniswap v3 pool: price, liquidity and swaps with the contract's own rounding.
#pragma once
#include "u256.hpp"

#include <map>
#include <optional>
#include <vector>

namespace pool {

constexpr int kMaxTick = 887272;

inline U256 sqrt_price_at(int tick) {
    static constexpr std::array<std::array<u64, 2>, 20> kFactors{{
        {0xfffcb933bd6fad37, 0xaa2d162d1a594001}, {0xfff97272373d4132, 0x59a46990580e213a},
        {0xfff2e50f5f656932, 0xef12357cf3c7fdcc}, {0xffe5caca7e10e4e6, 0x1c3624eaa0941cd0},
        {0xffcb9843d60f6159, 0xc9db58835c926644}, {0xff973b41fa98c081, 0x472e6896dfb254c0},
