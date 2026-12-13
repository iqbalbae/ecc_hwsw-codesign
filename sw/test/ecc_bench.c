/* Benchmark of the field and scalar-multiplication layers.
 * Reports min / median / max over BENCH_RUNS runs, which is the format
 * every architecture A0..A4 should report so results are comparable. */
#include <stdio.h>
#include "ecc.h"
#include "bench_timer.h"
#include "ecc_bench.h"
#include "ecc_test_vectors.h"

#ifndef BENCH_RUNS
#define BENCH_RUNS 101
#endif

static void sort_u32(uint32_t *v, int n)
{
    for (int i = 1; i < n; i++) {
        uint32_t x = v[i]; int j = i - 1;
        while (j >= 0 && v[j] > x) { v[j + 1] = v[j]; j--; }
        v[j + 1] = x;
    }
}

static void report(const char *what, uint32_t *t, int n)
{
    sort_u32(t, n);
    printf("%-22s min %10lu  median %10lu  max %10lu %s\n", what,
           (unsigned long)t[0], (unsigned long)t[n / 2], (unsigned long)t[n - 1], BENCH_UNIT);
}

static uint32_t samples[BENCH_RUNS];

void ecc_run_bench(void)
{
    gf_t r;
    ecc_point_t P, R;
    bench_timer_init();

    /* timer overhead */
    for (int i = 0; i < BENCH_RUNS; i++) { uint32_t t0 = bench_cycles(); samples[i] = bench_cycles() - t0; }
    report("timer overhead", samples, BENCH_RUNS);

    for (int i = 0; i < BENCH_RUNS; i++) {
        uint32_t t0 = bench_cycles(); gf_mul(r, tv_gf_mul[10].a, tv_gf_mul[10].b);
        samples[i] = bench_cycles() - t0;
    }
    report("gf_mul", samples, BENCH_RUNS);

    for (int i = 0; i < BENCH_RUNS; i++) {
        uint32_t t0 = bench_cycles(); gf_sqr(r, tv_gf_sqr[10].a);
        samples[i] = bench_cycles() - t0;
    }
    report("gf_sqr", samples, BENCH_RUNS);

    for (int i = 0; i < BENCH_RUNS; i++) {
        uint32_t t0 = bench_cycles(); gf_inv(r, tv_gf_inv[10].a);
        samples[i] = bench_cycles() - t0;
    }
    report("gf_inv", samples, BENCH_RUNS);

    const ecc_curve_t *curves[2] = { &ECC_B233, &ECC_K233 };
    for (int c = 0; c < 2; c++) {
        gf_copy(P.x, curves[c]->gx); gf_copy(P.y, curves[c]->gy); P.infinity = 0;
        const uint32_t *k = c ? tv_k233_scalar[5].k : tv_b233_scalar[5].k;
        int runs = BENCH_RUNS < 21 ? BENCH_RUNS : 21;   /* k*P is slow in A0 */
        for (int i = 0; i < runs; i++) {
            uint32_t t0 = bench_cycles(); ecc_scalar_mult(curves[c], &R, k, &P);
            samples[i] = bench_cycles() - t0;
        }
        char name[32];
        snprintf(name, sizeof name, "k*P %s (ladder)", curves[c]->name);
        report(name, samples, runs);
    }
}
