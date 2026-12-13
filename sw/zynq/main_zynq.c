/* Vitis standalone (bare-metal) application for the Zybo Z7-20, ARM Cortex-A9 #0.
 * Prints over the USB-UART (115200 8N1). */
#include <stdio.h>
#include "xil_cache.h"
#include "ecc_selftest.h"
#include "ecc_bench.h"

int main(void)
{
    Xil_ICacheEnable();
    Xil_DCacheEnable();
    printf("\r\n=== ECC A0 (full software) on Zynq-7020 ===\r\n");
    int f = ecc_run_selftest();
    if (f == 0) ecc_run_bench();
    printf("done\r\n");
    for (;;) {}
}
