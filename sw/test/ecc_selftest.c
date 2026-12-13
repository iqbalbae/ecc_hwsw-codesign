/* Known-answer tests against the Python golden-model vectors.
 * Portable: used by both the host build and the Zynq app. */
#include <stdio.h>
#include "ecc.h"
#include "ecc_test_vectors.h"
#include "ecc_selftest.h"

static int check(const char *what, int idx, const gf_t got, const uint32_t *exp)
{
    if (gf_equal(got, exp)) return 0;
    printf("FAIL %s #%d\n", what, idx);
    return 1;
}

static int scalar_tests(const char *name, const ecc_curve_t *C,
                        const void *vec, int n, int stride_words)
{
    int fails = 0;
    const uint32_t *v = (const uint32_t *)vec;
    for (int i = 0; i < n; i++, v += stride_words) {
        ecc_point_t P, R;
        gf_copy(P.x, v + 8); gf_copy(P.y, v + 16); P.infinity = 0;
        ecc_scalar_mult(C, &R, v, &P);
        fails += R.infinity;
        fails += check(name, i, R.x, v + 24);
        fails += check(name, i, R.y, v + 32);
        fails += !ecc_on_curve(C, &R);
    }
    return fails;
}

static int ladder_step_tests(const char *name, const ecc_curve_t *C, const void *vec, int n)
{
    int fails = 0;
    const uint32_t *v = (const uint32_t *)vec;
    for (int i = 0; i < n; i++, v += 64) {
        gf_t X, Z;
        ecc_ladder_madd(C->gx, v, v + 8, v + 16, v + 24, X, Z);
        fails += check(name, i, X, v + 32) + check(name, i, Z, v + 40);
        ecc_ladder_mdouble(C->b, v, v + 8, X, Z);
        fails += check(name, i, X, v + 48) + check(name, i, Z, v + 56);
    }
    return fails;
}

int ecc_run_selftest(void)
{
    int f = 0, total = 0;
    gf_t r;

    for (int i = 0; i < TV_GF_MUL_N; i++) { gf_mul(r, tv_gf_mul[i].a, tv_gf_mul[i].b); f += check("gf_mul", i, r, tv_gf_mul[i].r); }
    total += TV_GF_MUL_N;
    for (int i = 0; i < TV_GF_SQR_N; i++) { gf_sqr(r, tv_gf_sqr[i].a); f += check("gf_sqr", i, r, tv_gf_sqr[i].r); }
    total += TV_GF_SQR_N;
    for (int i = 0; i < TV_GF_INV_N; i++) { gf_inv(r, tv_gf_inv[i].a); f += check("gf_inv", i, r, tv_gf_inv[i].r); }
    total += TV_GF_INV_N;

    f += ladder_step_tests("B233 ladder step", &ECC_B233, tv_b233_ladder_step, TV_B233_LADDER_STEP_N);
    f += ladder_step_tests("K233 ladder step", &ECC_K233, tv_k233_ladder_step, TV_K233_LADDER_STEP_N);
    total += TV_B233_LADDER_STEP_N + TV_K233_LADDER_STEP_N;

    f += scalar_tests("B233 k*P", &ECC_B233, tv_b233_scalar, TV_B233_SCALAR_N, 40);
    f += scalar_tests("K233 k*P", &ECC_K233, tv_k233_scalar, TV_K233_SCALAR_N, 40);
    total += TV_B233_SCALAR_N + TV_K233_SCALAR_N;

    /* curve constants consistent with the vector header */
    f += check("B233 b", 0, ECC_B233.b, b233_b) + check("B233 gx", 0, ECC_B233.gx, b233_gx)
       + check("B233 gy", 0, ECC_B233.gy, b233_gy) + check("B233 n", 0, ECC_B233.n, b233_n);
    f += check("K233 b", 0, ECC_K233.b, k233_b) + check("K233 gx", 0, ECC_K233.gx, k233_gx)
       + check("K233 gy", 0, ECC_K233.gy, k233_gy) + check("K233 n", 0, ECC_K233.n, k233_n);

    printf("selftest: %d vector groups, %d failures\n", total, f);
    return f;
}
