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
        {0xff2ea16466c96a38, 0x43ec78b326b52861}, {0xfe5dee046a99a2a8, 0x11c461f1969c3053},
        {0xfcbe86c7900a88ae, 0xdcffc83b479aa3a4}, {0xf987a7253ac41317, 0x6f2b074cf7815e54},
        {0xf3392b0822b70005, 0x940c7a398e4b70f3}, {0xe7159475a2c29b74, 0x43b29c7fa6e889d9},
        {0xd097f3bdfd2022b8, 0x845ad8f792aa5825}, {0xa9f746462d870fdf, 0x8a65dc1f90e061e5},
        {0x70d869a156d2a1b8, 0x90bb3df62baf32f7}, {0x31be135f97d08fd9, 0x81231505542fcfa6},
        {0x09aa508b5b7a84e1, 0xc677de54f3e99bc9}, {0x005d6af8dedb8119, 0x6699c329225ee604},
        {0x00002216e584f5fa, 0x1ea926041bedfe98}, {0x00000000048a1703, 0x91f7dc42444e8fa2}}};
    const unsigned size = static_cast<unsigned>(tick < 0 ? -tick : tick);
    if (size > kMaxTick) throw std::out_of_range("tick");
    U256 ratio = U256(1) << 128;
    for (std::size_t i = 0; i < kFactors.size(); ++i)
        if (size >> i & 1) ratio = narrow(multiply(ratio, U256::from(kFactors[i][0], kFactors[i][1])) >> 128);
    if (tick > 0) {
        U256 all;
        all.w.fill(~u64{0});
        ratio = div_down(all, ratio);
    }
    const U256 down = ratio >> 32;
    return (down << 32) == ratio ? down : down + U256(1);
}

inline int tick_at(const U256& sqrt_price) {  // greatest tick whose price is not above this one
    int low = -kMaxTick, high = kMaxTick;
    while (low < high) {
        const int middle = low + (high - low + 1) / 2;
        if (sqrt_price_at(middle) <= sqrt_price) low = middle;
        else high = middle - 1;
    }
    return low;
}

// Token amounts between two prices for liquidity l. The pool always rounds in its own favour.
inline U256 amount0(U256 a, U256 b, const U256& l, bool up) {
    if (a > b) std::swap(a, b);
    const U256 n = l << 96;
    return up ? div_up(mul_div_up(n, b - a, b), a) : div_down(mul_div(n, b - a, b), a);
}
inline U256 amount1(U256 a, U256 b, const U256& l, bool up) {
    if (a > b) std::swap(a, b);
    const U256 q96 = U256(1) << 96;
    return up ? mul_div_up(l, b - a, q96) : mul_div(l, b - a, q96);
}

inline U256 price_after_token0(const U256& p, const U256& l, const U256& amount, bool add) {
    if (amount.zero()) return p;
    const U256 n = l << 96;
    const U512 product = multiply(amount, p);
    const bool fits = std::ranges::all_of(product.w.begin() + 4, product.w.end(), [](u64 x) { return x == 0; });
    if (add) {
        if (fits) {
            U256 d = n;
            if (!add_to(d, narrow(product))) return mul_div_up(n, p, d);
        }
        return div_up(n, div_down(n, p) + amount);
    }
    return mul_div_up(n, p, n - narrow(product));  // throws when the pool cannot pay that much
}
inline U256 price_after_token1(const U256& p, const U256& l, const U256& amount, bool add) {
    const U256 q96 = U256(1) << 96;
    return add ? p + mul_div(amount, q96, l) : p - mul_div_up(amount, q96, l);
}

struct Step {
    U256 from, to, liquidity, in, out, fee;
};

struct Tick {
    Signed net;
    U256 gross;
};

enum class Mode { exact_in, exact_out, to_price };

struct Swap {
    bool zero_for_one{};
    U256 in, out;  // `in` includes the fee
    std::vector<Step> steps;
};

struct Pool {
    U256 sqrt_price;
    int tick{};
    U256 liquidity;
    std::map<int, Tick> ticks;
    unsigned fee{};
    int spacing{};

