/*
 * GF(2^233) arithmetic, polynomial basis, f(x) = x^233 + x^74 + 1.
 * An element is 8 x uint32_t, least-significant word first; bits 233..255 are 0.
 *
 * This is the field API shared by every architecture A0..A4. A0 implements
 * all of it in software (gf2m_sw.c). Later architectures replace individual
 * functions with hardware-backed versions behind the same prototypes.
 *
 * All functions are constant-time: no branches or memory indices depend on
 * operand values.
 */
#ifndef GF2M_H
#define GF2M_H
#include <stdint.h>

#define GF_M      233
#define GF_NWORDS 8
#define GF_TOPMASK 0x1FFu            /* valid bits in word 7 */

typedef uint32_t gf_t[GF_NWORDS];

void gf_copy(gf_t r, const gf_t a);
void gf_set_word(gf_t r, uint32_t w);           /* r = w (small constant) */
int  gf_is_zero(const gf_t a);                  /* constant-time, returns 0/1 */
int  gf_equal(const gf_t a, const gf_t b);      /* constant-time, returns 0/1 */
void gf_add(gf_t r, const gf_t a, const gf_t b);
void gf_mul(gf_t r, const gf_t a, const gf_t b);
void gf_sqr(gf_t r, const gf_t a);
void gf_inv(gf_t r, const gf_t a);              /* Itoh-Tsujii; inv(0) = 0 */
void gf_cswap(uint32_t bit, gf_t a, gf_t b);    /* swap iff bit == 1 */

/* Optional operation counters (compile with -DGF_COUNT_OPS) */
#ifdef GF_COUNT_OPS
extern uint32_t gf_cnt_mul, gf_cnt_sqr, gf_cnt_inv;
#endif
#endif
