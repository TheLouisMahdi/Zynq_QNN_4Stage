#ifndef ZQNN_PLATFORM_H
#define ZQNN_PLATFORM_H
struct netif;
void init_platform(void);
void cleanup_platform(void);
void platform_enable_interrupts(void);
void zqnn_platform_poll_network(struct netif *netif);
#endif
