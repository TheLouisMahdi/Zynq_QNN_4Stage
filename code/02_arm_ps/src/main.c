#include "app_config.h"
#include "accelerator_runtime.h"
#include "network_protocol.h"
#include "temporal.h"

#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#ifdef ZQNN_PLATFORM_VITIS
#include "lwip/init.h"
#include "lwip/ip4_addr.h"
#include "lwip/netif.h"
#include "lwip/timeouts.h"
#include "netif/xadapter.h"
#include "platform.h"
#include "xil_printf.h"
#include "xparameters.h"
#include "xtime_l.h"
#endif

typedef enum {
    SYS_BOOT = 0,
    SYS_INITIALIZING,
    SYS_IDLE,
    SYS_READY,
    SYS_STARTING,
    SYS_RUNNING,
    SYS_STOPPING,
    SYS_DEGRADED,
    SYS_RECOVERING,
    SYS_ERROR
} system_state_t;

typedef struct {
    bool used;
    uint64_t job_id;
    uint64_t session_id;
    uint64_t peer_session_tag;
    uint64_t frame_id;
    uint64_t capture_timestamp_us;
    uint64_t accepted_us;
    uint32_t config_version;
} inflight_t;

typedef struct {
    uint32_t invalid_frames;
    uint32_t stale_frames;
    uint32_t dropped_frames;
    uint32_t job_mismatch;
    uint32_t accel_errors;
    uint32_t accel_timeouts;
    uint32_t protocol_errors;
    uint32_t recovery_count;
    uint32_t inflight_high_water;
    bool critical_fault;
    float last_fpga_ms;
} diagnostics_t;

typedef struct {
    system_state_t state;
    bool network_connected;
    bool admission_enabled;
    bool stop_pending;
    bool stale_reported;
    uint64_t last_rx_us;
    uint64_t last_health_us;
    uint64_t official_session_id;
    uint64_t peer_session_tag;
    uint64_t last_frame_id;
    uint64_t next_job_id;
    uint64_t session_counter;
    uint64_t last_start_request_id;
    uint64_t last_stop_request_id;
    uint64_t last_stop_session_id;
    uint16_t last_stop_response;
    uint32_t active_config_version;
    uint32_t inflight_count;
    zqnn_accel_runtime_t accel;
    zqnn_temporal_t temporal;
    zqnn_temporal_config_t temporal_cfg;
    inflight_t inflight[ZQNN_MAX_INFLIGHT];
    int8_t quant_scratch[ZQNN_INPUT_BYTES];
    diagnostics_t diag;
} app_t;

static app_t g_app;
#ifdef ZQNN_HOST_TEST
static uint64_t g_test_now_us;
#endif

static const char *state_name(system_state_t s) {
    switch (s) {
        case SYS_BOOT: return "BOOT";
        case SYS_INITIALIZING: return "INITIALIZING";
        case SYS_IDLE: return "IDLE";
        case SYS_READY: return "READY";
        case SYS_STARTING: return "STARTING";
        case SYS_RUNNING: return "RUNNING";
        case SYS_STOPPING: return "STOPPING";
        case SYS_DEGRADED: return "DEGRADED";
        case SYS_RECOVERING: return "RECOVERING";
        case SYS_ERROR: return "ERROR";
        default: return "UNKNOWN";
    }
}

static uint64_t platform_now_us(void) {
#ifdef ZQNN_PLATFORM_VITIS
    XTime ticks;
    XTime_GetTime(&ticks);
    return (ticks / COUNTS_PER_SECOND) * 1000000ull +
           ((ticks % COUNTS_PER_SECOND) * 1000000ull) / COUNTS_PER_SECOND;
#else
#ifdef ZQNN_HOST_TEST
    return g_test_now_us;
#else
    static uint64_t fake_now;
    fake_now += 1000u;
    return fake_now;
#endif
#endif
}

static void send_state(uint64_t now_us) {
    char json[160];
    snprintf(json, sizeof(json),
             "{\"state\":\"%s\",\"session_id\":%llu,\"config_version\":%lu}",
             state_name(g_app.state), (unsigned long long)g_app.official_session_id,
             (unsigned long)g_app.active_config_version);
    (void)zqnn_net_queue_json(ZQNN_MSG_SESSION_STATE, 1, 0, g_app.official_session_id,
                              0, g_app.active_config_version, now_us, json);
}

static uint32_t available_slots(void) {
    uint32_t logical = ZQNN_MAX_INFLIGHT - g_app.inflight_count;
    uint32_t physical = zqnn_accel_available_slots(&g_app.accel);
    if (!g_app.admission_enabled || g_app.state != SYS_RUNNING) return 0;
    return logical < physical ? logical : physical;
}

static void send_flow(uint64_t now_us) {
    (void)zqnn_net_queue_flow_control(state_name(g_app.state), available_slots(),
                                     ZQNN_MAX_INFLIGHT, 30u, now_us);
}

