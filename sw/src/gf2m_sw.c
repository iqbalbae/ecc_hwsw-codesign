/* A0: pure-software GF(2^233) arithmetic. See gf2m.h. */
#include "gf2m.h"

#ifdef GF_COUNT_OPS
uint32_t gf_cnt_mul, gf_cnt_sqr, gf_cnt_inv;
#define COUNT(c) ((c)++)
#else
#define COUNT(c) ((void)0)
#endif

void gf_copy(gf_t r, const gf_t a)
{
    for (int i = 0; i < GF_NWORDS; i++) r[i] = a[i];
}

void gf_set_word(gf_t r, uint32_t w)
{
    r[0] = w;
    for (int i = 1; i < GF_NWORDS; i++) r[i] = 0;
}

int gf_is_zero(const gf_t a)
{
    uint32_t acc = 0;
    for (int i = 0; i < GF_NWORDS; i++) acc |= a[i];
    return (int)(1u ^ ((acc | (0u - acc)) >> 31));
}

int gf_equal(const gf_t a, const gf_t b)
{
    gf_t t;
    gf_add(t, a, b);
    return gf_is_zero(t);
}

void gf_add(gf_t r, const gf_t a, const gf_t b)
{
    for (int i = 0; i < GF_NWORDS; i++) r[i] = a[i] ^ b[i];
}

void gf_cswap(uint32_t bit, gf_t a, gf_t b)
{
    uint32_t mask = 0u - (bit & 1u);
    for (int i = 0; i < GF_NWORDS; i++) {
        uint32_t t = mask & (a[i] ^ b[i]);
        a[i] ^= t;
        b[i] ^= t;
    }
}

/* Reduce a 16-word product modulo x^233 + x^74 + 1 (Hankerson et al. Alg. 2.42). */
static void gf_reduce(gf_t r, uint32_t c[2 * GF_NWORDS])
{
    for (int i = 15; i >= 8; i--) {
        uint32_t t = c[i];
        c[i - 8] ^= t << 23;
        c[i - 7] ^= t >> 9;
        c[i - 5] ^= t << 1;
        c[i - 4] ^= t >> 31;
    }
    uint32_t t = c[7] >> 9;
    c[0] ^= t;
    c[2] ^= t << 10;
    c[3] ^= t >> 22;
    c[7] &= GF_TOPMASK;
    for (int i = 0; i < GF_NWORDS; i++) r[i] = c[i];
}

/* Constant-time 32x32 -> 64 carry-less multiply (no tables, no branches). */
static inline uint64_t clmul32(uint32_t a, uint32_t b)
{
    uint64_t r = 0, aa = a;
    for (int i = 0; i < 32; i++)
        r ^= (aa << i) & (0ull - (uint64_t)((b >> i) & 1u));
    return r;
}

/* Schoolbook word-level multiplication: 64 clmul32 + reduction.
 * Deliberately plain: it is the A0 reference point. Faster software
 * variants (Karatsuba, comb, NEON vmull.p8) can be added as A0 sub-variants. */
void gf_mul(gf_t r, const gf_t a, const gf_t b)
{
    uint32_t c[2 * GF_NWORDS] = {0};
    COUNT(gf_cnt_mul);
    for (int i = 0; i < GF_NWORDS; i++) {
        for (int j = 0; j < GF_NWORDS; j++) {
            uint64_t p = clmul32(a[i], b[j]);
            c[i + j]     ^= (uint32_t)p;
            c[i + j + 1] ^= (uint32_t)(p >> 32);
        }
    }
    gf_reduce(r, c);
}

/* Spread the 16 low bits of x into the even bit positions of a 32-bit word. */
static inline uint32_t spread16(uint32_t x)
{
    x &= 0xFFFFu;
    x = (x | (x << 8)) & 0x00FF00FFu;
    x = (x | (x << 4)) & 0x0F0F0F0Fu;
    x = (x | (x << 2)) & 0x33333333u;
    x = (x | (x << 1)) & 0x55555555u;
    return x;
}

void gf_sqr(gf_t r, const gf_t a)
{
    uint32_t c[2 * GF_NWORDS];
    COUNT(gf_cnt_sqr);
    for (int i = 0; i < GF_NWORDS; i++) {
        c[2 * i]     = spread16(a[i]);
        c[2 * i + 1] = spread16(a[i] >> 16);
    }
    gf_reduce(r, c);
}

static void gf_sqr_n(gf_t r, const gf_t a, int n)
{
    gf_copy(r, a);
    for (int i = 0; i < n; i++) gf_sqr(r, r);
}

/* Itoh-Tsujii inversion, addition chain for m-1 = 232:
 * 1,2,3,6,7,14,28,29,58,116,232  ->  10 mul + 232 sqr (+1 final sqr).
 * beta_k = a^(2^k - 1); beta_{i+j} = beta_i^(2^j) * beta_j. */
void gf_inv(gf_t r, const gf_t a)
{
    gf_t b1, b2, b3, b6, b7, b14, b28, b29, b58, b116, b232, t;
    COUNT(gf_cnt_inv);
    gf_copy(b1, a);
    gf_sqr_n(t, b1, 1);    gf_mul(b2, t, b1);
    gf_sqr_n(t, b2, 1);    gf_mul(b3, t, b1);
    gf_sqr_n(t, b3, 3);    gf_mul(b6, t, b3);
    gf_sqr_n(t, b6, 1);    gf_mul(b7, t, b1);
    gf_sqr_n(t, b7, 7);    gf_mul(b14, t, b7);
    gf_sqr_n(t, b14, 14);  gf_mul(b28, t, b14);
    gf_sqr_n(t, b28, 1);   gf_mul(b29, t, b1);
    gf_sqr_n(t, b29, 29);  gf_mul(b58, t, b29);
    gf_sqr_n(t, b58, 58);  gf_mul(b116, t, b58);
    gf_sqr_n(t, b116, 116); gf_mul(b232, t, b116);
    gf_sqr(r, b232);
}
