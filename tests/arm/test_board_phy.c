/* Host-only MDIO contract verification; these shims never enter the ARM ELF. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "xemacps.h"
#include "xtime_l.h"
uint32_t zqnn_jl2121_speed(XEmacPs *, uint32_t);
static uint16_t regs[32];
static unsigned reads, writes, status_reads;
static int mdio_fail, no_link, fail_write;
static XTime clock_ticks;
int XEmacPs_PhyRead(XEmacPs *p, uint32_t addr, uint32_t reg, uint16_t *v) {
    (void)p; assert(addr == 1); assert(reg < 32); ++reads;
    if (mdio_fail) return XST_FAILURE;
    if (reg == 1) { ++status_reads; *v = no_link || status_reads % 2 ? 0 : 0x24; }
    else *v = regs[reg];
    return XST_SUCCESS;
}
int XEmacPs_PhyWrite(XEmacPs *p, uint32_t addr, uint32_t reg, uint16_t v) {
    (void)p; assert(addr == 1); assert(reg == 0 || reg == 4 || reg == 9); ++writes;
    if (fail_write) return XST_FAILURE;
    regs[reg] = v; return XST_SUCCESS;
}
void XTime_GetTime(XTime *v) { *v = clock_ticks; clock_ticks += COUNTS_PER_SECOND; }
int xil_printf(const char *format, ...) { (void)format; return 0; }
static void init(void) {
    memset(regs, 0, sizeof(regs)); regs[2] = 0x937c; regs[4] = 1; regs[0] = 0x1140;
    regs[9] = 0x1000; regs[5] = 0x140; regs[10] = 0x800;
    reads = writes = status_reads = 0; clock_ticks = 0; mdio_fail = no_link = fail_write = 0;
}
int main(void) {
    XEmacPs emac = {0};
    init(); assert(zqnn_jl2121_speed(&emac, 1) == 1000);
    assert(writes == 3 && status_reads == 2); assert(regs[9] == 0x1200);
    assert((regs[4] & 0x3e0) == 0x140 && (regs[0] & 0x1200) == 0x1200);
    init(); regs[10] = 0; assert(zqnn_jl2121_speed(&emac, 1) == 100);
    init(); regs[10] = 0; regs[5] = 0x40; assert(zqnn_jl2121_speed(&emac, 1) == 10);
    init(); regs[10] = 0; regs[5] = 0x20; assert(zqnn_jl2121_speed(&emac, 1) == XST_FAILURE);
    init(); no_link = 1; assert(zqnn_jl2121_speed(&emac, 1) == XST_FAILURE);
    assert(clock_ticks <= 7 * COUNTS_PER_SECOND && status_reads <= 12);
    init(); mdio_fail = 1; assert(zqnn_jl2121_speed(&emac, 1) == XST_FAILURE && writes == 0);
    init(); fail_write = 1; assert(zqnn_jl2121_speed(&emac, 1) == XST_FAILURE && writes == 1);
    init(); regs[2] = 0x141; assert(zqnn_jl2121_speed(&emac, 1) == XST_FAILURE && writes == 0);
    init(); assert(zqnn_jl2121_speed(&emac, 32) == XST_FAILURE && reads == 0);
    puts("JL2121 MDIO contract: PASS (speed negotiation, latched link, bounded timeout, failures)");
    return 0;
}