static inflight_t *find_job(uint64_t job_id) {
    unsigned i;
    for (i = 0; i < ZQNN_MAX_INFLIGHT; ++i)
        if (g_app.inflight[i].used && g_app.inflight[i].job_id == job_id) return &g_app.inflight[i];
    return NULL;
}

static inflight_t *alloc_job(void) {
    unsigned i;
    for (i = 0; i < ZQNN_MAX_INFLIGHT; ++i)
        if (!g_app.inflight[i].used) return &g_app.inflight[i];
    return NULL;
}

static void release_job(inflight_t *j) {
    if (!j || !j->used) return;
    memset(j, 0, sizeof(*j));
    if (g_app.inflight_count) --g_app.inflight_count;
}

static int8_t quantize_u8(uint8_t p) {
    int32_t n = ((int32_t)p * 2 - 255) * 127;
    int32_t q = n >= 0 ? (n + 127) / 255 : -((-n + 127) / 255);
    if (q > 127) q = 127;
    if (q < -127) q = -127;
    return (int8_t)q;
}

static void quantize_pixels(const uint8_t *pixels) {
    size_t i;
    for (i = 0; i < ZQNN_INPUT_BYTES; ++i) g_app.quant_scratch[i] = quantize_u8(pixels[i]);
}

static void logits_to_probabilities(const int32_t logits[ZQNN_OUTPUT_CLASSES], float p[ZQNN_OUTPUT_CLASSES]) {
    float x[ZQNN_OUTPUT_CLASSES], maxv, sum = 0.0f;
    unsigned i;
    for (i = 0; i < ZQNN_OUTPUT_CLASSES; ++i) x[i] = (float)logits[i] * ZQNN_LOGIT_SCALE;
    maxv = x[0];
    for (i = 1; i < ZQNN_OUTPUT_CLASSES; ++i) if (x[i] > maxv) maxv = x[i];
    for (i = 0; i < ZQNN_OUTPUT_CLASSES; ++i) { p[i] = expf(x[i] - maxv); sum += p[i]; }
    if (!(sum > 0.0f) || !isfinite(sum)) { p[0] = p[1] = p[2] = 0.0f; return; }
    for (i = 0; i < ZQNN_OUTPUT_CLASSES; ++i) p[i] /= sum;
}

static void reject_frame(const zqnn_message_t *msg, const char *reason, uint64_t now_us, bool stale) {
    char json[192];
    if (stale) ++g_app.diag.stale_frames; else ++g_app.diag.invalid_frames;
    zqnn_temporal_note_invalid(&g_app.temporal);
    snprintf(json, sizeof(json), "{\"validity\":\"%s\",\"reason\":\"%s\"}",
             stale ? "STALE" : "INVALID", reason);
    (void)zqnn_net_queue_json(ZQNN_MSG_FRAME_REJECTED, 2, msg->header.request_id,
                              g_app.official_session_id, msg->header.frame_id,
                              g_app.active_config_version, now_us, json);
    send_flow(now_us);
}

static void send_invalid_result(const inflight_t *j, const char *validity, const char *reason, uint64_t now_us) {
    char json[224];
    snprintf(json, sizeof(json),
             "{\"validity\":\"%s\",\"error\":\"%s\",\"job_id\":%llu}",
             validity, reason, (unsigned long long)(j ? j->job_id : 0));
    (void)zqnn_net_queue_json(ZQNN_MSG_RESULT_INVALID, 2, 0,
                              j ? j->session_id : g_app.official_session_id,
                              j ? j->frame_id : 0, g_app.active_config_version, now_us, json);
}

static void clear_inflight(void) {
    memset(g_app.inflight, 0, sizeof(g_app.inflight));
    g_app.inflight_count = 0;
}

static void enter_recovery(const char *reason, uint64_t now_us) {
    char json[224];
    g_app.admission_enabled = false;
    g_app.diag.critical_fault = true;
    g_app.state = SYS_RECOVERING;
    ++g_app.diag.recovery_count;
    zqnn_accel_drain(&g_app.accel);
    for (unsigned i = 0; i < ZQNN_MAX_INFLIGHT; ++i)
        if (g_app.inflight[i].used)
            send_invalid_result(&g_app.inflight[i], "ERROR", reason, now_us);
    clear_inflight();
    g_app.official_session_id = 0;
    g_app.peer_session_tag = 0;
    g_app.last_frame_id = 0;
    g_app.last_start_request_id = 0;
    if (!zqnn_accel_soft_reset(&g_app.accel) ||
        !zqnn_accel_load_config(&g_app.accel, g_app.active_config_version, NULL, 0) ||
        !g_app.accel.config_loaded || g_app.accel.config_version != g_app.active_config_version ||
        zqnn_accel_query_status(&g_app.accel) != ZQNN_ACCEL_IDLE) {
        g_app.accel.config_loaded = false;
        zqnn_accel_drain(&g_app.accel);
        g_app.state = SYS_ERROR;
    } else {
        g_app.diag.critical_fault = false;
        g_app.state = g_app.network_connected ? SYS_READY : SYS_IDLE;
    }
    snprintf(json, sizeof(json), "{\"error\":\"%s\",\"state\":\"%s\"}", reason, state_name(g_app.state));
    (void)zqnn_net_queue_json(ZQNN_MSG_ERROR_EVENT, 0, 0, 0, 0,
                              g_app.active_config_version, now_us, json);
    send_state(now_us);
    send_flow(now_us);
}