    void change(int lower, int upper, const Signed& delta) {
        const auto edge = [&](int t, const Signed& net) {
            if (t % spacing) throw std::runtime_error("tick is not on the grid");
            Tick& x = ticks[t];
            x.gross = apply(x.gross, delta);
            x.net = x.net + net;
            if (x.gross.zero()) ticks.erase(t);
        };
        if (delta.size.zero()) return;
        edge(lower, delta);
        edge(upper, -delta);
        if (lower <= tick && tick < upper) liquidity = apply(liquidity, delta);
    }

    // The contract looks for the next tick inside one 256-tick word and otherwise
    // stops at the word's edge. Those extra stops round, so they must be copied.
    std::pair<int, bool> next_tick(bool down) const {
        const int at = floor_div(tick, spacing);
        if (down) {
            const int edge = floor_div(at, 256) * 256;
            auto it = ticks.upper_bound(at * spacing);
            if (it != ticks.begin() && std::prev(it)->first >= edge * spacing) return {std::prev(it)->first, true};
            return {edge * spacing, false};
        }
        const int edge = floor_div(at + 1, 256) * 256 + 255;
        const auto it = ticks.lower_bound((at + 1) * spacing);
        if (it != ticks.end() && it->first <= edge * spacing) return {it->first, true};
        return {edge * spacing, false};
    }

    Swap swap(bool zero_for_one, Mode mode, U256 left, const std::optional<U256>& limit) {
        Swap result{zero_for_one, {}, {}, {}};
        const bool by_input = mode != Mode::exact_out;
        while (!left.zero() && !(limit && sqrt_price == *limit)) {
            if (result.steps.size() > 100'000) throw std::runtime_error("the swap does not end");
            auto [next, initialized] = next_tick(zero_for_one);
            next = std::clamp(next, -kMaxTick, kMaxTick);
            const U256 next_price = sqrt_price_at(next);
            U256 target = next_price;
            if (limit && (zero_for_one ? target < *limit : target > *limit)) target = *limit;

            Step s = step(target, left, zero_for_one, by_input);
            const U256 used = by_input ? s.in + s.fee : s.out;
            left = left - used;
            result.in = result.in + s.in + s.fee;
            result.out = result.out + s.out;
            result.steps.push_back(s);
            sqrt_price = s.to;
            if (sqrt_price == next_price) {
                if (initialized) {
                    const Signed net = ticks.at(next).net;
                    liquidity = apply(liquidity, zero_for_one ? -net : net);
                }
                tick = zero_for_one ? next - 1 : next;
                if (next == (zero_for_one ? -kMaxTick : kMaxTick)) throw std::runtime_error("ran out of pool");
            } else if (s.to != s.from) {
                tick = tick_at(sqrt_price);
            }
        }
        return result;
    }

private:
    static int floor_div(int a, int b) { return a / b - (a % b < 0); }

    Step step(const U256& target, const U256& left, bool down, bool by_input) const {
        constexpr u64 kMillion = 1'000'000;
        const U256 &p = sqrt_price, &l = liquidity;
        const auto input = [&](const U256& to) { return down ? amount0(to, p, l, true) : amount1(p, to, l, true); };
        const auto output = [&](const U256& to) { return down ? amount1(to, p, l, false) : amount0(p, to, l, false); };
        Step s{p, target, l, {}, {}, {}};
        if (by_input) {
            const U256 net = mul_div(left, U256(kMillion - fee), U256(kMillion));
            s.in = input(target);
            if (net < s.in) s.to = down ? price_after_token0(p, l, net, true) : price_after_token1(p, l, net, true);
        } else {
            s.out = output(target);
            if (left < s.out) s.to = down ? price_after_token1(p, l, left, false) : price_after_token0(p, l, left, false);
        }
        const bool reached = s.to == target;
        if (!(reached && by_input)) s.in = input(s.to);
        if (!(reached && !by_input)) s.out = output(s.to);
        if (!by_input && s.out > left) s.out = left;
        s.fee = by_input && !reached ? left - s.in : mul_div_up(s.in, U256(fee), U256(kMillion - fee));
        return s;
    }
};

}  // namespace pool
