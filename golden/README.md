# ECC golden model: binary curves B-233 / K-233

Python reference model for the HW/SW co-design exploration (architectures A0 to A4).
Pure Python 3, no dependencies. OpenSSL CLI is only needed for `crosscheck_openssl.py`.

## Files

| File | What it is |
|---|---|
| `gf2m.py` | GF(2^233), f = x^233 + x^74 + 1: add, mul, sqr, Itoh-Tsujii inv, plus bit-serial and digit-serial multiplier models that match the planned RTL. Counts every field op. |
| `curve.py` | B-233 and K-233 parameters; affine double-and-add (reference), Lopez-Dahab projective double-and-add, and the constant-time Lopez-Dahab Montgomery ladder (fixed 233 iterations, mask-based cswap, y-recovery). |
| `selftest.py` | Field identities, inverse vs. EEA, multiplier models vs. mul, n*G = O, all three scalar-mult algorithms agree, edge cases (k = 0, 1, 2, n-1, n). ~2 min. |
| `crosscheck_openssl.py` | Checks Q = d*G and ECDH secrets against OpenSSL `sect233r1` / `sect233k1` keys. |
| `gen_vectors.py` | Writes `vectors/` (deterministic seed). |
| `vectors/` | Test vectors as JSON, Verilog `$readmemh` `.mem`, and a C header; plus `op_counts.md`. |

## Run

```
python3 selftest.py
python3 crosscheck_openssl.py 10
python3 gen_vectors.py          # regenerates vectors/
```

## Vector encodings
- JSON: hex, most significant digit first.
- `.mem`: one 233-bit value per line (59 hex digits); the fields of a vector sit on consecutive lines, in the order given in the file's first comment line.
- C (`ecc_test_vectors.h`): `uint32_t[8]`, least significant word first; word 7 holds bits 224..232.

## Field-op cost per scalar multiplication (from `vectors/op_counts.md`)

| Algorithm | mul | sqr | inv | Constant-time |
|---|---:|---:|---:|---|
| LD double-and-add (B-233) | ~1874 | ~1974 | 1 | no |
| LD Montgomery ladder | 1428 | 1630 | 2 | yes |

Multiplication dominates: it is the first thing to move into hardware (A1).

## Notes for later steps
- The ladder is the baseline for every architecture, because it has a fixed operation sequence regardless of the key bits (SPA-resistant by construction). Double-and-add is kept only for comparison.
- Python big-int ops are NOT constant-time; this model defines *what* to compute, not *how* safely. Constant-time behaviour is a property of the C and RTL implementations.
- DPA countermeasures to add later: scalar blinding (k + r*n), randomized projective coordinates (X*l, Z*l).
