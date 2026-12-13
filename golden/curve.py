"""
Binary elliptic curve golden model: y^2 + xy = x^3 + a*x^2 + b over GF(2^233).

Three scalar-multiplication algorithms, matching the architecture ladder:
  * scalar_mult_affine     - textbook double-and-add in affine coordinates
                             (independent reference, NOT constant-time)
  * scalar_mult_ld         - double-and-add in Lopez-Dahab projective
                             coordinates with mixed addition (NOT constant-time)
  * scalar_mult_ladder     - Lopez-Dahab Montgomery ladder, x-only, fixed
                             number of iterations, branch-free cswap
                             (the constant-time, SPA-resistant baseline)
"""
from dataclasses import dataclass
import gf2m as F

INF = None  # point at infinity (affine)


@dataclass(frozen=True)
class Curve:
    name: str
    a: int
    b: int
    gx: int
    gy: int
    n: int
    h: int


B233 = Curve(
    name="B-233 (sect233r1)", a=1,
    b=0x066647EDE6C332C7F8C0923BB58213B333B20E9CE4281FE115F7D8F90AD,
    gx=0x0FAC9DFCBAC8313BB2139F1BB755FEF65BC391F8B36F8F8EB7371FD558B,
    gy=0x1006A08A41903350678E58528BEBF8A0BEFF867A7CA36716F7E01F81052,
    n=0x1000000000000000000000000000013E974E72F8A6922031D2603CFE0D7,
    h=2)

K233 = Curve(
    name="K-233 (sect233k1)", a=0, b=1,
    gx=0x17232BA853A7E731AF129F22FF4149563A419C26BF50A4C9D6EEFAD6126,
    gy=0x1DB537DECE819B7F70F555A67C427A8CD9BF18AEB9B56E0C11056FAE6A3,
    n=0x8000000000000000000000000000069D5BB915BCD46EFB1AD5F173ABDF,
    h=4)

CURVES = {"B233": B233, "K233": K233}


# ---------------------------------------------------------------- affine
def on_curve(C, P):
    if P is INF:
        return True
    x, y = P
    lhs = F.add(F.sqr(y), F.mul(x, y))
    x2 = F.sqr(x)
    rhs = F.add(F.add(F.mul(x2, x), F.mul(C.a, x2)), C.b)
    return lhs == rhs


def neg(P):
    if P is INF:
        return INF
    x, y = P
    return (x, x ^ y)


def add_affine(C, P, Q):
    if P is INF:
        return Q
    if Q is INF:
        return P
    x1, y1 = P
    x2, y2 = Q
    if x1 == x2:
        if y1 == y2 and x1 != 0:
            return double_affine(C, P)
        return INF                      # Q = -P (or doubling a 2-torsion point)
    lam = F.div(F.add(y1, y2), F.add(x1, x2))
    x3 = F.add(F.add(F.add(F.add(F.sqr(lam), lam), x1), x2), C.a)
    y3 = F.add(F.add(F.mul(lam, F.add(x1, x3)), x3), y1)
    return (x3, y3)


def double_affine(C, P):
    if P is INF:
        return INF
    x1, y1 = P
    if x1 == 0:
        return INF
    lam = F.add(x1, F.div(y1, x1))
    x3 = F.add(F.add(F.sqr(lam), lam), C.a)
    y3 = F.add(F.sqr(x1), F.mul(F.add(lam, 1), x3))
    return (x3, y3)


def scalar_mult_affine(C, k, P):
    R = INF
    for i in range(k.bit_length() - 1, -1, -1):
        R = double_affine(C, R)
        if (k >> i) & 1:
            R = add_affine(C, R, P)
    return R


# ------------------------------------------------- Lopez-Dahab projective
# (X:Y:Z) represents affine (X/Z, Y/Z^2); infinity is (1:0:0).
LD_INF = (1, 0, 0)


def ld_to_affine(P):
    X, Y, Z = P
    if Z == 0:
        return INF
    zi = F.inv(Z)
    return (F.mul(X, zi), F.mul(Y, F.sqr(zi)))


def ld_double(C, P):
    X1, Y1, Z1 = P
    if Z1 == 0 or X1 == 0:
        return LD_INF
    X1s = F.sqr(X1)
    Z1s = F.sqr(Z1)
    Z3 = F.mul(X1s, Z1s)
    bZ4 = F.mul(C.b, F.sqr(Z1s))
    X3 = F.add(F.sqr(X1s), bZ4)
    t = F.add(F.sqr(Y1), bZ4)
    if C.a:
        t = F.add(t, Z3)
    Y3 = F.add(F.mul(bZ4, Z3), F.mul(X3, t))
    return (X3, Y3, Z3)