static void finish_stop_if_ready(uint64_t now_us) {
    char json[160];
    if (!g_app.stop_pending || g_app.inflight_count || !zqnn_accel_drained(&g_app.accel)) return;
    if (!zqnn_accel_finish_drain(&g_app.accel)) {
        g_app.stop_pending = false;
        g_app.admission_enabled = false;
        g_app.diag.critical_fault = true;
        g_app.state = SYS_ERROR;
        g_app.last_stop_response = ZQNN_MSG_STOP_FAILED;
        (void)zqnn_net_queue_json(ZQNN_MSG_STOP_FAILED, 0, g_app.last_stop_request_id,
                                  g_app.last_stop_session_id, 0, g_app.active_config_version,
                                  now_us, "{\"state\":\"ERROR\",\"reason\":\"ACCEL_NOT_READY\"}");
        send_state(now_us);
        send_flow(now_us);
        return;
    }
    g_app.stop_pending = false;
    g_app.admission_enabled = false;
    g_app.last_stop_response = ZQNN_MSG_STOP_COMPLETED;
    g_app.state = SYS_IDLE;
    snprintf(json, sizeof(json), "{\"state\":\"IDLE\",\"session_id\":%llu}",
             (unsigned long long)g_app.last_stop_session_id);
    (void)zqnn_net_queue_json(ZQNN_MSG_STOP_COMPLETED, 0, g_app.last_stop_request_id,
                              g_app.last_stop_session_id, 0, g_app.active_config_version, now_us, json);
    g_app.official_session_id = 0;
    g_app.peer_session_tag = 0;
    g_app.last_frame_id = 0;
    if (g_app.network_connected && g_app.accel.config_loaded)
        g_app.state = SYS_READY;
    send_state(now_us);
    send_flow(now_us);
}

static void handle_completion(const zqnn_accel_completion_t *c, uint64_t now_us) {
    inflight_t *j = find_job(c->job_id);
    float p[ZQNN_OUTPUT_CLASSES];
    zqnn_temporal_result_t tr;
    char json[640];
    unsigned class_id = 0;
    if (!j) { ++g_app.diag.job_mismatch; return; }
    if (j->session_id != g_app.official_session_id || j->config_version != g_app.active_config_version) {
        ++g_app.diag.job_mismatch;
        send_invalid_result(j, "INVALID", "CORRELATION_MISMATCH", now_us);
        release_job(j); send_flow(now_us); return;
    }
    if (c->status != ZQNN_ACCEL_OK || c->error_flags || c->output_bytes != sizeof(c->logits)) {
        ++g_app.diag.accel_errors;
        if (c->status == ZQNN_ACCEL_ERR_TIMEOUT) ++g_app.diag.accel_timeouts;
        zqnn_temporal_note_invalid(&g_app.temporal);
        send_invalid_result(j, "ERROR", c->status == ZQNN_ACCEL_ERR_TIMEOUT ? "ACCEL_TIMEOUT" : "ACCEL_ERROR", now_us);
        release_job(j);
        enter_recovery(c->status == ZQNN_ACCEL_ERR_TIMEOUT ? "ACCEL_TIMEOUT" : "ACCEL_ERROR", now_us);
        return;
    }
    logits_to_probabilities(c->logits, p);
    if (p[1] > p[class_id]) class_id = 1;
    if (p[2] > p[class_id]) class_id = 2;
    if (!zqnn_temporal_update(&g_app.temporal, &g_app.temporal_cfg,
                              j->session_id, j->config_version, j->frame_id,
                              now_us, p, &tr)) {
        send_invalid_result(j, "INVALID", "TEMPORAL_REJECT", now_us);
        release_job(j); send_flow(now_us); return;
    }
    g_app.diag.last_fpga_ms = (float)(c->dma_tx_us + c->accelerator_us + c->dma_rx_us) / 1000.0f;
    if (tr.validity == ZQNN_TEMP_VALID) {
        float trend_value = tr.fast - tr.slow;
        snprintf(json, sizeof(json),
                 "{\"validity\":\"VALID\",\"job_id\":%llu,\"score\":%.3f,\"level\":\"%s\","
                 "\"confidence\":%.5f,\"coverage\":%.5f,\"trend\":%.6f,\"trend_state\":\"%s\","
                 "\"class_id\":%u,\"logits\":[%ld,%ld,%ld],"
                 "\"probabilities\":[%.7f,%.7f,%.7f],"
                 "\"fpga_latency_ms\":%.3f,\"e2e_latency_ms\":null,\"timing_scope\":\"%s\",\"algorithm_cycles\":%lu}",
                 (unsigned long long)j->job_id, tr.score, zqnn_level_name(tr.level), tr.confidence,
                 tr.coverage, trend_value, zqnn_trend_name(tr.trend), class_id,
                 (long)c->logits[0], (long)c->logits[1], (long)c->logits[2],
                 p[0], p[1], p[2], g_app.diag.last_fpga_ms,
                 ZQNN_ACCEL_STUB ? "stub_job_wall" : "fpga_dma_job_wall", (unsigned long)c->algorithm_cycles);
        (void)zqnn_net_queue_json(ZQNN_MSG_APPLICATION_RESULT, 2, 0, j->session_id,
                                  j->frame_id, j->config_version, now_us, json);
    } else {
        snprintf(json, sizeof(json),
                 "{\"validity\":\"STALE\",\"error\":\"WARMING_UP\",\"coverage\":%.5f,"
                 "\"job_id\":%llu,\"class_id\":%u,\"logits\":[%ld,%ld,%ld],"
                 "\"probabilities\":[%.7f,%.7f,%.7f],"
                 "\"fpga_latency_ms\":%.3f,\"e2e_latency_ms\":null,\"timing_scope\":\"%s\",\"algorithm_cycles\":%lu}",
                 tr.coverage, (unsigned long long)j->job_id, class_id,
                 (long)c->logits[0], (long)c->logits[1], (long)c->logits[2],
                 p[0], p[1], p[2], g_app.diag.last_fpga_ms,
                 ZQNN_ACCEL_STUB ? "stub_job_wall" : "fpga_dma_job_wall", (unsigned long)c->algorithm_cycles);
        (void)zqnn_net_queue_json(ZQNN_MSG_RESULT_INVALID, 2, 0, j->session_id,
                                  j->frame_id, j->config_version, now_us, json);
    }
    release_job(j);
    send_flow(now_us);
}

