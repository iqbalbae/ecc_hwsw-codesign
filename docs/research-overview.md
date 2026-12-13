# HW/SW co-design exploration for binary-field ECC on FPGA SoCs

> Exported from the live Claude Doc: https://claude.ai/artifact/HQ8cQ2KtmGgxB1m9q2MQ7y (the PDF includes the work-plan diagram).

Dec 13, 2026 · @Muhammad Iqbal Arsyad

## Summary

This research maps the design space of hardware/software (HW/SW) co-design for elliptic curve cryptography (ECC) over binary fields, on FPGA-based systems-on-chip with an embedded ARM processor. Starting from an all-software implementation, ECC layers are moved into hardware one at a time, giving a family of five architectures (A0 full software to A4 full hardware) that are measured under one methodology. Each architecture is evaluated on speed, FPGA resources, energy and side-channel resistance, so the outcome is a quantified trade-off map that tells an embedded designer which partition to choose for a given budget and threat model.

Target curves are NIST B-233 and K-233 over GF(2^233). The main platform is the Digilent Zybo Z7 (Xilinx Zynq-7000, ARM Cortex-A9 plus FPGA fabric).

## Background and motivation

Embedded and IoT devices need public-key cryptography for key exchange and signatures, but their processors are too slow and too power-limited for it to be cheap. ECC is the usual choice because it reaches a given security level with much shorter keys than RSA. Its cost is dominated by scalar multiplication k·P, which in turn is built from thousands of finite-field operations.

- **Why HW/SW co-design.** An FPGA SoC lets each layer of that computation run either on the processor or in custom logic. Moving more into hardware is faster but costs area, design effort and flexibility, and the interface between processor and fabric adds overhead. Where the best split lies is not obvious, and published designs usually report one point in this space rather than the whole trade-off.
- **Why binary fields GF(2^m).** Addition is a carry-free XOR and squaring is nearly free in hardware, so binary-field ECC maps very efficiently to FPGA logic. This makes it a clean vehicle for studying where hardware pays off.
- **Why security matters here.** Hardware implementations leak information through power consumption and timing. A partition that is fastest may also be the easiest to attack, so side-channel resistance is treated as a first-class metric next to speed and area.

