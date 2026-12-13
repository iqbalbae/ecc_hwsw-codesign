/*
 * Cycle counter abstraction.
 *   Zynq-7000 bare metal (__arm__ && !__linux__): Cortex-A9 PMU cycle counter
 *   (PMCCNTR), counting CPU clock cycles. Call bench_timer_init() once.
 *   Host: clock_gettime in ns (for functional runs only, not for the thesis).
 */
#ifndef BENCH_TIMER_H
#define BENCH_TIMER_H
#include <stdint.h>

#if defined(__arm__) && !defined(__linux__)
static inline void bench_timer_init(void)
{
    /* PMCR: E (enable) | P (reset event counters) | C (reset cycle counter); D=0 -> count every cycle */
    __asm__ volatile("mcr p15, 0, %0, c9, c12, 0" :: "r"(0x7u));
    /* PMCNTENSET: enable cycle counter (bit 31) */
    __asm__ volatile("mcr p15, 0, %0, c9, c12, 1" :: "r"(0x80000000u));
}
static inline uint32_t bench_cycles(void)
{
    uint32_t c;
    __asm__ volatile("isb\n mrc p15, 0, %0, c9, c13, 0" : "=r"(c) :: "memory");
    return c;
}
#define BENCH_UNIT "cycles"
#else
#include <time.h>
static inline void bench_timer_init(void) {}
static inline uint32_t bench_cycles(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000000000ull + ts.tv_nsec);
}
#define BENCH_UNIT "ns"
#endif
#endif
