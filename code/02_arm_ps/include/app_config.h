#ifndef ZQNN_APP_CONFIG_H
#define ZQNN_APP_CONFIG_H

#include <stdint.h>

/* Network baseline shared with 01_host. */
#define ZQNN_TCP_PORT                 5000u
#define ZQNN_MAX_PAYLOAD_BYTES        32768u
#define ZQNN_HEARTBEAT_US             1000000ull
#define ZQNN_DEAD_AFTER_US            3000000ull
#define ZQNN_COMMAND_TIMEOUT_US        2000000ull
#define ZQNN_TX_QUEUE_DEPTH           8u
#define ZQNN_TX_PACKET_BYTES          768u

/* Static IPv4 baseline. Change only here or through the BSP/application config. */
#define ZQNN_IP_ADDR0 192
#define ZQNN_IP_ADDR1 168
#define ZQNN_IP_ADDR2 1
#define ZQNN_IP_ADDR3 10
#define ZQNN_NETMASK0 255
#define ZQNN_NETMASK1 255
#define ZQNN_NETMASK2 255
#define ZQNN_NETMASK3 0
#define ZQNN_GW0 192
#define ZQNN_GW1 168
#define ZQNN_GW2 1
#define ZQNN_GW3 1
#define ZQNN_MAC0 0x02
#define ZQNN_MAC1 0x00
#define ZQNN_MAC2 0x00
#define ZQNN_MAC3 0x00
#define ZQNN_MAC4 0x00
#define ZQNN_MAC5 0x10

/* Baseline model input contract. */
#define ZQNN_INPUT_WIDTH              64u
#define ZQNN_INPUT_HEIGHT             64u
#define ZQNN_INPUT_CHANNELS           3u
#define ZQNN_INPUT_BYTES              (ZQNN_INPUT_WIDTH * ZQNN_INPUT_HEIGHT * ZQNN_INPUT_CHANNELS)
#define ZQNN_OUTPUT_CLASSES           3u
#define ZQNN_LOGIT_SCALE              (1.0f / 32.0f)
#define ZQNN_VISUAL_META_BYTES        32u
#define ZQNN_ACTIVE_CONFIG_VERSION    1u

/* Stable single-buffer baseline. Add double buffering only after board profiling. */
#define ZQNN_MAX_INFLIGHT             1u
#define ZQNN_ACCEL_BUFFER_COUNT       1u
#define ZQNN_DMA_TIMEOUT_US           50000ull
#if ZQNN_ACCEL_STUB
#define ZQNN_JOB_TIMEOUT_US           50000ull
#else
/* Frozen P8 RTL inference is ~60.36 ms at 100 MHz. Reset/DMA waits stay 50 ms. */
#define ZQNN_JOB_TIMEOUT_US           100000ull
#endif
#define ZQNN_PL_CLOCK_HZ              100000000u

/* Temporal baseline from the finalized architecture documents. */
#define ZQNN_TEMP_FAST_ALPHA          0.20f
#define ZQNN_TEMP_SLOW_ALPHA          0.05f
#define ZQNN_TEMP_WARNING_THRESHOLD   35.0f
#define ZQNN_TEMP_DROWSY_THRESHOLD    60.0f
#define ZQNN_TEMP_HYSTERESIS          5.0f
#define ZQNN_TEMP_PERSISTENCE_US      2000000ull
#define ZQNN_TEMP_WARMUP_US           3000000ull
#define ZQNN_TEMP_WARMUP_SAMPLES      45u
#define ZQNN_TEMP_STALE_US            500000ull
#define ZQNN_TEMP_TREND_DELTA         0.05f
#define ZQNN_TEMP_QUALITY_WINDOW      60u

/* Real hardware is the default. Tests must explicitly define ZQNN_ACCEL_STUB=1. */
#ifndef ZQNN_ACCEL_STUB
#define ZQNN_ACCEL_STUB 0
#endif

/*
 * Compatibility bridge for Stage-1 v0.1: that host sends a provisional session
 * tag before it learns the ARM-assigned official session_id. ARM remains the
 * authority: it generates official_session_id and only accepts this alias for
 * incoming frames of the currently accepted session. Remove after Stage-1
 * updates its HostClient on START_ACCEPTED.
 */
#define ZQNN_STAGE1_SESSION_ALIAS_COMPAT 0

#endif
