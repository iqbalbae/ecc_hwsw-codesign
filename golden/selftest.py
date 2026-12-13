"""Self-consistency tests for the golden model. Run: python3 selftest.py"""
import random
import gf2m as F
from curve import *

rnd = random.Random(2026)
N = 200

# ---- field
for _ in range(N):
    a, b, c = (rnd.getrandbits(F.M) for _ in range(3))
    assert F.mul(a, b) == F.mul(b, a)
    assert F.mul(a, F.add(b, c)) == F.add(F.mul(a, b), F.mul(a, c))
    assert F.mul(a, b) == F.mul_msb_first(a, b)
    for d in (1, 2, 4, 8, 16, 32, 64):
        assert F.mul(a, b) == F.mul_digit_serial(a, b, d)
    assert F.sqr(a) == F.mul(a, a)
    if a:
        ai = F.inv(a)
        assert ai == F.inv_eea(a)
        assert F.mul(a, ai) == 1
# Fermat check: a^(2^m) = a
a = rnd.getrandbits(F.M)
assert F.sqr_n(a, F.M) == a
print("field: OK")

# ---- curves
for C in (B233, K233):
    G = (C.gx, C.gy)
    assert on_curve(C, G)
    assert scalar_mult_affine(C, C.n, G) is INF, "n*G != O"
    for _ in range(25):
        k = rnd.randrange(1, C.n)
        R_aff = scalar_mult_affine(C, k, G)
        assert on_curve(C, R_aff)
        assert scalar_mult_ld(C, k, G) == R_aff
        assert scalar_mult_ladder(C, k, G) == R_aff
    # edge cases
    for k in (1, 2, 3, C.n - 1, C.n - 2):
        R = scalar_mult_affine(C, k, G)
        assert scalar_mult_ld(C, k, G) == R
        assert scalar_mult_ladder(C, k, G) == R, k
    assert scalar_mult_ladder(C, 0, G) is INF
    assert scalar_mult_ladder(C, C.n, G) is INF
    print(f"{C.name}: OK")
