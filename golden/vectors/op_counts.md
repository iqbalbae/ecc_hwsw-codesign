# Field-operation counts per scalar multiplication (m = 233)

Average over random 232/233-bit scalars, P = G. Inversion counted as one
`inv` *and* its Itoh-Tsujii internals (10 mul + 232 sqr) are included in mul/sqr.

| Curve | Algorithm | mul | sqr | add | inv | Constant-time |
|---|---|---:|---:|---:|---:|---|
| B233 | Double-and-add, LD projective | 1874 | 1974 | 1979 | 1 | no |
| B233 | Montgomery ladder, LD x-only | 1428 | 1630 | 705 | 2 | yes |
| K233 | Double-and-add, LD projective | 1861 | 1963 | 1619 | 1 | no |
| K233 | Montgomery ladder, LD x-only | 1428 | 1630 | 705 | 2 | yes |

Per ladder iteration: Madd = 4 mul + 1 sqr + 2 add, Mdouble = 2 mul + 4 sqr + 1 add
(for K-233, b = 1, so 1 of the Mdouble mul is trivial and can be dropped).
Inversion (Itoh-Tsujii) = 10 mul + 232 sqr: this is why squaring speed matters.
