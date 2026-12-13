# ECC software stack, architecture A0 (full software)

Constant-time C implementation of B-233 / K-233 scalar multiplication
(Lopez-Dahab Montgomery ladder) for the Zybo Z7-20's ARM Cortex-A9, plus
known-answer tests and a cycle-count benchmark. The same API (`gf2m.h`,
`ecc.h`) is kept for every later architecture A1..A4; only the
implementation behind it changes.

## Layout

| Path | Contents |
|---|---|
| `include/gf2m.h` | Field API: add, mul, sqr, inv, cswap. `uint32_t[8]`, LS word first. |
| `include/ecc.h` | Curve constants, ladder steps (Madd, Mdouble), `ecc_scalar_mult` |
| `include/bench_timer.h` | Cortex-A9 PMU cycle counter (bare metal) / `clock_gettime` (host) |
| `src/gf2m_sw.c` | A0 field arithmetic: schoolbook 32-bit carry-less mul, bit-spread squaring, fast trinomial reduction, Itoh-Tsujii inversion |
| `src/ecc_ladder.c` | A0 ladder, 233 fixed iterations, mask-based cswap, single-inversion y-recovery |
| `test/ecc_selftest.c` | Known-answer tests from the golden model (`ecc_test_vectors.h`) |
| `test/ecc_bench.c` | min / median / max timing of gf_mul, gf_sqr, gf_inv, k*P |
| `test/main_host.c` | PC entry point |
| `zynq/main_zynq.c` | Vitis bare-metal entry point (enables caches, prints over UART) |

Where later architectures plug in: A1 replaces `gf_mul` (and keeps the rest),
A2 replaces `gf_mul`, `gf_sqr`, `gf_inv`, A3 replaces `ecc_ladder_madd` /
`ecc_ladder_mdouble`, A4 replaces `ecc_scalar_mult`.

## Run on the PC

```
make test
```
Status (2026-12-13): 255 test-vector groups pass (field mul/sqr/inv, ladder
steps, 16 k*P per curve, curve constants). The code also cross-compiles cleanly
for Cortex-A9 with `arm-none-eabi-gcc -mcpu=cortex-a9 -mfpu=vfpv3 -mfloat-abi=hard -O2`.
Host timings are only a sanity check, not thesis data.

## Run on the Zybo Z7-20 (Vivado / Vitis 2024.2)

1. **Vivado:** new RTL project for the Zybo Z7-20 board (install the Digilent
   board files if the board is not listed). Create a block design, add
   *ZYNQ7 Processing System*, run *Block Automation* (applies the board preset:
   DDR, UART1, 667 MHz CPU clock). Validate, create the HDL wrapper, then
   *File > Export > Export Hardware* (no bitstream needed for A0) to get an `.xsa`.
2. **Vitis (unified IDE):** create a *Platform* from that `.xsa`, OS `standalone`,
   processor `ps7_cortexa9_0`. Build it.
3. Create an *Application* on that platform (empty C app). Add every file in
   `src/`, `test/` and `zynq/main_zynq.c` (not `test/main_host.c`); add
   `include/` and `test/` to the include paths. Set optimisation to `-O2`
   (record the flags you use: they are part of the measurement setup).
4. Connect the board over USB-JTAG/UART (JP5 jumper to JTAG), open a serial
   terminal at 115200 8N1, then *Run*. Expected output: the selftest line with
   0 failures, then the timing table in **CPU cycles**.

## Measurement notes for A0..A4
- Cycles come from the PMU cycle counter (PMCCNTR), one count per CPU clock.
  It is 32-bit: it wraps after about 6.4 s at 667 MHz, far above one k*P.
- Report the median of many runs plus min/max, with caches enabled and
  warmed, and note compiler version and flags.
- The A0 multiplier is a deliberately plain schoolbook version. Faster software
  multipliers (Karatsuba, Lopez-Dahab comb, NEON `vmull.p8`) can be added as A0
  sub-variants, so hardware speed-ups are measured against a fair baseline.
