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
        return r;
    }
    constexpr bool zero() const { return std::ranges::all_of(w, [](u64 x) { return x == 0; }); }
    constexpr bool operator==(const Uint&) const = default;
    constexpr std::strong_ordering operator<=>(const Uint& o) const {
        for (std::size_t i = N; i-- > 0;)
            if (w[i] != o.w[i]) return w[i] <=> o.w[i];
        return std::strong_ordering::equal;
    }
    constexpr int bits() const {
        for (std::size_t i = N; i-- > 0;)
            if (w[i]) return static_cast<int>(64 * i) + 64 - __builtin_clzll(w[i]);
        return 0;
    }
    double real() const {
        double r = 0;
        for (std::size_t i = N; i-- > 0;) r = r * 18446744073709551616.0 + static_cast<double>(w[i]);
        return r;
    }
};
using U256 = Uint<4>;
using U512 = Uint<8>;

// Returns the carry out, so callers decide whether an overflow is an error.
template <std::size_t N>
constexpr bool add_to(Uint<N>& a, const Uint<N>& b) {
    u128 carry = 0;
    for (std::size_t i = 0; i < N; ++i) {
        carry += static_cast<u128>(a.w[i]) + b.w[i];
        a.w[i] = static_cast<u64>(carry);
        carry >>= 64;
    }
    return carry != 0;
}

template <std::size_t N>
constexpr bool subtract_from(Uint<N>& a, const Uint<N>& b) {
    u64 borrow = 0;
    for (std::size_t i = 0; i < N; ++i) {
        const u128 d = static_cast<u128>(a.w[i]) - b.w[i] - borrow;
        a.w[i] = static_cast<u64>(d);
        borrow = static_cast<u64>(d >> 64) & 1;
    }
    return borrow != 0;
}

constexpr U256 operator+(U256 a, const U256& b) {
    if (add_to(a, b)) throw std::overflow_error("addition");
    return a;
}
constexpr U256 operator-(U256 a, const U256& b) {
    if (subtract_from(a, b)) throw std::overflow_error("subtraction");
    return a;
}

template <std::size_t N>
constexpr Uint<N> operator<<(const Uint<N>& a, int s) {
    Uint<N> r;
    const std::size_t words = static_cast<std::size_t>(s) / 64;
    const int rest = s % 64;
    for (std::size_t i = N; i-- > words;) {
        r.w[i] = a.w[i - words] << rest;
        if (rest && i > words) r.w[i] |= a.w[i - words - 1] >> (64 - rest);
    }
    return r;
}
template <std::size_t N>
constexpr Uint<N> operator>>(const Uint<N>& a, int s) {
    Uint<N> r;
    const std::size_t words = static_cast<std::size_t>(s) / 64;
    const int rest = s % 64;
    for (std::size_t i = 0; i + words < N; ++i) {
        r.w[i] = a.w[i + words] >> rest;
        if (rest && i + words + 1 < N) r.w[i] |= a.w[i + words + 1] << (64 - rest);
    }
    return r;
}

constexpr U512 multiply(const U256& a, const U256& b) {
    U512 r;
    for (std::size_t i = 0; i < 4; ++i) {
        u64 carry = 0;
        for (std::size_t j = 0; j < 4; ++j) {
            const u128 t = static_cast<u128>(a.w[i]) * b.w[j] + r.w[i + j] + carry;
            r.w[i + j] = static_cast<u64>(t);
            carry = static_cast<u64>(t >> 64);
        }
        r.w[i + 4] = carry;
    }
    return r;
}

struct Division {
    U512 quotient;
    U256 remainder;
};

