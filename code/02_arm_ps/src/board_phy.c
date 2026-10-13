/* AX7Z020B JL2121: standard IEEE clause-22 autonegotiation only.
 * Preserve board-strapped RGMII delays: do not send Marvell page/register writes.
 * PHY ID1 0x937c: JLSemi DS009-JL2121(D). Register masks also match SDK
 * xemacpsif_physpeed.c's IEEE_* definitions. Physical link qualification pending. */
#ifdef ZQNN_PLATFORM_VITIS
#include "xemacps.h"
#include "xtime_l.h"
#include "xil_printf.h"
#include "lwip/arch.h"

u32_t zqnn_jl2121_speed(XEmacPs *emac, u32_t address) {
    u16_t id, control, advertise, giga, status, partner, partner_giga;
    XTime start, now;
    if (address > 31 || XEmacPs_PhyRead(emac, address, 2, &id) != XST_SUCCESS || id != 0x937cu)
        return XST_FAILURE;
    if (XEmacPs_PhyRead(emac, address, 4, &advertise) != XST_SUCCESS ||
        XEmacPs_PhyRead(emac, address, 9, &giga) != XST_SUCCESS ||
        XEmacPs_PhyRead(emac, address, 0, &control) != XST_SUCCESS) return XST_FAILURE;
    /* Advertise full-duplex 10/100/1000 and PAUSE; preserve unrelated fields. */
    advertise = (advertise & ~0x03E0u) | 0x0140u | 0x0C00u;
    giga = (giga & ~0x0300u) | 0x0200u;
    if (XEmacPs_PhyWrite(emac, address, 4, advertise) != XST_SUCCESS ||
        XEmacPs_PhyWrite(emac, address, 9, giga) != XST_SUCCESS ||
        XEmacPs_PhyWrite(emac, address, 0, control | 0x1200u) != XST_SUCCESS)
        return XST_FAILURE;
    XTime_GetTime(&start);
    do {
        /* BMSR link-down is latched low: read twice. */
        if (XEmacPs_PhyRead(emac, address, 1, &status) != XST_SUCCESS ||
            XEmacPs_PhyRead(emac, address, 1, &status) != XST_SUCCESS) return XST_FAILURE;
        if ((status & 0x0024u) == 0x0024u) break;
        XTime_GetTime(&now);
        if (now - start >= (XTime)COUNTS_PER_SECOND * 5u) {
            xil_printf("JL2121: link/autonegotiation timeout; connect LAN before boot\r\n");
            return XST_FAILURE;
        }
    } while (1);
    if (XEmacPs_PhyRead(emac, address, 5, &partner) != XST_SUCCESS ||
        XEmacPs_PhyRead(emac, address, 10, &partner_giga) != XST_SUCCESS) return XST_FAILURE;
    if ((giga & 0x0200u) && (partner_giga & 0x0800u)) return 1000;
    if ((advertise & partner) & 0x0100u) return 100;
    if ((advertise & partner) & 0x0040u) return 10;
    xil_printf("JL2121: no common full-duplex link mode\r\n");
    return XST_FAILURE;
}
#endif
