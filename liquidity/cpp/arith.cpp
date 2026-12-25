// Exposes the integer routines so that Python's own big integers can check them.
#include "pool.hpp"

#include <iostream>

int main() {
    using namespace pool;
    std::string op, a, b, c;
    while (std::cin >> op >> a >> b >> c) {
        try {
            if (op == "down") std::cout << to_string(mul_div(parse_u256(a), parse_u256(b), parse_u256(c))) << '\n';
            else if (op == "up") std::cout << to_string(mul_div_up(parse_u256(a), parse_u256(b), parse_u256(c))) << '\n';
            else if (op == "price") std::cout << to_string(sqrt_price_at(std::stoi(a))) << '\n';
            else if (op == "tick") std::cout << tick_at(parse_u256(a)) << '\n';
            else return 1;
        } catch (const std::overflow_error&) {
            std::cout << "overflow\n";
        } catch (const std::domain_error&) {
            std::cout << "zero\n";
        }
    }
}