static void handle_visual(const zqnn_message_t *msg, uint64_t now_us) {
    zqnn_visual_meta_t meta;
    const uint8_t *pixels;
    inflight_t *j;
    zqnn_accel_status_code_t rc;
    uint64_t session = msg->header.session_id;

    if (g_app.state != SYS_RUNNING || !g_app.admission_enabled) {
        reject_frame(msg, "NOT_RUNNING", now_us, false); return;
    }
#if ZQNN_STAGE1_SESSION_ALIAS_COMPAT
    if (session == g_app.peer_session_tag) session = g_app.official_session_id;
#endif
    if (session != g_app.official_session_id || msg->header.config_version != g_app.active_config_version) {
        reject_frame(msg, "SESSION_OR_CONFIG_MISMATCH", now_us, true); return;
    }
    if (!msg->header.frame_id || (g_app.last_frame_id && msg->header.frame_id <= g_app.last_frame_id)) {
        reject_frame(msg, "DUPLICATE_OR_OLD_FRAME", now_us, true); return;
    }
    if (!zqnn_visual_decode(msg->payload, msg->header.payload_length, &meta, &pixels) ||
        meta.width != ZQNN_INPUT_WIDTH || meta.height != ZQNN_INPUT_HEIGHT ||
        meta.channels != ZQNN_INPUT_CHANNELS || meta.pixel_format != 1u || meta.layout != 1u ||
        meta.quality != 1u || meta.pixel_bytes != ZQNN_INPUT_BYTES) {
        reject_frame(msg, "VISUAL_CONTRACT", now_us, false); return;
    }
    if (!available_slots()) { ++g_app.diag.dropped_frames; reject_frame(msg, "NO_CREDIT", now_us, false); return; }
    j = alloc_job();
    if (!j) { ++g_app.diag.dropped_frames; reject_frame(msg, "INFLIGHT_FULL", now_us, false); return; }

    quantize_pixels(pixels);
    memset(j, 0, sizeof(*j));
    j->used = true;
    j->job_id = ++g_app.next_job_id;
    j->session_id = g_app.official_session_id;
    j->peer_session_tag = msg->header.session_id;
    j->frame_id = msg->header.frame_id;
    j->capture_timestamp_us = msg->header.timestamp_us;
    j->accepted_us = now_us;
    j->config_version = g_app.active_config_version;
    rc = zqnn_accel_start_job(&g_app.accel, j->job_id, g_app.quant_scratch, ZQNN_INPUT_BYTES, now_us);
    if (rc != ZQNN_ACCEL_OK) {
        if (zqnn_accel_query_status(&g_app.accel) == ZQNN_ACCEL_FAULT ||
            rc == ZQNN_ACCEL_ERR_DMA || rc == ZQNN_ACCEL_ERR_TIMEOUT ||
            rc == ZQNN_ACCEL_ERR_OUTPUT || rc == ZQNN_ACCEL_ERR_INTERNAL) {
            ++g_app.diag.accel_errors;
            if (rc == ZQNN_ACCEL_ERR_TIMEOUT) ++g_app.diag.accel_timeouts;
            zqnn_temporal_note_invalid(&g_app.temporal);
            send_invalid_result(j, "ERROR", "ACCEL_START_FAILED", now_us);
            memset(j, 0, sizeof(*j));
            enter_recovery("ACCEL_START_FAILED", now_us);
            return;
        }
        memset(j, 0, sizeof(*j));
        reject_frame(msg, rc == ZQNN_ACCEL_ERR_BUSY ? "ACCEL_BUSY" : "ACCEL_NOT_READY", now_us, false);
        return;
    }
    ++g_app.inflight_count;
    if (g_app.inflight_count > g_app.diag.inflight_high_water) g_app.diag.inflight_high_water = g_app.inflight_count;
    g_app.last_frame_id = msg->header.frame_id;
    g_app.stale_reported = false;
    send_flow(now_us);
}