def ld_add_mixed(C, P, Q):
    """P in LD projective, Q affine (Hankerson-Menezes-Vanstone Alg. 3.25)."""
    if Q is INF:
        return P
    X1, Y1, Z1 = P
    x2, y2 = Q
    if Z1 == 0:
        return (x2, y2, 1)
    T1 = F.mul(Z1, x2)
    T2 = F.sqr(Z1)
    X3 = F.add(X1, T1)
    T1 = F.mul(Z1, X3)
    T3 = F.mul(T2, y2)
    Y3 = F.add(Y1, T3)
    if X3 == 0:
        if Y3 == 0:
            return ld_double(C, (x2, y2, 1))
        return LD_INF
    Z3 = F.sqr(T1)
    T3 = F.mul(T1, Y3)
    if C.a:
        T1 = F.add(T1, T2)
    T2 = F.sqr(X3)
    X3 = F.mul(T2, T1)
    T2 = F.sqr(Y3)
    X3 = F.add(F.add(X3, T2), T3)
    T2 = F.add(F.mul(x2, Z3), X3)
    T1 = F.sqr(Z3)
    T3 = F.add(T3, Z3)
    Y3 = F.mul(T3, T2)
    T3 = F.mul(T1, F.add(x2, y2))
    Y3 = F.add(Y3, T3)
    return (X3, Y3, Z3)


def scalar_mult_ld(C, k, P):
    if P is INF or k == 0:
        return INF
    R = LD_INF
    for i in range(k.bit_length() - 1, -1, -1):
        R = ld_double(C, R)
        if (k >> i) & 1:
            R = ld_add_mixed(C, R, P)
    return ld_to_affine(R)


# ----------------------------------------- Lopez-Dahab Montgomery ladder
def _cswap(bit, a, b):
    """Branch-free conditional swap (mask style, as in constant-time C)."""
    mask = -bit & ((1 << F.M) - 1)
    t = mask & (a ^ b)
    return a ^ t, b ^ t


def ladder_madd(x, X1, Z1, X2, Z2):
    """x-only differential addition, difference = P = (x, .)."""
    T1 = F.mul(X1, Z2)
    T2 = F.mul(X2, Z1)
    Z3 = F.sqr(F.add(T1, T2))
    X3 = F.add(F.mul(x, Z3), F.mul(T1, T2))
    return X3, Z3


def ladder_mdouble(b, X, Z):
    X2 = F.sqr(X)
    Z2 = F.sqr(Z)
    Zo = F.mul(X2, Z2)
    Xo = F.add(F.sqr(X2), F.mul(b, F.sqr(Z2)))
    return Xo, Zo


def ladder_recover_y(x, y, X1, Z1, X2, Z2):
    """Lopez-Dahab y-recovery (Mxy). Returns affine k*P."""
    if Z1 == 0:
        return INF
    if Z2 == 0:
        return (x, x ^ y)               # kP = -P
    T1 = F.mul(x, Z1)
    T2 = F.mul(x, Z2)
    x3 = F.mul(X1, F.inv(Z1))
    A = F.mul(F.add(X1, T1), F.add(X2, T2))
    Bv = F.mul(F.add(F.sqr(x), y), F.mul(Z1, Z2))
    num = F.mul(F.add(x, x3), F.add(A, Bv))
    den = F.mul(F.mul(x, Z1), Z2)
    y3 = F.add(F.mul(num, F.inv(den)), y)
    return (x3, y3)


def scalar_mult_ladder(C, k, P, nbits=F.M):
    """Montgomery ladder over a FIXED number of bits (nbits), starting from
    (R0, R1) = (O, P) so every iteration does exactly one Madd + one Mdouble.
    Projective x-only: O = (1:0), P = (x:1)."""
    if P is INF:
        return INF
    x, y = P
    if x == 0:
        raise ValueError("x(P)=0 is the 2-torsion point; not a valid input")
    X1, Z1 = 1, 0          # R0 = O
    X2, Z2 = x, 1          # R1 = P
    prev = 0
    for i in range(nbits - 1, -1, -1):
        bit = (k >> i) & 1
        s = bit ^ prev
        X1, X2 = _cswap(s, X1, X2)
        Z1, Z2 = _cswap(s, Z1, Z2)
        X2, Z2 = ladder_madd(x, X1, Z1, X2, Z2)   # R1 = R0 + R1
        X1, Z1 = ladder_mdouble(C.b, X1, Z1)      # R0 = 2 R0
        prev = bit
    X1, X2 = _cswap(prev, X1, X2)
    Z1, Z2 = _cswap(prev, Z1, Z2)
    return ladder_recover_y(x, y, X1, Z1, X2, Z2)
