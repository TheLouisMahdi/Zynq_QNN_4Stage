#ifdef ZQNN_PLATFORM_VITIS
#include "platform.h"
#include "xil_cache.h"
#include "xil_exception.h"
#include "xtime_l.h"
#include "lwip/opt.h"
#include "lwip/tcp.h"
#include "lwip/priv/tcp_priv.h"
#include "lwip/etharp.h"
#include "lwip/ip4_frag.h"
#include "netif/xadapter.h"

#if !NO_SYS || LWIP_TIMERS || LWIP_DHCP || LWIP_IPV6
#error "Use lwIP Raw, NO_SYS=1, LWIP_TIMERS=0, static IPv4 for this platform"
#endif

/* The accelerator runtime initializes the single GIC and exception table.
 * The GEM adapter registers its handler in that same SDK configuration table.
 * All lwIP timer callbacks run in the main loop, never in a DMA ISR. */
void init_platform(void) { Xil_ICacheEnable(); Xil_DCacheEnable(); }
void platform_enable_interrupts(void) { Xil_ExceptionEnable(); }
void cleanup_platform(void) {
    Xil_ExceptionDisable(); Xil_DCacheDisable(); Xil_ICacheDisable();
}

void zqnn_platform_poll_network(struct netif *netif) {
    static XTime fast, slow, arp, link, rx, reass;
    XTime now;
    XTime_GetTime(&now);
    if (now - fast >= COUNTS_PER_SECOND / 4) { fast = now; tcp_fasttmr(); }
    if (now - slow >= COUNTS_PER_SECOND / 2) { slow = now; tcp_slowtmr(); }
    if (now - arp >= (XTime)COUNTS_PER_SECOND * 5) { arp = now; etharp_tmr(); }
#if IP_REASSEMBLY
    if (now - reass >= COUNTS_PER_SECOND) { reass = now; ip_reass_tmr(); }
#else
    (void)reass;
#endif
    if (now - link >= COUNTS_PER_SECOND) { link = now; eth_link_detect(netif); }
    if (now - rx >= COUNTS_PER_SECOND / 10) {
        rx = now; xemacpsif_resetrx_on_no_rxdata(netif);
    }
}
#endif
