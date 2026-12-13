"""
GF(2^m) golden model for binary-field ECC (NIST B-233 / K-233).

Field: GF(2^233) with polynomial basis, f(x) = x^233 + x^74 + 1.
Elements are Python ints; bit i is the coefficient of x^i.

Every operation is counted in OPS so that higher layers can report
how many field operations each point operation / scalar multiplication
needs. These counts drive the HW/SW partitioning analysis.
"""
from collections import Counter

M = 233
K = 74                                  # middle term of the trinomial
F = (1 << M) | (1 << K) | 1             # reduction polynomial
MASK = (1 << M) - 1

OPS = Counter()                         # field operation counter


def reset_ops():
    OPS.clear()


def add(a, b):
    OPS["add"] += 1
    return a ^ b


def reduce(c):
    """Reduce a polynomial of degree <= 2m-2 modulo f (trinomial fast path)."""
    while c >> M:
        hi = c >> M
        c = (c & MASK) ^ hi ^ (hi << K)
    return c


def _clmul(a, b):
    """Carry-less (polynomial) product, no reduction."""
    r = 0
    while b:
        if b & 1:
            r ^= a
        a <<= 1
        b >>= 1
    return r


def mul(a, b):
    OPS["mul"] += 1
    return reduce(_clmul(a, b))


def mul_msb_first(a, b):
    """Bit-serial MSB-first multiplier with interleaved reduction.
    This is the exact algorithm a d=1 bit-serial hardware multiplier runs
    (m iterations, one shift + conditional add + reduction each).
    Returns the same value as mul(); kept as a reference for the RTL."""
    r = 0
    for i in range(M - 1, -1, -1):
        r <<= 1
        if r >> M:
            r ^= F
        if (b >> i) & 1:
            r ^= a
    return r


def mul_digit_serial(a, b, d):
    """Digit-serial MSB-first multiplier, digit size d (ceil(m/d) iterations).
    Reference model for a digit-serial hardware multiplier."""
    n = -(-M // d)
    r = 0
    for j in range(n - 1, -1, -1):
        digit = (b >> (j * d)) & ((1 << d) - 1)
        r = reduce((r << d) ^ _clmul(a, digit))
    return r


def sqr(a):
    OPS["sqr"] += 1
    # squaring in GF(2)[x] = spread bits, then reduce
    r = 0
    i = 0
    while a:
        if a & 1:
            r |= 1 << (2 * i)
        a >>= 1
        i += 1
    return reduce(r)


def sqr_n(a, n):
    for _ in range(n):
        a = sqr(a)
    return a


# Addition chain for m-1 = 232: 1,2,3,6,7,14,28,29,58,116,232
# Each step (i, j): beta_{i+j} = beta_i^(2^j) * beta_j with beta_k = a^(2^k - 1)
_ITOH_TSUJII_CHAIN = [(1, 1), (2, 1), (3, 3), (6, 1), (7, 7),
                      (14, 14), (28, 1), (29, 29), (58, 58), (116, 116)]


def inv(a):
    """Itoh-Tsujii inversion: a^-1 = (a^(2^(m-1) - 1))^2.
    Cost for m=233: 10 multiplications + 232 squarings."""
    if a == 0:
        raise ZeroDivisionError("inverse of 0 in GF(2^m)")
    beta = {1: a}
    for i, j in _ITOH_TSUJII_CHAIN:
        beta[i + j] = mul(sqr_n(beta[i], j), beta[j])
    return sqr(beta[M - 1])


def inv_eea(a):
    """Binary extended Euclidean inversion (independent reference; not counted)."""
    if a == 0:
        raise ZeroDivisionError("inverse of 0 in GF(2^m)")
    u, v, g1, g2 = a, F, 1, 0
    while u != 1:
        j = u.bit_length() - v.bit_length()
        if j < 0:
            u, v, g1, g2 = v, u, g2, g1
            j = -j
        u ^= v << j
        g1 ^= g2 << j
    return reduce(g1)


def div(a, b):
    return mul(a, inv(b))