One point of context: NIST SP 800-186 (2023) deprecated binary-field curves for new US federal systems and recommends prime curves instead ([NIST announcement](https://csrc.nist.gov/news/2023/nist-releases-fips-186-5-and-sp-800-186)). The co-design methodology itself is curve-independent, so the research positions binary fields as the case study and keeps the framework reusable for prime-field curves.

## Research questions

1. **Partitioning.** As ECC layers move from software to hardware, how do latency, area and energy change, and where are the points of diminishing return?
2. **Interface cost.** How much of the hardware gain is lost to processor-to-fabric communication (AXI-Lite, AXI-Stream, DMA), and how does this depend on the granularity of the offloaded operation?
3. **Security.** How does side-channel leakage (timing, simple and differential power analysis) change across the partitions, and what do countermeasures cost at each point?
4. **Guidance.** Can these results be condensed into a design method that recommends a partition for a given performance, area and security requirement?

## Methodology

ECC is treated as a stack of four layers, and each architecture moves the boundary between software and hardware one layer up. Every architecture exposes the same C API to the application, so results differ only in what sits behind it.

1. **Field arithmetic:** GF(2^233) addition, multiplication, squaring and reduction (f = x^233 + x^74 + 1).
2. **Field inversion:** Itoh-Tsujii, built from squarings and multiplications.
3. **Point operations:** López-Dahab projective point addition and doubling.
4. **Scalar multiplication:** the López-Dahab Montgomery ladder, chosen because it performs the same operations for every key bit and so resists simple power analysis by construction.

| Architecture | In hardware | On the ARM | Processor-fabric interface |
| --- | --- | --- | --- |
| A0 Full software | nothing | all layers | none |
| A1 Multiplier offload | GF multiplier | everything else | AXI-Lite, one call per multiply |
| A2 Field unit | multiplier, squarer, inversion | point ops, ladder | AXI-Lite |
| A3 Point-op unit | field ALU with register file running whole point operations | ladder control | AXI-Stream or DMA |
| A4 Full hardware | complete scalar multiplier | load k and P, read k·P | AXI-Lite, one call per k·P |

Two secondary design axes multiply the number of design points at low cost: the multiplier digit size (for example d = 1, 8, 16, 32 bits per cycle), and hand-written RTL versus Vitis HLS for the same block. Python and C reference models with shared test vectors check every architecture for functional correctness before it is measured.

## Experimental platform

| Item | Role |
| --- | --- |
| Digilent Zybo Z7-20 (Zynq XC7Z020, dual ARM Cortex-A9 + Artix-7-class fabric) | Main platform for all architectures A0 to A4 |
| PYNQ board (Zynq-7000) | Scripted test runs and on-board power readings |
| Terasic DE10-Nano (Intel Cyclone V SoC, ARM Cortex-A9) | Portability check of the best design points on a second vendor |
| Rohde & Schwarz MXO4 oscilloscope | Power-trace capture for side-channel analysis |
| AMD Vivado and Vitis 2024.2 on Ubuntu 22.04 | RTL and HLS synthesis, bare-metal software |
| Python reference model + OpenSSL | Golden model and independent cross-check |

All software runs bare-metal on the ARM, so measurements are not disturbed by an operating system.

## Evaluation

Every architecture is measured with the same harness and the same test vectors.

| Category | Metrics | How measured |
| --- | --- | --- |
| Performance | Latency of one k·P (cycles and µs), throughput, share of time spent in the processor-fabric interface | ARM PMU cycle counter, median of many runs over many keys |
| Resources | LUT, FF, BRAM, DSP, maximum clock frequency | Vivado post-implementation reports |
| Energy | Power, energy per k·P, area × time product | Vivado power estimates, cross-checked with board power readings |
| Security | Constant-time behaviour; simple and differential power analysis; leakage assessment (TVLA) | Timing versus key statistics; power traces captured with the MXO4 through a shunt resistor on the FPGA core supply |

Countermeasures such as scalar blinding (k + r·n) and randomised projective coordinates are added to the strongest candidates, and their cost in each metric is reported alongside the security gain.

## Progress so far

The reference model is complete and verified against OpenSSL. It implements GF(2^233) arithmetic (including bit-serial and digit-serial multiplier models that mirror the planned hardware), both curves, and three scalar multiplication algorithms: an affine reference, López-Dahab double-and-add, and the constant-time Montgomery ladder.

- All self-tests pass, including n·G = O for both curves and agreement of all three algorithms on edge-case scalars.
- Public keys from 10 OpenSSL key pairs per curve, and one ECDH shared secret per curve, match the model exactly.
- Test vectors are generated for the next stages: a C header for the ARM software, and Verilog memory files for RTL testbenches.

A first partitioning result comes from counting field operations per scalar multiplication:

| Algorithm (B-233) | Multiplications | Squarings | Inversions | Constant-time |
| --- | --: | --: | --: | --- |
| López-Dahab double-and-add | about 1,874 | about 1,974 | 1 | no |
| López-Dahab Montgomery ladder | 1,428 | 1,630 | 2 | yes |

Multiplication dominates the cost, which makes the GF multiplier the natural first block to move into hardware (A1). Each Itoh-Tsujii inversion costs 10 multiplications and 232 squarings, so a fast squarer matters as soon as inversion moves to hardware (A2).

## Work plan

1. **Phase 1: Reference model and software baseline (A0)** (in progress). Python golden model, OpenSSL cross-check and test vectors (done); bare-metal C on the ARM Cortex-A9 with a cycle-count timing harness.
    - Gate: A0 passes all test vectors.
2. **Phase 2: Incremental hardware architectures (A1 to A4).** A1 multiplier, A2 field unit, A3 point-op unit, A4 full scalar multiplier; variants by multiplier digit size and by hand-written RTL versus Vitis HLS.
    - Gate: every variant passes the shared test vectors.
3. **Phase 3: Uniform measurement.** Latency, interface overhead, resources, power and energy per scalar multiplication; trade-off map across all design points.
    - Gate: trade-off map complete.
4. **Phase 4: Security evaluation and portability.** Timing and power-analysis campaigns with the MXO4, and the cost of countermeasures; best design points ported to the DE10-Nano.

Each phase starts only when the previous one has passed its gate, so every measured architecture is known to be functionally correct. Milestone dates are still to be agreed.

## Contributions, risks and input needed

**Expected contributions**

- A family of five binary-field ECC architectures on one platform, from full software to full hardware, measured under a single consistent methodology.
- A quantified view of interface overhead as a function of offload granularity, which single-point designs rarely report.
- A side-channel comparison across partitions, with the cost of countermeasures at each point.
- A design method that recommends a HW/SW partition for given performance, area and security targets.

**Risks and mitigations**

| Risk | Mitigation |
| --- | --- |
| Binary curves are deprecated by NIST SP 800-186 | Present binary fields as the case study; keep the method and tooling reusable for prime curves |
| The Zybo Z7 has no built-in current-sense point for power traces | Add a shunt resistor on the FPGA core supply, or use a board with a measurement header |
| Wide full-hardware designs (A3, A4 with large digit sizes) may crowd the Zynq-7020 | Use digit size and register-file depth as tuning knobs to trade area for speed |
| Bare-metal timing can be disturbed by caches | Warm caches and report median over many runs; document the measurement protocol |

**Points for supervisor input**

- Is B-233/K-233 an acceptable primary target given the deprecation, or should a prime-field curve be added as a second case study?
- Which venues should the first results target (for example a conference on embedded systems or cryptographic hardware)?
- Is power analysis with an oscilloscope sufficient, or should access to dedicated side-channel equipment be arranged?