// Knuth's algorithm D with 32-bit digits, so each partial quotient fits in 64 bits.
inline Division divide(const U512& n, const U256& d) {
    if (d.zero()) throw std::domain_error("division by zero");
    constexpr u64 kBase = u64{1} << 32;
    std::array<u64, 17> u{};  // one spare digit for the normalised numerator
    std::array<u64, 8> v{};
    const int digits = (d.bits() + 31) / 32;
    const int shift = digits * 32 - d.bits();
    const U256 dn = d << shift;
    for (std::size_t i = 0; i < 8; ++i) v[i] = (dn.w[i / 2] >> (32 * (i % 2))) & (kBase - 1);
    const U512 nn = n << shift;
    for (std::size_t i = 0; i < 16; ++i) u[i] = (nn.w[i / 2] >> (32 * (i % 2))) & (kBase - 1);
    u[16] = shift ? n.w[7] >> (64 - shift) : 0;

    Division out;
    const auto m = static_cast<std::size_t>(digits);
    for (std::size_t j = 17 - m; j-- > 0;) {
        const u64 top = u[j + m] * kBase + u[j + m - 1];
        u64 q = top / v[m - 1], r = top % v[m - 1];
        while (q >= kBase || (m > 1 && q * v[m - 2] > r * kBase + u[j + m - 2])) {
            --q;
            r += v[m - 1];
            if (r >= kBase) break;
        }
        u64 carry = 0, borrow = 0;
        for (std::size_t i = 0; i < m; ++i) {
            const u64 p = q * v[i] + carry;
            carry = p >> 32;
            const u64 t = u[i + j] - (p & (kBase - 1)) - borrow;
            u[i + j] = t & (kBase - 1);
            borrow = (t >> 32) & 1;
        }
        const u64 t = u[j + m] - carry - borrow;
        u[j + m] = t & (kBase - 1);
        if ((t >> 32) & 1) {  // the estimate was one too large
            --q;
            u64 c = 0;
            for (std::size_t i = 0; i < m; ++i) {
                c += u[i + j] + v[i];
                u[i + j] = c & (kBase - 1);
                c >>= 32;
            }
            u[j + m] = (u[j + m] + c) & (kBase - 1);
        }
        out.quotient.w[j / 2] |= q << (32 * (j % 2));
    }
    U256 r;
    for (std::size_t i = 0; i < m; ++i) r.w[i / 2] |= u[i] << (32 * (i % 2));
    out.remainder = r >> shift;
    return out;
}

inline U256 narrow(const U512& a) {
    for (std::size_t i = 4; i < 8; ++i)
        if (a.w[i]) throw std::overflow_error("result exceeds 256 bits");
    U256 r;
    std::copy_n(a.w.begin(), 4, r.w.begin());
    return r;
}
inline U512 widen(const U256& a) {
    U512 r;
    std::ranges::copy(a.w, r.w.begin());
    return r;
}
inline U256 mul_div(const U256& a, const U256& b, const U256& d) { return narrow(divide(multiply(a, b), d).quotient); }
inline U256 mul_div_up(const U256& a, const U256& b, const U256& d) {
    const auto x = divide(multiply(a, b), d);
    const U256 q = narrow(x.quotient);
    return x.remainder.zero() ? q : q + U256(1);
}
inline U256 div_down(const U256& a, const U256& d) { return narrow(divide(widen(a), d).quotient); }
inline U256 div_up(const U256& a, const U256& d) { return mul_div_up(a, U256(1), d); }

inline U256 parse_u256(std::string_view s) {
    if (s.empty()) throw std::runtime_error("empty number");
    U256 r;
    for (const char c : s) {
        if (c < '0' || c > '9') throw std::runtime_error("bad number");
        r = narrow(multiply(r, U256(10))) + U256(static_cast<u64>(c - '0'));
    }
    return r;
}
inline std::string to_string(U256 a) {
    std::string s;
    do {
        const auto x = divide(widen(a), U256(10));
        s.push_back(static_cast<char>('0' + x.remainder.w[0]));
        a = narrow(x.quotient);
    } while (!a.zero());
    std::ranges::reverse(s);
    return s;
}

struct Signed {  // sign and magnitude, enough for swap amounts and tick liquidity
    bool negative{};
    U256 size;
    bool operator==(const Signed& o) const { return size == o.size && (negative == o.negative || size.zero()); }
};
inline Signed parse_signed(std::string_view s) {
    const bool negative = s.starts_with('-');
    if (negative) s.remove_prefix(1);
    return {negative, parse_u256(s)};
}
inline Signed operator+(const Signed& a, const Signed& b) {
    if (a.negative == b.negative) return {a.negative, a.size + b.size};
    return a.size >= b.size ? Signed{a.negative, a.size - b.size} : Signed{b.negative, b.size - a.size};
}
inline Signed operator-(const Signed& a) { return {!a.negative, a.size}; }
inline U256 apply(const U256& a, const Signed& d) { return d.negative ? a - d.size : a + d.size; }

}  // namespace pool
