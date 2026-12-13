/*
 * Binary-curve ECC over GF(2^233): y^2 + xy = x^3 + a x^2 + b.
 * Point-level and scalar-level API shared by architectures A0..A4.
 */
#ifndef ECC_H
#define ECC_H
#include "gf2m.h"

typedef struct {
    const char *name;
    uint32_t a;          /* 0 or 1 */
    gf_t b, gx, gy, n;
    uint32_t h;
} ecc_curve_t;

typedef struct {
    gf_t x, y;
    int infinity;        /* 1 = point at infinity */
} ecc_point_t;

extern const ecc_curve_t ECC_B233;
extern const ecc_curve_t ECC_K233;

/* x-only Lopez-Dahab ladder steps (exposed so A3 can move them into HW). */
void ecc_ladder_madd(const gf_t x, const gf_t X1, const gf_t Z1, const gf_t X2, const gf_t Z2,
                     gf_t Xo, gf_t Zo);
void ecc_ladder_mdouble(const gf_t b, const gf_t X, const gf_t Z, gf_t Xo, gf_t Zo);

/* R = k * P, constant-time Montgomery ladder over a fixed 233 iterations.
 * k is a 233-bit scalar (gf_t layout). P must not be infinity or have x = 0. */
void ecc_scalar_mult(const ecc_curve_t *C, ecc_point_t *R, const gf_t k, const ecc_point_t *P);

int ecc_on_curve(const ecc_curve_t *C, const ecc_point_t *P);
#endif