static void handle_start(const zqnn_message_t *msg, uint64_t now_us) {
    uint32_t requested_config = 0;
    char json[224];
    if (msg->header.request_id && msg->header.request_id == g_app.last_start_request_id &&
        g_app.official_session_id && g_app.state == SYS_RUNNING && g_app.admission_enabled &&
        !g_app.accel.draining && zqnn_accel_query_status(&g_app.accel) != ZQNN_ACCEL_FAULT) {
        snprintf(json, sizeof(json),
                 "{\"state\":\"%s\",\"session_id\":%llu,\"config_version\":%lu}",
                 state_name(g_app.state), (unsigned long long)g_app.official_session_id,
                 (unsigned long)g_app.active_config_version);
        (void)zqnn_net_queue_json(ZQNN_MSG_START_ACCEPTED, 0, msg->header.request_id,
                                  g_app.official_session_id, 0, g_app.active_config_version, now_us, json);
        return;
    }
    if (!zqnn_json_get_u32(msg->payload, msg->header.payload_length, "config_version", &requested_config))
        requested_config = msg->header.config_version ? msg->header.config_version : g_app.active_config_version;
    if (g_app.state != SYS_READY || !g_app.network_connected || !g_app.accel.config_loaded ||
        g_app.accel.draining || g_app.inflight_count || !zqnn_accel_drained(&g_app.accel) ||
        zqnn_accel_query_status(&g_app.accel) != ZQNN_ACCEL_IDLE ||
        g_app.accel.config_version != g_app.active_config_version ||
        requested_config != g_app.active_config_version) {
        snprintf(json, sizeof(json), "{\"state\":\"%s\",\"reason\":\"START_PRECONDITION\"}", state_name(g_app.state));
        (void)zqnn_net_queue_json(ZQNN_MSG_START_REJECTED, 0, msg->header.request_id, 0, 0,
                                  g_app.active_config_version, now_us, json);
        return;
    }
    g_app.state = SYS_STARTING;
    g_app.official_session_id = ((now_us & 0x0000FFFFFFFFFFFFull) << 16) | (++g_app.session_counter & 0xFFFFu);
    if (!g_app.official_session_id) g_app.official_session_id = ++g_app.session_counter;
    g_app.peer_session_tag = msg->header.session_id;
    g_app.last_frame_id = 0;
    /* Job IDs remain unique across sessions and recovery within this boot. */
    g_app.last_start_request_id = msg->header.request_id;
    clear_inflight();
    zqnn_temporal_reset(&g_app.temporal, g_app.official_session_id, g_app.active_config_version);
    g_app.admission_enabled = true;
    g_app.state = SYS_RUNNING;
    snprintf(json, sizeof(json),
             "{\"state\":\"RUNNING\",\"session_id\":%llu,\"config_version\":%lu}",
             (unsigned long long)g_app.official_session_id, (unsigned long)g_app.active_config_version);
    (void)zqnn_net_queue_json(ZQNN_MSG_START_ACCEPTED, 0, msg->header.request_id,
                              g_app.official_session_id, 0, g_app.active_config_version, now_us, json);
    send_state(now_us);
    send_flow(now_us);
}

