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
}

// The event does not say whether the trader fixed the input, the output or a
// price limit, and each rounds differently. Try them and demand an exact match.
std::optional<Swap> reproduce(Pool& p, const Target& t, std::array<long, 3>& modes) {
    const bool down = !t.a0.negative && (t.a1.negative || t.a1.size.zero()) && t.price <= p.sqrt_price;
    const U256 in = down ? t.a0.size : t.a1.size, out = down ? t.a1.size : t.a0.size;
    const U256 plenty = U256(1) << 160;
    const std::array<std::pair<Mode, U256>, 3> ways{{{Mode::exact_in, in}, {Mode::exact_out, out}, {Mode::to_price, plenty}}};
    const U256 price = p.sqrt_price, liquidity = p.liquidity;
    const int tick = p.tick;
    for (std::size_t i = 0; i < ways.size(); ++i) {
        const auto& [mode, amount] = ways[i];
        try {
            auto s = p.swap(down, mode, amount, mode == Mode::to_price ? std::optional(t.price) : std::nullopt);
            if (same(p, s, t)) {
                ++modes[i];
                return s;
            }
        } catch (const std::exception&) {  // this way of trading was not possible, try the next
        }
        p.sqrt_price = price, p.liquidity = liquidity, p.tick = tick;
    }
    return std::nullopt;
}

template <class T>
T next(std::istringstream& in) {
    T value;
    if (!(in >> value)) throw std::runtime_error("short line");
    return value;
}

}  // namespace

int main() try {
    std::ios::sync_with_stdio(false);
    Pool p;
    long swaps = 0, changes = 0, steps = 0;
    std::array<long, 3> modes{};
    std::vector<double> times;
    std::string line;
    bool ready = false;
    while (std::getline(std::cin, line)) {
        std::istringstream in(line);
        const auto kind = next<std::string>(in);
        const auto text = [&] { return next<std::string>(in); };
        if (kind == "pool") {
            p.fee = next<unsigned>(in);
            p.spacing = next<int>(in);
            p.sqrt_price = parse_u256(text());
            p.tick = next<int>(in);
            p.liquidity = parse_u256(text());
            ready = true;
        } else if (!ready) {
            throw std::runtime_error("the pool line must come first");
        } else if (kind == "tick") {
            const int t = next<int>(in);
            const Signed net = parse_signed(text());
            p.ticks[t] = {net, parse_u256(text())};
        } else if (kind == "mint" || kind == "burn") {
            text(), text();
            const int lower = next<int>(in), upper = next<int>(in);
            p.change(lower, upper, {kind == "burn", parse_u256(text())});
            ++changes;
        } else if (kind == "swap") {
            const auto block = next<long>(in), time = next<long>(in);
            const Target t{parse_signed(text()), parse_signed(text()), parse_u256(text()), parse_u256(text()), next<int>(in)};
            const auto begin = std::chrono::steady_clock::now();
            const auto s = reproduce(p, t, modes);
            times.push_back(std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - begin).count());
            if (!s) throw std::runtime_error("cannot reproduce the swap in block " + std::to_string(block) + ": " + line);
            for (const auto& x : s->steps)
                std::printf("step %ld %ld %ld %d %.17g %.17g %.17g %.17g %.17g %.17g\n", block, time, swaps, s->zero_for_one,
                            x.from.real(), x.to.real(), x.liquidity.real(), x.in.real(), x.out.real(), x.fee.real());
            steps += static_cast<long>(s->steps.size());
            ++swaps;
        } else {
            throw std::runtime_error("unknown line " + kind);
        }
    }
    if (!ready) throw std::runtime_error("no input");
    std::printf("state %s %d %s\n", to_string(p.sqrt_price).c_str(), p.tick, to_string(p.liquidity).c_str());
    for (const auto& [t, x] : p.ticks)
        std::printf("tick %d %s%s %s\n", t, x.net.negative && !x.net.size.zero() ? "-" : "", to_string(x.net.size).c_str(),
                    to_string(x.gross).c_str());
    std::ranges::sort(times);
    const auto at = [&](double q) { return times.empty() ? 0.0 : times[static_cast<std::size_t>(q * double(times.size() - 1))]; };
    std::printf("count %ld %ld %ld %ld %ld %ld %.3f %.3f\n", swaps, changes, steps, modes[0], modes[1], modes[2], at(.5), at(.99));
    if (std::fflush(stdout) != 0) throw std::runtime_error("write error");
} catch (const std::exception& e) {
    std::fflush(stdout);
    std::cerr << "replay: " << e.what() << '\n';
    return 1;
}
