// Ask "what if" of a stored Uniswap v3 pool, one command per line, one answer per line. The pool remembers each step.
//   pool <fee ppm> <spacing> <sqrt price> <tick> <liquidity>
//   tick <tick> <net> <gross>
//   depth <ppm>                     keep this share of the liquidity at every price
//   move <sqrt price>               trade until the pool reaches this price
//   undo                            take back the latest trade
//   in|out <0|1> <amount> <limit>   fix what is paid in (fee included) or taken out. 1 pays token0. Stops at the limit price
// Answers: ok, "error <reason>", or <paid in> <taken out> <sqrt price> <ticks crossed or word edges passed>
#include "pool.hpp"

#include <iostream>
#include <sstream>
#include <utility>

using namespace pool;

namespace {

// Scale the running liquidity at each tick, then take differences. Rounding can then never leave a negative amount.
void keep_depth(Pool& p, unsigned long ppm) {
    if (ppm > 1'000'000) throw std::invalid_argument("depth is a share of one million");
    U256 whole, kept;
    std::map<int, Tick> ticks;
    p.liquidity = U256{};
    for (const auto& [t, x] : p.ticks) {
        whole = apply(whole, x.net);
        const U256 now = mul_div(whole, U256(ppm), U256(1'000'000));
        const Signed net = now < kept ? Signed{true, kept - now} : Signed{false, now - kept};
        if (!net.size.zero()) ticks[t] = {net, net.size};  // gross is not needed to trade
        kept = now;
        if (t <= p.tick) p.liquidity = kept;
    }
    p.ticks = std::move(ticks);
}

std::string word(std::istringstream& in) {
    std::string s;
    if (!(in >> s)) throw std::invalid_argument("short line");
    return s;
}

}  // namespace

int main() {
    Pool p, before;
    std::string line;
    while (std::getline(std::cin, line)) {
        try {
            std::istringstream in(line);
            const std::string kind = word(in);
            const auto trade = [&](bool down, Mode mode, const U256& amount, const U256& limit) {
                if (p.fee == 0) throw std::invalid_argument("the pool line must come first");
                if (down ? limit > p.sqrt_price : limit < p.sqrt_price) {  // already past it: nothing trades
                    std::cout << "0 0 " << to_string(p.sqrt_price) << " 0" << std::endl;
                    return;
                }
                Pool next = p;  // a trade that fails must leave the pool as it was
                const Swap s = next.swap(down, mode, amount, limit);
                before = std::exchange(p, std::move(next));
                std::cout << to_string(s.in) << ' ' << to_string(s.out) << ' ' << to_string(p.sqrt_price) << ' '
                          << (s.steps.empty() ? 0 : s.steps.size() - 1) << std::endl;
            };
            if (kind == "pool") {
                p = Pool{};
                p.fee = static_cast<unsigned>(std::stoul(word(in)));
                p.spacing = std::stoi(word(in));
                p.sqrt_price = parse_u256(word(in));
                p.tick = std::stoi(word(in));
                p.liquidity = parse_u256(word(in));
            } else if (kind == "tick") {
                const int t = std::stoi(word(in));
                const Signed net = parse_signed(word(in));
                p.ticks[t] = {net, parse_u256(word(in))};
                continue;  // no answer, there are many
            } else if (kind == "depth") {
                keep_depth(p, std::stoul(word(in)));
            } else if (kind == "undo") {
                p = before;
            } else if (kind == "move") {
                const U256 to = parse_u256(word(in));
                trade(to < p.sqrt_price, Mode::to_price, U256(1) << 160, to);
                continue;
            } else if (kind == "in" || kind == "out") {
                const std::string side = word(in);
                if (side != "0" && side != "1") throw std::invalid_argument("side is 0 or 1");
                const U256 amount = parse_u256(word(in));
                trade(side == "1", kind == "in" ? Mode::exact_in : Mode::exact_out, amount, parse_u256(word(in)));
                continue;
            } else {
                throw std::invalid_argument("unknown command " + kind);
            }
            std::cout << "ok" << std::endl;
        } catch (const std::exception& e) {
            std::cout << "error " << e.what() << std::endl;
        }
    }
}