static void handle_stop(const zqnn_message_t *msg, uint64_t now_us) {
    char json[192];
    if (msg->header.request_id && msg->header.request_id == g_app.last_stop_request_id &&
        g_app.last_stop_response && (!msg->header.session_id ||
                                    msg->header.session_id == g_app.last_stop_session_id)) {
        const char *reply_state = g_app.last_stop_response == ZQNN_MSG_STOP_COMPLETED ? "IDLE" :
                                  g_app.last_stop_response == ZQNN_MSG_STOP_FAILED ? "ERROR" : "STOPPING";
        snprintf(json, sizeof(json), "{\"state\":\"%s\",\"session_id\":%llu}", reply_state,
                 (unsigned long long)g_app.last_stop_session_id);
        (void)zqnn_net_queue_json(g_app.last_stop_response,
                                  0, msg->header.request_id, g_app.last_stop_session_id, 0,
                                  g_app.active_config_version, now_us, json);
        return;
    }
    if (msg->header.session_id && msg->header.session_id != g_app.official_session_id) {
        (void)zqnn_net_queue_json(ZQNN_MSG_STOP_FAILED, 0, msg->header.request_id,
                                  msg->header.session_id, 0, g_app.active_config_version, now_us,
                                  "{\"reason\":\"SESSION_MISMATCH\"}");
        return;
    }
    if (g_app.state != SYS_RUNNING && g_app.state != SYS_DEGRADED) {
        snprintf(json, sizeof(json), "{\"state\":\"%s\",\"reason\":\"NOT_ACTIVE\"}", state_name(g_app.state));
        (void)zqnn_net_queue_json(ZQNN_MSG_STOP_FAILED, 0, msg->header.request_id,
                                  g_app.official_session_id, 0, g_app.active_config_version, now_us, json);
        return;
    }
    g_app.last_stop_request_id = msg->header.request_id;
    g_app.last_stop_session_id = g_app.official_session_id;
    g_app.last_stop_response = ZQNN_MSG_STOP_ACCEPTED;
    g_app.admission_enabled = false;
    g_app.stop_pending = true;
    g_app.state = SYS_STOPPING;
    zqnn_accel_drain(&g_app.accel);
    snprintf(json, sizeof(json), "{\"state\":\"STOPPING\",\"inflight\":%lu}", (unsigned long)g_app.inflight_count);
    (void)zqnn_net_queue_json(ZQNN_MSG_STOP_ACCEPTED, 0, msg->header.request_id,
                              g_app.official_session_id, 0, g_app.active_config_version, now_us, json);
    send_flow(now_us);
    finish_stop_if_ready(now_us);
}

static void on_message(const zqnn_message_t *msg, void *ctx) {
    uint64_t now_us = platform_now_us();
    char json[240];
    (void)ctx;
    g_app.last_rx_us = now_us;
    switch (msg->header.message_type) {
        case ZQNN_MSG_HELLO:
            snprintf(json, sizeof(json),
                     "{\"board\":\"AX7Z020B\",\"accelerator\":\"qnn_accel\",\"state\":\"%s\",\"max_payload\":%u}",
                     state_name(g_app.state), ZQNN_MAX_PAYLOAD_BYTES);
            (void)zqnn_net_queue_json(ZQNN_MSG_HELLO_ACK, 0, msg->header.request_id, 0, 0,
                                      g_app.active_config_version, now_us, json);
            if (g_app.state == SYS_IDLE && g_app.accel.config_loaded) g_app.state = SYS_READY;
            send_state(now_us); send_flow(now_us);
            break;
        case ZQNN_MSG_HEARTBEAT:
            (void)zqnn_net_queue_json(ZQNN_MSG_HEARTBEAT_ACK, 0, 0, g_app.official_session_id, 0,
                                      g_app.active_config_version, now_us, "{}");
            break;
        case ZQNN_MSG_HEARTBEAT_ACK:
            break;
        case ZQNN_MSG_START_REQUEST:
            handle_start(msg, now_us); break;
        case ZQNN_MSG_STOP_REQUEST:
            handle_stop(msg, now_us); break;
        case ZQNN_MSG_CONFIG_QUERY:
            snprintf(json, sizeof(json),
                     "{\"config_version\":%lu,\"loaded\":%s,\"state\":\"%s\"}",
                     (unsigned long)g_app.active_config_version,
                     g_app.accel.config_loaded ? "true" : "false", state_name(g_app.state));
            (void)zqnn_net_queue_json(ZQNN_MSG_CONFIG_RESPONSE, 1, msg->header.request_id,
                                      g_app.official_session_id, 0, g_app.active_config_version, now_us, json);
            break;
        case ZQNN_MSG_CONFIG_SET:
            if ((g_app.state != SYS_IDLE && g_app.state != SYS_READY) ||
                !msg->header.config_version || !msg->header.payload_length ||
                !zqnn_accel_load_config(&g_app.accel, msg->header.config_version,
                                        msg->payload, msg->header.payload_length)) {
                (void)zqnn_net_queue_json(ZQNN_MSG_CONFIG_RESPONSE, 1, msg->header.request_id,
                                          0, 0, g_app.active_config_version, now_us,
                                          "{\"accepted\":false,\"reason\":\"CONFIG_LOAD_FAILED\"}");
                if (zqnn_accel_query_status(&g_app.accel) == ZQNN_ACCEL_FAULT &&
                    g_app.state != SYS_ERROR)
                    enter_recovery("CONFIG_DMA_ERROR", now_us);
            } else {
                g_app.active_config_version = msg->header.config_version;
                g_app.state = g_app.network_connected ? SYS_READY : SYS_IDLE;
                snprintf(json, sizeof(json),
                         "{\"accepted\":true,\"config_version\":%lu}",
                         (unsigned long)g_app.active_config_version);
                (void)zqnn_net_queue_json(ZQNN_MSG_CONFIG_RESPONSE, 1, msg->header.request_id,
                                          0, 0, g_app.active_config_version, now_us, json);
                send_state(now_us);
                send_flow(now_us);
            }
            break;
        case ZQNN_MSG_VISUAL_SAMPLE:
            handle_visual(msg, now_us); break;
        case ZQNN_MSG_GOODBYE:
            g_app.admission_enabled = false;
            zqnn_accel_drain(&g_app.accel);
            break;
        default:
            ++g_app.diag.protocol_errors;
            (void)zqnn_net_queue_json(ZQNN_MSG_PROTOCOL_ERROR, 0, msg->header.request_id,
                                      g_app.official_session_id, msg->header.frame_id,
                                      g_app.active_config_version, now_us,
                                      "{\"error\":\"UNSUPPORTED_MESSAGE\"}");
            break;
    }
}

