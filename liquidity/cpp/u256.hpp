// The small part of 256-bit unsigned arithmetic that Uniswap v3 needs.
#pragma once
#include <algorithm>
#include <array>
#include <compare>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <string_view>

namespace pool {

using u64 = std::uint64_t;
__extension__ typedef unsigned __int128 u128;

template <std::size_t N>
struct Uint {
    std::array<u64, N> w{};  // least significant word first

    constexpr Uint() = default;
    constexpr Uint(u64 v) { w[0] = v; }
    static constexpr Uint from(u64 high, u64 low) {
        Uint r;
        r.w[0] = low, r.w[1] = high;
