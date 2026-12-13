/* A0: Lopez-Dahab Montgomery ladder in software. See ecc.h. */
#include "ecc.h"

#define W8(a,b,c,d,e,f,g,h) {h,g,f,e,d,c,b,a}   /* write MS word first */

const ecc_curve_t ECC_B233 = {
    "B-233", 1,
    W8(0x00000066,0x647EDE6C,0x332C7F8C,0x0923BB58,0x213B333B,0x20E9CE42,0x81FE115F,0x7D8F90AD),
    W8(0x000000FA,0xC9DFCBAC,0x8313BB21,0x39F1BB75,0x5FEF65BC,0x391F8B36,0xF8F8EB73,0x71FD558B),
    W8(0x00000100,0x6A08A419,0x03350678,0xE58528BE,0xBF8A0BEF,0xF867A7CA,0x36716F7E,0x01F81052),
    W8(0x00000100,0x00000000,0x00000000,0x00000000,0x0013E974,0xE72F8A69,0x22031D26,0x03CFE0D7),
    2
};

const ecc_curve_t ECC_K233 = {
    "K-233", 0,
    W8(0,0,0,0,0,0,0,1),
    W8(0x00000172,0x32BA853A,0x7E731AF1,0x29F22FF4,0x149563A4,0x19C26BF5,0x0A4C9D6E,0xEFAD6126),
    W8(0x000001DB,0x537DECE8,0x19B7F70F,0x555A67C4,0x27A8CD9B,0xF18AEB9B,0x56E0C110,0x56FAE6A3),
    W8(0x00000080,0x00000000,0x00000000,0x00000000,0x00069D5B,0xB915BCD4,0x6EFB1AD5,0xF173ABDF),
    4
};

/* Differential addition (difference P = (x, .)): 4 mul + 1 sqr. */
void ecc_ladder_madd(const gf_t x, const gf_t X1, const gf_t Z1, const gf_t X2, const gf_t Z2,
                     gf_t Xo, gf_t Zo)
{
    gf_t t1, t2, z;
    gf_mul(t1, X1, Z2);
    gf_mul(t2, X2, Z1);
    gf_add(z, t1, t2);
    gf_sqr(z, z);
    gf_mul(t1, t1, t2);
    gf_mul(Xo, x, z);
    gf_add(Xo, Xo, t1);
    gf_copy(Zo, z);
}

/* Doubling: 2 mul + 4 sqr. */
void ecc_ladder_mdouble(const gf_t b, const gf_t X, const gf_t Z, gf_t Xo, gf_t Zo)
{
    gf_t x2, z2, t;
    gf_sqr(x2, X);
    gf_sqr(z2, Z);
    gf_mul(Zo, x2, z2);
    gf_sqr(x2, x2);
    gf_sqr(z2, z2);
    gf_mul(t, b, z2);
    gf_add(Xo, x2, t);
}

void ecc_scalar_mult(const ecc_curve_t *C, ecc_point_t *R, const gf_t k, const ecc_point_t *P)
{
    gf_t X1, Z1, X2, Z2;
    uint32_t prev = 0;

    gf_set_word(X1, 1); gf_set_word(Z1, 0);      /* R0 = O */
    gf_copy(X2, P->x);  gf_set_word(Z2, 1);      /* R1 = P */

    for (int i = GF_M - 1; i >= 0; i--) {
        uint32_t bit = (k[i >> 5] >> (i & 31)) & 1u;
        uint32_t s = bit ^ prev;
        gf_cswap(s, X1, X2);
        gf_cswap(s, Z1, Z2);
        ecc_ladder_madd(P->x, X1, Z1, X2, Z2, X2, Z2);   /* R1 = R0 + R1 */
        ecc_ladder_mdouble(C->b, X1, Z1, X1, Z1);        /* R0 = 2 R0    */
        prev = bit;
    }
    gf_cswap(prev, X1, X2);
    gf_cswap(prev, Z1, Z2);

    /* y-recovery (Lopez-Dahab Mxy), using a single inversion.
     * The branches below depend only on whether the result is O or -P,
     * i.e. k = 0 or k = -1 mod n, which are rejected scalars in practice. */
    if (gf_is_zero(Z1)) { R->infinity = 1; return; }
    if (gf_is_zero(Z2)) {
        R->infinity = 0;
        gf_copy(R->x, P->x);
        gf_add(R->y, P->x, P->y);
        return;
    }
    gf_t xZ1, xZ2, den, inv, iz1, x3, A, B, t;
    gf_mul(xZ1, P->x, Z1);
    gf_mul(xZ2, P->x, Z2);
    gf_mul(den, xZ1, Z2);                 /* x Z1 Z2 */
    gf_inv(inv, den);
    gf_mul(iz1, inv, xZ2);                /* 1/Z1 = x Z2 / (x Z1 Z2) */
    gf_mul(x3, X1, iz1);

    gf_add(A, X1, xZ1);
    gf_add(t, X2, xZ2);
    gf_mul(A, A, t);                      /* (X1 + x Z1)(X2 + x Z2) */
    gf_sqr(t, P->x);
    gf_add(t, t, P->y);
    gf_mul(B, Z1, Z2);
    gf_mul(B, B, t);                      /* (x^2 + y) Z1 Z2 */
    gf_add(A, A, B);
    gf_add(t, P->x, x3);
    gf_mul(A, A, t);
    gf_mul(A, A, inv);
    gf_add(R->y, A, P->y);
    gf_copy(R->x, x3);
    R->infinity = 0;
}

int ecc_on_curve(const ecc_curve_t *C, const ecc_point_t *P)
{
    gf_t l, r, t, x2;
    if (P->infinity) return 1;
    gf_sqr(l, P->y);
    gf_mul(t, P->x, P->y);
    gf_add(l, l, t);
    gf_sqr(x2, P->x);
    gf_mul(r, x2, P->x);
    if (C->a) gf_add(r, r, x2);
    gf_add(r, r, C->b);
    return gf_equal(l, r);
}