static void on_connection(bool connected, void *ctx) {
    uint64_t now_us = platform_now_us();
    (void)ctx;
    g_app.network_connected = connected;
    g_app.last_rx_us = now_us;
    if (connected) {
        if (g_app.state == SYS_IDLE && g_app.accel.config_loaded) g_app.state = SYS_READY;
        return;
    }
    g_app.admission_enabled = false;
    if (g_app.state == SYS_RUNNING || g_app.state == SYS_STARTING ||
        g_app.state == SYS_STOPPING || g_app.state == SYS_DEGRADED) {
        g_app.state = SYS_DEGRADED;
        g_app.stop_pending = true;
        /* Disconnect drains are not acknowledgements of an earlier STOP request. */
        g_app.last_stop_request_id = 0;
        g_app.last_stop_session_id = g_app.official_session_id;
        g_app.last_stop_response = ZQNN_MSG_STOP_ACCEPTED;
        zqnn_accel_drain(&g_app.accel);
    } else if (g_app.state != SYS_ERROR) {
        g_app.state = SYS_IDLE;
    }
}

static bool app_init(void) {
    memset(&g_app, 0, sizeof(g_app));
    g_app.state = SYS_BOOT;
    g_app.active_config_version = ZQNN_ACTIVE_CONFIG_VERSION;
    zqnn_temporal_default_config(&g_app.temporal_cfg);
    g_app.state = SYS_INITIALIZING;
    zqnn_net_init(on_message, on_connection, &g_app);
    if (!zqnn_accel_init(&g_app.accel)) { g_app.state = SYS_ERROR; return false; }
    if (!zqnn_accel_load_config(&g_app.accel, g_app.active_config_version, NULL, 0)) {
        /* Expected with the real backend until Stage-3 hardware/config artifacts exist. */
        g_app.state = SYS_IDLE;
        return true;
    }
    g_app.state = SYS_IDLE;
    return true;
}

static void send_health(uint64_t now_us) {
    char json[512];
    snprintf(json, sizeof(json),
             "{\"state\":\"%s\",\"network\":%s,\"inflight\":%lu,\"queue_depth\":%lu,"
             "\"queue_high_water\":%lu,\"invalid\":%lu,\"stale\":%lu,\"dropped\":%lu,"
             "\"job_mismatch\":%lu,\"accel_errors\":%lu,\"accel_timeouts\":%lu,\"tx_failures\":%lu,\"critical_fault\":%s}",
             state_name(g_app.state), g_app.network_connected ? "true" : "false",
             (unsigned long)g_app.inflight_count, (unsigned long)zqnn_net_tx_depth(),
             (unsigned long)zqnn_net_tx_high_water(), (unsigned long)g_app.diag.invalid_frames,
             (unsigned long)g_app.diag.stale_frames, (unsigned long)g_app.diag.dropped_frames,
             (unsigned long)g_app.diag.job_mismatch, (unsigned long)g_app.diag.accel_errors,
             (unsigned long)g_app.diag.accel_timeouts, (unsigned long)zqnn_net_tx_failures(),
             g_app.diag.critical_fault ? "true" : "false");
    (void)zqnn_net_queue_json(ZQNN_MSG_HEALTH_STATUS, 3, 0, g_app.official_session_id, 0,
                              g_app.active_config_version, now_us, json);
}

