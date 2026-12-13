#include <stdio.h>
#include "ecc_selftest.h"
#include "ecc_bench.h"
int main(void)
{
    int f = ecc_run_selftest();
    if (!f) ecc_run_bench();
    return f != 0;
}