static void app_step(uint64_t now_us) {
    zqnn_accel_completion_t c;
    zqnn_temporal_result_t stale;
    if (zqnn_net_tx_failed() && g_app.network_connected) {
        ++g_app.diag.protocol_errors;
        g_app.admission_enabled = false;
#ifdef ZQNN_PLATFORM_VITIS
        zqnn_net_close_client();
#else
        on_connection(false, &g_app);
#endif
    }
    if (g_app.network_connected && now_us > g_app.last_rx_us && now_us - g_app.last_rx_us > ZQNN_DEAD_AFTER_US) {
        g_app.admission_enabled = false;
        if (g_app.state == SYS_RUNNING) {
            g_app.state = SYS_DEGRADED;
            g_app.stop_pending = true;
            g_app.last_stop_request_id = 0;
            g_app.last_stop_session_id = g_app.official_session_id;
            g_app.last_stop_response = ZQNN_MSG_STOP_ACCEPTED;
            zqnn_accel_drain(&g_app.accel);
        }
#ifdef ZQNN_PLATFORM_VITIS
        zqnn_net_close_client();
#endif
    }
    zqnn_accel_poll(&g_app.accel, now_us);
    while (zqnn_accel_take_completion(&g_app.accel, &c)) handle_completion(&c, now_us);
    if (zqnn_accel_query_status(&g_app.accel) == ZQNN_ACCEL_FAULT &&
        g_app.state != SYS_ERROR && g_app.state != SYS_RECOVERING) {
        ++g_app.diag.accel_errors;
        enter_recovery("ACCEL_FAULT", now_us);
    }
    finish_stop_if_ready(now_us);

    if (g_app.state == SYS_RUNNING && !g_app.stale_reported &&
        zqnn_temporal_poll_stale(&g_app.temporal, &g_app.temporal_cfg, now_us, &stale)) {
        g_app.stale_reported = true;
        (void)zqnn_net_queue_json(ZQNN_MSG_RESULT_INVALID, 2, 0, g_app.official_session_id,
                                  g_app.temporal.last_frame_id, g_app.active_config_version, now_us,
                                  "{\"validity\":\"STALE\",\"error\":\"NO_VALID_SAMPLE\"}");
    }
    if (g_app.network_connected && (g_app.last_health_us == 0 || now_us - g_app.last_health_us >= ZQNN_HEARTBEAT_US)) {
        send_health(now_us);
        g_app.last_health_us = now_us;
    }
}

#ifdef ZQNN_HOST_TEST
void zqnn_test_init(uint64_t now_us) {
    g_test_now_us = now_us;
    (void)app_init();
}
void zqnn_test_set_time(uint64_t now_us) { g_test_now_us = now_us; }
void zqnn_test_connect(bool connected) { on_connection(connected, &g_app); }
void zqnn_test_step(uint64_t now_us) { g_test_now_us = now_us; app_step(now_us); }
const char *zqnn_test_state(void) { return state_name(g_app.state); }
uint64_t zqnn_test_session_id(void) { return g_app.official_session_id; }
uint32_t zqnn_test_inflight(void) { return g_app.inflight_count; }
uint32_t zqnn_test_job_mismatch(void) { return g_app.diag.job_mismatch; }
zqnn_accel_runtime_t *zqnn_test_accel_runtime(void) { return &g_app.accel; }
uint32_t zqnn_test_recovery_count(void) { return g_app.diag.recovery_count; }
void zqnn_test_inject_completion(const zqnn_accel_completion_t *c, uint64_t now_us) {
    handle_completion(c, now_us);
}
void zqnn_test_inject_unknown_completion(uint64_t job_id, uint64_t now_us) {
    zqnn_accel_completion_t c;
    memset(&c, 0, sizeof(c));
    c.job_id = job_id;
    c.status = ZQNN_ACCEL_OK;
    c.output_bytes = sizeof(c.logits);
    handle_completion(&c, now_us);
}
void zqnn_test_temporal_fast_mode(void) {
    g_app.temporal_cfg.warmup_us = 0;
    g_app.temporal_cfg.warmup_samples = 1;
    g_app.temporal_cfg.persistence_us = 0;
}
#endif

#ifdef ZQNN_PLATFORM_VITIS
static struct netif g_netif;

static bool init_network_stack(void) {
    ip4_addr_t ip, mask, gw;
    unsigned char mac[6] = {ZQNN_MAC0, ZQNN_MAC1, ZQNN_MAC2, ZQNN_MAC3, ZQNN_MAC4, ZQNN_MAC5};
    IP4_ADDR(&ip, ZQNN_IP_ADDR0, ZQNN_IP_ADDR1, ZQNN_IP_ADDR2, ZQNN_IP_ADDR3);
    IP4_ADDR(&mask, ZQNN_NETMASK0, ZQNN_NETMASK1, ZQNN_NETMASK2, ZQNN_NETMASK3);
    IP4_ADDR(&gw, ZQNN_GW0, ZQNN_GW1, ZQNN_GW2, ZQNN_GW3);
    lwip_init();
    if (!xemac_add(&g_netif, &ip, &mask, &gw, mac, XPAR_XEMACPS_0_BASEADDR)) return false;
    netif_set_default(&g_netif);
    netif_set_up(&g_netif);
    return zqnn_net_listen(ZQNN_TCP_PORT);
}

int main(void) {
    init_platform();
    xil_printf("ZQNN ARM/PS Stage 2\r\n");
    if (!app_init()) { xil_printf("app init failed\r\n"); cleanup_platform(); return 1; }
    if (!init_network_stack()) { xil_printf("network init failed\r\n"); cleanup_platform(); return 2; }
    platform_enable_interrupts();
    xil_printf("TCP server %d.%d.%d.%d:%u state=%s\r\n",
               ZQNN_IP_ADDR0, ZQNN_IP_ADDR1, ZQNN_IP_ADDR2, ZQNN_IP_ADDR3,
               ZQNN_TCP_PORT, state_name(g_app.state));
    for (;;) {
        uint64_t now_us = platform_now_us();
        xemacif_input(&g_netif);
        zqnn_platform_poll_network(&g_netif);
        zqnn_net_poll();
        app_step(now_us);
    }
}
#endif
