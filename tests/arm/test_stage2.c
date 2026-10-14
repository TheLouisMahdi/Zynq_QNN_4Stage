#include "accelerator_runtime.h"
#include "network_protocol.h"
#include "temporal.h"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void zqnn_test_init(uint64_t now_us);
void zqnn_test_set_time(uint64_t now_us);
void zqnn_test_connect(bool connected);
void zqnn_test_step(uint64_t now_us);
const char *zqnn_test_state(void);
uint64_t zqnn_test_session_id(void);
uint32_t zqnn_test_inflight(void);
uint32_t zqnn_test_job_mismatch(void);
void zqnn_test_inject_unknown_completion(uint64_t job_id, uint64_t now_us);
void zqnn_test_temporal_fast_mode(void);
zqnn_accel_runtime_t *zqnn_test_accel_runtime(void);
uint32_t zqnn_test_recovery_count(void);
void zqnn_test_inject_completion(const zqnn_accel_completion_t *c, uint64_t now_us);

static void be16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)(v >> 8); p[1] = (uint8_t)v; }
static void be32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v;
}

static size_t make_packet(uint8_t *out, size_t cap, uint16_t type, uint64_t request_id,
                          uint64_t session_id, uint64_t frame_id, uint32_t config_version,
                          const uint8_t *payload, size_t payload_len) {
    zqnn_header_t h;
    assert(cap >= ZQNN_HEADER_BYTES + payload_len);
    memset(&h, 0, sizeof(h));
    h.version_major = ZQNN_VERSION_MAJOR; h.version_minor = ZQNN_VERSION_MINOR;
    h.message_type = type; h.payload_length = (uint32_t)payload_len;
    h.sequence_number = 1; h.request_id = request_id; h.session_id = session_id;
    h.frame_id = frame_id; h.timestamp_us = 123456; h.config_version = config_version;
    h.payload_crc32 = zqnn_crc32(payload, payload_len);
    assert(zqnn_header_encode(&h, out));
    if (payload_len) memcpy(out + ZQNN_HEADER_BYTES, payload, payload_len);
    return ZQNN_HEADER_BYTES + payload_len;
}

static size_t make_visual(uint8_t *out, uint8_t pixel, uint64_t peer_session,
                          uint64_t frame_id, uint32_t config_version) {
    static uint8_t payload[ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES];
    memset(payload, 0, ZQNN_VISUAL_META_BYTES);
    be16(payload + 0, 1); be16(payload + 2, ZQNN_VISUAL_META_BYTES);
    be16(payload + 4, ZQNN_INPUT_WIDTH); be16(payload + 6, ZQNN_INPUT_HEIGHT);
    payload[8] = ZQNN_INPUT_CHANNELS; payload[9] = 1; payload[10] = 1; payload[11] = 1; payload[12] = 1;
    be16(payload + 20, ZQNN_INPUT_WIDTH); be16(payload + 22, ZQNN_INPUT_HEIGHT);
    be32(payload + 24, ZQNN_INPUT_BYTES);
    memset(payload + ZQNN_VISUAL_META_BYTES, pixel, ZQNN_INPUT_BYTES);
    return make_packet(out, ZQNN_HEADER_BYTES + sizeof(payload), ZQNN_MSG_VISUAL_SAMPLE,
                       0, peer_session, frame_id, config_version, payload, sizeof(payload));
}

static int drain_type(uint16_t wanted, zqnn_header_t *found) {
    uint8_t packet[ZQNN_TX_PACKET_BYTES];
    size_t n;
    int count = 0;
    while (zqnn_net_pop_tx(packet, sizeof(packet), &n)) {
        zqnn_header_t h;
        assert(n >= ZQNN_HEADER_BYTES);
        assert(zqnn_header_decode(packet, &h));
        if (h.message_type == wanted) { if (found) *found = h; ++count; }
    }
    return count;
}

static unsigned parser_count;
static void parser_cb(const zqnn_message_t *m, void *ctx) {
    (void)ctx;
    assert(m->header.message_type == ZQNN_MSG_HELLO || m->header.message_type == ZQNN_MSG_HEARTBEAT);
    ++parser_count;
}

static void test_header_and_parser(void) {
    uint8_t a[128], b[128], both[256];
    const uint8_t ja[] = "{\"x\":1}";
    const uint8_t jb[] = "{}";
    size_t na = make_packet(a, sizeof(a), ZQNN_MSG_HELLO, 11, 22, 33, 44, ja, sizeof(ja)-1);
    size_t nb = make_packet(b, sizeof(b), ZQNN_MSG_HEARTBEAT, 0, 22, 0, 44, jb, sizeof(jb)-1);
    zqnn_header_t h;
    assert(na == ZQNN_HEADER_BYTES + sizeof(ja)-1);
    assert(a[0]=='Z' && a[1]=='Q' && a[2]=='N' && a[3]=='N');
    assert(zqnn_header_decode(a, &h));
    assert(h.request_id == 11 && h.session_id == 22 && h.frame_id == 33 && h.config_version == 44);

    parser_count = 0;
    zqnn_net_init(parser_cb, NULL, NULL);
    for (size_t i = 0; i < na; ++i) assert(zqnn_net_feed(a+i, 1));
    memcpy(both, a, na); memcpy(both+na, b, nb);
    assert(zqnn_net_feed(both, na+nb));
    assert(parser_count == 3);

    a[60] ^= 1;
    assert(!zqnn_net_feed(a, na));
}

static void test_temporal(void) {
    zqnn_temporal_t t;
    zqnn_temporal_config_t c;
    zqnn_temporal_result_t r;
    float p[3] = {0.0f, 0.0f, 1.0f};
    zqnn_temporal_default_config(&c);
    c.warmup_us = 0; c.warmup_samples = 1; c.persistence_us = 2000000ull;
    zqnn_temporal_reset(&t, 9, 1);
    assert(zqnn_temporal_update(&t, &c, 9, 1, 1, 1000, p, &r));
    assert(r.validity == ZQNN_TEMP_VALID && t.level == ZQNN_LEVEL_NORMAL);
    assert(zqnn_temporal_update(&t, &c, 9, 1, 2, 1001000, p, &r));
    assert(t.level == ZQNN_LEVEL_NORMAL);
    assert(zqnn_temporal_update(&t, &c, 9, 1, 3, 2101000, p, &r));
    assert(t.level == ZQNN_LEVEL_DROWSY);
    float before = t.slow;
    zqnn_temporal_note_invalid(&t);
    assert(t.slow == before);
    assert(zqnn_temporal_poll_stale(&t, &c, 3000000, &r));
    assert(r.validity == ZQNN_TEMP_STALE);
    zqnn_temporal_reset(&t, 10, 2);
    assert(t.valid_samples == 0 && !t.initialized);
}

static void test_accel_stub(void) {
    zqnn_accel_runtime_t rt;
    int8_t input[ZQNN_INPUT_BYTES];
    zqnn_accel_completion_t out;
    memset(input, 127, sizeof(input));
    assert(zqnn_accel_init(&rt));
    assert(zqnn_accel_load_config(&rt, 1, NULL, 0));
    assert(zqnn_accel_start_job(&rt, 1, input, sizeof(input), 1000) == ZQNN_ACCEL_OK);
    assert(zqnn_accel_start_job(&rt, 2, input, sizeof(input), 1000) == ZQNN_ACCEL_ERR_BUSY);
    assert(zqnn_accel_available_slots(&rt) == 0);
    zqnn_accel_drain(&rt);
    assert(!zqnn_accel_drained(&rt));
    zqnn_accel_poll(&rt, 3000);
    assert(zqnn_accel_take_completion(&rt, &out) && out.job_id == 1 && out.status == ZQNN_ACCEL_OK);
    assert(zqnn_accel_drained(&rt));
    assert(zqnn_accel_soft_reset(&rt));
    assert(zqnn_accel_load_config(&rt, 1, NULL, 0));
    assert(zqnn_accel_start_job(&rt, 3, input, sizeof(input), 1000) == ZQNN_ACCEL_OK);
    zqnn_accel_poll(&rt, 100000);
    assert(zqnn_accel_take_completion(&rt, &out));
    assert(out.job_id == 3 && out.status == ZQNN_ACCEL_ERR_TIMEOUT);
    assert(zqnn_accel_soft_reset(&rt));
}

static void test_integrated_pipeline(void) {
    uint8_t small[256];
    uint8_t *visual = malloc(ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES);
    zqnn_header_t h;
    const uint64_t peer_session = 0x12345678ull;
    size_t n;
    assert(visual);

    zqnn_test_init(0);
    zqnn_test_connect(true);
    assert(strcmp(zqnn_test_state(), "READY") == 0);

    n = make_packet(small, sizeof(small), ZQNN_MSG_HELLO, 1, peer_session, 0, 0,
                    (const uint8_t *)"{}", 2);
    assert(zqnn_net_feed(small, 7));
    assert(zqnn_net_feed(small+7, n-7));
    assert(drain_type(ZQNN_MSG_HELLO_ACK, NULL) == 1);

    n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST, 21, peer_session, 0, 1,
                    (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(small, n));
    assert(strcmp(zqnn_test_state(), "RUNNING") == 0);
    uint64_t official = zqnn_test_session_id();
    assert(official && official != peer_session);
    assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
    assert(h.session_id == official && h.request_id == 21);
    assert(zqnn_net_feed(small, n));
    assert(zqnn_test_session_id() == official);
    assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
    assert(h.session_id == official);

    zqnn_test_temporal_fast_mode();
    n = make_visual(visual, 255, official, 1, 1);
    assert(zqnn_net_feed(visual, n));
    assert(zqnn_test_inflight() == 1);
    zqnn_test_step(20000);
    assert(zqnn_test_inflight() == 0);
    assert(drain_type(ZQNN_MSG_APPLICATION_RESULT, &h) == 1);
    assert(h.session_id == official && h.frame_id == 1 && h.config_version == 1);

    n = make_visual(visual, 255, official, 2, 2);
    assert(zqnn_net_feed(visual, n));
    assert(drain_type(ZQNN_MSG_FRAME_REJECTED, &h) == 1);
    assert(h.frame_id == 2);

    n = make_visual(visual, 255, official, 1, 1);
    assert(zqnn_net_feed(visual, n));
    assert(drain_type(ZQNN_MSG_FRAME_REJECTED, NULL) == 1);

    n = make_packet(small, sizeof(small), ZQNN_MSG_STOP_REQUEST, 22, official, 0, 1,
                    (const uint8_t *)"{}", 2);
    assert(zqnn_net_feed(small, n));
    assert(drain_type(ZQNN_MSG_STOP_COMPLETED, &h) == 1);
    assert(h.request_id == 22);
    assert(strcmp(zqnn_test_state(), "READY") == 0);
    assert(zqnn_net_feed(small, n));
    assert(drain_type(ZQNN_MSG_STOP_COMPLETED, NULL) == 1);
    free(visual);
}


static void test_queue_full(void) {
    uint8_t packet[ZQNN_TX_PACKET_BYTES];
    size_t n;
    zqnn_net_init(NULL, NULL, NULL);
    for (unsigned i = 0; i < 100; ++i)
        assert(zqnn_net_queue_json(ZQNN_MSG_HEALTH_STATUS, 3, 0, 0, 0, 1, i, "{}"));
    assert(zqnn_net_tx_depth() == 1);
    for (unsigned i = 0; i < ZQNN_TX_QUEUE_DEPTH; ++i)
        assert(zqnn_net_queue_json(ZQNN_MSG_CONFIG_RESPONSE, 1, i + 1, 0, 0, 1, i, "{}"));
    assert(!zqnn_net_queue_json(ZQNN_MSG_STOP_COMPLETED, 0, 99, 0, 0, 1, 99, "{}"));
    assert(zqnn_net_tx_failed() && zqnn_net_tx_failures() == 1);
    assert(zqnn_net_pop_tx(packet, sizeof(packet), &n));
    zqnn_header_t header; assert(zqnn_header_decode(packet, &header));
    assert(header.message_type == ZQNN_MSG_CONFIG_RESPONSE && header.request_id == 1);
    while (zqnn_net_pop_tx(packet, sizeof(packet), &n)) { (void)n; }
    puts("100 coalesced snapshots, reserved command queue and explicit overflow: PASS");
}

static unsigned parsed_packets;
static void count_packet(const zqnn_message_t *msg, void *ctx) {
    (void)msg; (void)ctx; ++parsed_packets;
}

static void test_large_coalesced_stream(void) {
    size_t cap = ZQNN_HEADER_BYTES + ZQNN_MAX_PAYLOAD_BYTES;
    uint8_t *stream = calloc(1, cap + ZQNN_HEADER_BYTES);
    uint8_t *payload = calloc(1, ZQNN_MAX_PAYLOAD_BYTES);
    assert(stream && payload);
    make_packet(stream, cap, ZQNN_MSG_CONFIG_SET, 1, 0, 0, 1, payload, ZQNN_MAX_PAYLOAD_BYTES);
    make_packet(stream + cap, ZQNN_HEADER_BYTES, ZQNN_MSG_HEARTBEAT, 0, 0, 0, 0, NULL, 0);
    parsed_packets = 0; zqnn_net_init(count_packet, NULL, NULL);
    assert(zqnn_net_feed(stream, cap + ZQNN_HEADER_BYTES) && parsed_packets == 2);
    free(stream); free(payload);
    puts("Maximum CONFIG packet plus coalesced next header: PASS");
}

static void test_stop_inflight_and_mismatch(void) {
    uint8_t small[256];
    uint8_t *visual = malloc(ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES);
    zqnn_header_t h;
    size_t n;
    assert(visual);
    zqnn_test_init(0);
    zqnn_test_connect(true);
    n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST, 31, 0, 0, 1,
                    (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(small, n));
    const uint64_t official = zqnn_test_session_id();
    assert(official);
    assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
    zqnn_test_temporal_fast_mode();
    n = make_visual(visual, 255, official, 1, 1);
    assert(zqnn_net_feed(visual, n));
    assert(zqnn_test_inflight() == 1);

    n = make_packet(small, sizeof(small), ZQNN_MSG_STOP_REQUEST, 32, official, 0, 1,
                    (const uint8_t *)"{}", 2);
    assert(zqnn_net_feed(small, n));
    assert(drain_type(ZQNN_MSG_STOP_ACCEPTED, &h) == 1);
    assert(strcmp(zqnn_test_state(), "STOPPING") == 0);
    zqnn_test_step(20000);
    assert(zqnn_test_inflight() == 0);
    /* STOP_COMPLETED may share the TX queue with the final result. drain_type
       consumes non-matching messages while searching, so assert deterministic
       stop completion here; result delivery is covered by test_integrated_pipeline. */
    assert(drain_type(ZQNN_MSG_STOP_COMPLETED, &h) == 1);
    assert(strcmp(zqnn_test_state(), "READY") == 0);

    const uint32_t before = zqnn_test_job_mismatch();
    zqnn_test_inject_unknown_completion(9999, 21000);
    assert(zqnn_test_job_mismatch() == before + 1);

    zqnn_test_connect(false);
    assert(strcmp(zqnn_test_state(), "IDLE") == 0);
    zqnn_test_connect(true);
    assert(strcmp(zqnn_test_state(), "READY") == 0);
    free(visual);
}

static void assert_result_and_stop(uint64_t session, uint64_t request_id) {
    uint8_t packet[ZQNN_TX_PACKET_BYTES];
    size_t bytes;
    unsigned results = 0, stops = 0;
    while (zqnn_net_pop_tx(packet, sizeof(packet), &bytes)) {
        zqnn_header_t h;
        assert(zqnn_header_decode(packet, &h));
        if (h.message_type == ZQNN_MSG_APPLICATION_RESULT) {
            assert(h.session_id == session && h.frame_id == 1 && h.config_version == 1);
            ++results;
        } else if (h.message_type == ZQNN_MSG_STOP_COMPLETED) {
            assert(h.session_id == session && h.request_id == request_id);
            ++stops;
        }
    }
    assert(results == 1 && stops == 1);
}

static void test_finish_drain_guards(void) {
    zqnn_accel_runtime_t rt;
    zqnn_accel_completion_t completion;
    int8_t input[ZQNN_INPUT_BYTES] = {0};
    assert(!zqnn_accel_finish_drain(NULL));
    memset(&rt, 0, sizeof(rt));
    rt.draining = true;
    assert(!zqnn_accel_finish_drain(&rt) && rt.draining);
    assert(zqnn_accel_init(&rt));
    assert(zqnn_accel_load_config(&rt, 7, NULL, 0));
    assert(zqnn_accel_start_job(&rt, 1, input, sizeof(input), 1000) == ZQNN_ACCEL_OK);
    zqnn_accel_drain(&rt);
    assert(!zqnn_accel_finish_drain(&rt) && rt.draining);
    zqnn_accel_poll(&rt, 3000);
    /* A queued completion still owns a slot; resume must wait for its consumer. */
    assert(!zqnn_accel_finish_drain(&rt) && rt.draining);
    assert(zqnn_accel_take_completion(&rt, &completion));
    assert(zqnn_accel_finish_drain(&rt));
    assert(!rt.draining && rt.config_loaded && rt.config_version == 7);
    assert(zqnn_accel_start_job(&rt, 2, input, sizeof(input), 4000) == ZQNN_ACCEL_OK);
    zqnn_accel_poll(&rt, 6000);
    assert(zqnn_accel_take_completion(&rt, &completion));
    zqnn_accel_drain(&rt);
    rt.state = ZQNN_ACCEL_FAULT;
    assert(!zqnn_accel_finish_drain(&rt) && rt.draining);
}

static void test_start_rejects_unready_accelerator(void) {
    uint8_t packet[256];
    for (unsigned scenario = 0; scenario < 6; ++scenario) {
        zqnn_test_init(10000);
        zqnn_test_connect(true);
        zqnn_accel_runtime_t *rt = zqnn_test_accel_runtime();
        switch (scenario) {
            case 0: rt->draining = true; break;
            case 1: rt->state = ZQNN_ACCEL_BUSY; break;
            case 2: rt->state = ZQNN_ACCEL_FAULT; break;
            case 3: rt->config_loaded = false; break;
            case 4: rt->config_version = 99; break;
            case 5: rt->slots[0].state = ZQNN_BUF_PS_RESULT_READY; break;
        }
        size_t n = make_packet(packet, sizeof(packet), ZQNN_MSG_START_REQUEST,
                               50 + scenario, 0, 0, 1,
                               (const uint8_t *)"{\"config_version\":1}", 20);
        assert(zqnn_net_feed(packet, n));
        assert(drain_type(ZQNN_MSG_START_REJECTED, NULL) == 1);
        assert(zqnn_test_session_id() == 0 && zqnn_test_inflight() == 0);
    }
}

static void test_stop_cannot_resume_fault(void) {
    uint8_t packet[256];
    zqnn_header_t h;
    zqnn_test_init(10000);
    zqnn_test_connect(true);
    size_t n = make_packet(packet, sizeof(packet), ZQNN_MSG_START_REQUEST,
                           61, 0, 0, 1, (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(packet, n));
    assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
    const uint64_t session = h.session_id;
    zqnn_test_accel_runtime()->state = ZQNN_ACCEL_FAULT;
    n = make_packet(packet, sizeof(packet), ZQNN_MSG_STOP_REQUEST,
                    62, session, 0, 1, (const uint8_t *)"{}", 2);
    assert(zqnn_net_feed(packet, n));
    assert(drain_type(ZQNN_MSG_STOP_FAILED, &h) == 1);
    assert(h.session_id == session && h.request_id == 62);
    assert(strcmp(zqnn_test_state(), "ERROR") == 0);
    assert(zqnn_test_accel_runtime()->draining);
    assert(zqnn_net_feed(packet, n));
    assert(drain_type(ZQNN_MSG_STOP_FAILED, &h) == 1);
    assert(h.session_id == session);
}

static void test_repeated_stop_start(void) {
    uint8_t small[256];
    uint8_t visual[ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES];
    uint64_t previous_session = 0;
    uint64_t now_us = 10000;
    zqnn_header_t h;
    zqnn_test_init(now_us);
    zqnn_test_connect(true);
    zqnn_test_temporal_fast_mode();
    for (unsigned cycle = 0; cycle < 100; ++cycle) {
        const uint64_t start_id = 1000u + cycle * 2u;
        const uint64_t stop_id = start_id + 1u;
        zqnn_test_set_time(now_us);
        size_t n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST,
                               start_id, 0, 0, 1,
                               (const uint8_t *)"{\"config_version\":1}", 20);
        assert(zqnn_net_feed(small, n));
        assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
        const uint64_t session = h.session_id;
        assert(session && session != previous_session);
        /* Repeating START while running must keep the same official session. */
        assert(zqnn_net_feed(small, n));
        assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1 && h.session_id == session);
        if (previous_session) {
            n = make_packet(small, sizeof(small), ZQNN_MSG_STOP_REQUEST,
                            start_id - 1u, previous_session, 0, 1, (const uint8_t *)"{}", 2);
            assert(zqnn_net_feed(small, n));
            assert(drain_type(ZQNN_MSG_STOP_COMPLETED, &h) == 1);
            assert(h.session_id == previous_session);
            n = make_packet(small, sizeof(small), ZQNN_MSG_STOP_REQUEST,
                            start_id + 90000u, previous_session, 0, 1, (const uint8_t *)"{}", 2);
            assert(zqnn_net_feed(small, n));
            assert(drain_type(ZQNN_MSG_STOP_FAILED, &h) == 1);
            assert(h.session_id == previous_session);
            assert(zqnn_test_session_id() == session);
            assert(strcmp(zqnn_test_state(), "RUNNING") == 0);
        }
        n = make_visual(visual, 255, session, 1, 1);
        assert(zqnn_net_feed(visual, n));
        assert(zqnn_test_inflight() == 1);
        if (cycle % 2u) {
            uint8_t retry[256];
            n = make_packet(small, sizeof(small), ZQNN_MSG_STOP_REQUEST,
                            stop_id, session, 0, 1, (const uint8_t *)"{}", 2);
            assert(zqnn_net_feed(small, n));
            assert(drain_type(ZQNN_MSG_STOP_ACCEPTED, &h) == 1);
            assert(zqnn_net_feed(small, n));
            assert(drain_type(ZQNN_MSG_STOP_ACCEPTED, &h) == 1);
            assert(strcmp(zqnn_test_state(), "STOPPING") == 0);
            assert(zqnn_test_inflight() == 1);
            const size_t retry_n = make_packet(retry, sizeof(retry), ZQNN_MSG_START_REQUEST,
                                               start_id, 0, 0, 1,
                                               (const uint8_t *)"{\"config_version\":1}", 20);
            assert(zqnn_net_feed(retry, retry_n));
            assert(drain_type(ZQNN_MSG_START_REJECTED, NULL) == 1);
            zqnn_test_step(now_us + 2000);
            assert_result_and_stop(session, stop_id);
        } else {
            zqnn_test_step(now_us + 2000);
            assert(drain_type(ZQNN_MSG_APPLICATION_RESULT, &h) == 1);
            assert(h.session_id == session && h.frame_id == 1 && h.config_version == 1);
            n = make_packet(small, sizeof(small), ZQNN_MSG_STOP_REQUEST,
                            stop_id, session, 0, 1, (const uint8_t *)"{}", 2);
            assert(zqnn_net_feed(small, n));
            assert(drain_type(ZQNN_MSG_STOP_COMPLETED, &h) == 1);
            assert(h.session_id == session && h.request_id == stop_id);
        }
        assert(strcmp(zqnn_test_state(), "READY") == 0);
        assert(zqnn_test_session_id() == 0 && zqnn_test_inflight() == 0);
        assert(zqnn_test_accel_runtime()->config_loaded);
        assert(zqnn_test_accel_runtime()->config_version == 1);
        assert(!zqnn_test_accel_runtime()->draining);
        assert(zqnn_net_feed(small, n));
        assert(drain_type(ZQNN_MSG_STOP_COMPLETED, &h) == 1 && h.session_id == session);
        previous_session = session;
        now_us += 10000;
    }
    puts("100 STOP/START cycles with valid inference and unchanged config: PASS");
}

static void test_reconnect_during_job(void) {
    uint8_t small[256];
    uint8_t visual[ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES];
    zqnn_header_t h;
    for (unsigned cycle = 0; cycle < 10; ++cycle) {
        const uint64_t now_us = 10000;
        zqnn_test_init(now_us);
        zqnn_test_connect(true);
        zqnn_test_temporal_fast_mode();
        size_t n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST,
                               71, 0, 0, 1, (const uint8_t *)"{\"config_version\":1}", 20);
        assert(zqnn_net_feed(small, n));
        assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
        const uint64_t old_session = h.session_id;
        n = make_visual(visual, 255, old_session, 1, 1);
        assert(zqnn_net_feed(visual, n));
        assert(zqnn_test_inflight() == 1);
        zqnn_test_connect(false);
        assert(strcmp(zqnn_test_state(), "DEGRADED") == 0);
        if (cycle % 2u) {
            zqnn_test_connect(true);
            n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST,
                            72, 0, 0, 1, (const uint8_t *)"{\"config_version\":1}", 20);
            assert(zqnn_net_feed(small, n));
            assert(drain_type(ZQNN_MSG_START_REJECTED, NULL) == 1);
        }
        zqnn_test_step(now_us + 2000);
        assert(zqnn_test_inflight() == 0 && zqnn_test_session_id() == 0);
        assert(!zqnn_test_accel_runtime()->draining);
        drain_type(ZQNN_MSG_STOP_COMPLETED, NULL);
        if (!(cycle % 2u)) {
            assert(strcmp(zqnn_test_state(), "IDLE") == 0);
            zqnn_test_connect(true);
        }
        assert(strcmp(zqnn_test_state(), "READY") == 0);
        n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST,
                        72, 0, 0, 1, (const uint8_t *)"{\"config_version\":1}", 20);
        assert(zqnn_net_feed(small, n));
        assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
        const uint64_t session = h.session_id;
        assert(session && session != old_session);
        n = make_visual(visual, 255, old_session, 2, 1);
        assert(zqnn_net_feed(visual, n));
        assert(drain_type(ZQNN_MSG_FRAME_REJECTED, NULL) == 1);
        n = make_visual(visual, 255, session, 1, 1);
        assert(zqnn_net_feed(visual, n));
        assert(zqnn_test_inflight() == 1);
        zqnn_test_step(now_us + 4000);
        assert(drain_type(ZQNN_MSG_APPLICATION_RESULT, &h) == 1);
        assert(h.session_id == session && h.frame_id == 1);
        assert(zqnn_test_accel_runtime()->config_version == 1);
    }
    puts("10 disconnect-during-job/reconnect cases with fresh valid inference: PASS");
}

static void test_stop_timeout_keeps_session(void) {
    uint8_t small[256];
    uint8_t visual[ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES];
    zqnn_header_t h;
    zqnn_test_init(1000);
    zqnn_test_connect(true);
    zqnn_test_temporal_fast_mode();
    size_t n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST,
                           81, 0, 0, 1, (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(small, n));
    assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
    const uint64_t session = h.session_id;
    n = make_visual(visual, 255, session, 1, 1);
    assert(zqnn_net_feed(visual, n));
    n = make_packet(small, sizeof(small), ZQNN_MSG_STOP_REQUEST,
                    82, session, 0, 1, (const uint8_t *)"{}", 2);
    assert(zqnn_net_feed(small, n));
    assert(drain_type(ZQNN_MSG_STOP_ACCEPTED, NULL) == 1);
    /* Existing timeout recovery clears the active session before STOP finishes. */
    zqnn_test_step(100000);
    assert(drain_type(ZQNN_MSG_STOP_COMPLETED, &h) == 1);
    assert(h.session_id == session && h.request_id == 82);
    assert(strcmp(zqnn_test_state(), "READY") == 0);
    assert(zqnn_test_inflight() == 0 && zqnn_test_session_id() == 0);
    assert(!zqnn_test_accel_runtime()->draining);
    n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST,
                    83, 0, 0, 1, (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(small, n));
    assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
    assert(h.session_id && h.session_id != session);
    n = make_visual(visual, 255, h.session_id, 1, 1);
    assert(zqnn_net_feed(visual, n));
    zqnn_test_step(102000);
    assert(drain_type(ZQNN_MSG_APPLICATION_RESULT, NULL) == 1);
}

static void assert_fault_messages(uint64_t old_session, const char *state, unsigned expected_errors) {
    uint8_t packet[ZQNN_TX_PACKET_BYTES];
    size_t bytes;
    unsigned errors = 0, events = 0;
    while (zqnn_net_pop_tx(packet, sizeof(packet), &bytes)) {
        zqnn_header_t h;
        assert(zqnn_header_decode(packet, &h));
        assert(bytes < sizeof(packet)); packet[bytes] = 0;
        const char *body = (const char *)packet + ZQNN_HEADER_BYTES;
        assert(h.message_type != ZQNN_MSG_APPLICATION_RESULT);
        if (h.message_type == ZQNN_MSG_RESULT_INVALID) {
            assert(h.session_id == old_session && h.frame_id == 1);
            assert(strstr(body, "\"validity\":\"ERROR\""));
            ++errors;
        }
        if (h.message_type == ZQNN_MSG_ERROR_EVENT) {
            assert(strstr(body, state)); ++events;
        }
    }
    assert(errors == expected_errors && events == 1);
}

static uint64_t start_test_session(uint64_t request) {
    uint8_t packet[256]; zqnn_header_t h;
    size_t n = make_packet(packet, sizeof(packet), ZQNN_MSG_START_REQUEST,
                           request, 0, 0, 1, (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(packet, n));
    assert(drain_type(ZQNN_MSG_START_ACCEPTED, &h) == 1);
    return h.session_id;
}

static void test_accelerator_recovery_matrix(void) {
    uint8_t visual[ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES];
    for (unsigned scenario = 0; scenario < 7; ++scenario) {
        zqnn_header_t h;
        zqnn_test_init(10000); zqnn_test_connect(true); zqnn_test_temporal_fast_mode();
        const uint64_t old_session = start_test_session(100);
        zqnn_accel_runtime_t *rt = zqnn_test_accel_runtime();
        if (scenario == 0) rt->test_start_failure = ZQNN_ACCEL_ERR_DMA;
        size_t n = make_visual(visual, 255, old_session, 1, 1);
        assert(zqnn_net_feed(visual, n));
        if (scenario != 0) {
            assert(zqnn_test_inflight() == 1);
            if (scenario == 2) zqnn_test_step(100000); /* Actual timeout path. */
            else {
                rt->state = ZQNN_ACCEL_FAULT; rt->config_loaded = false; rt->draining = true;
                if (scenario == 6) memset(rt->slots, 0, sizeof(rt->slots)); /* FAULT without completion. */
                else {
                    rt->slots[0].state = ZQNN_BUF_PS_RESULT_READY;
                    rt->slots[0].completion_status = scenario == 3 ? ZQNN_ACCEL_ERR_OUTPUT :
                        scenario == 4 ? ZQNN_ACCEL_ERR_CONFIG : scenario == 5 ? ZQNN_ACCEL_OK : ZQNN_ACCEL_ERR_DMA;
                    rt->slots[0].error_flags = 32;
                }
                zqnn_test_step(12000);
            }
        }
        assert_fault_messages(old_session, "READY", 1);
        assert(strcmp(zqnn_test_state(), "READY") == 0 && zqnn_test_session_id() == 0);
        assert(zqnn_test_inflight() == 0 && zqnn_test_recovery_count() == 1);
        assert(rt->config_loaded && rt->config_version == 1 && !rt->draining);
        const uint64_t session = start_test_session(101);
        assert(session && session != old_session);
        n = make_visual(visual, 255, session, 1, 1);
        assert(zqnn_net_feed(visual, n) && zqnn_test_inflight() == 1);
        zqnn_accel_completion_t stale;
        memset(&stale, 0, sizeof(stale)); stale.job_id = 1;
        stale.status = ZQNN_ACCEL_OK; stale.output_bytes = sizeof(stale.logits);
        const uint32_t mismatches = zqnn_test_job_mismatch();
        zqnn_test_inject_completion(&stale, 100500);
        assert(zqnn_test_job_mismatch() == mismatches + 1 && zqnn_test_inflight() == 1);
        assert(drain_type(ZQNN_MSG_APPLICATION_RESULT, NULL) == 0);
        zqnn_test_step(scenario == 2 ? 102000 : 14000);
        assert(drain_type(ZQNN_MSG_APPLICATION_RESULT, &h) == 1);
        assert(h.session_id == session && h.frame_id == 1 && zqnn_test_recovery_count() == 1);
    }
    puts("7 supervisor fault/recovery cases, QCFG reload and stale-completion rejection: PASS");
}

static void test_recovery_failure_stays_error(void) {
    uint8_t visual[ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES];
    uint8_t packet[256];
    for (unsigned scenario = 0; scenario < 2; ++scenario) {
        zqnn_test_init(10000); zqnn_test_connect(true);
        const uint64_t session = start_test_session(110);
        zqnn_accel_runtime_t *rt = zqnn_test_accel_runtime();
        rt->test_reset_failure = scenario == 0;
        rt->test_config_failure = scenario == 1;
        size_t n = make_visual(visual, 255, session, 1, 1);
        assert(zqnn_net_feed(visual, n));
        rt->state = ZQNN_ACCEL_FAULT;
        rt->slots[0].state = ZQNN_BUF_PS_RESULT_READY;
        rt->slots[0].completion_status = ZQNN_ACCEL_ERR_DMA;
        zqnn_test_step(12000);
        assert_fault_messages(session, "ERROR", 1);
        assert(strcmp(zqnn_test_state(), "ERROR") == 0 && zqnn_test_session_id() == 0);
        assert(zqnn_test_inflight() == 0 && !rt->config_loaded && rt->draining);
        assert(zqnn_accel_available_slots(rt) == 0 && zqnn_test_recovery_count() == 1);
        n = make_packet(packet, sizeof(packet), ZQNN_MSG_START_REQUEST,
                        111, 0, 0, 1, (const uint8_t *)"{\"config_version\":1}", 20);
        assert(zqnn_net_feed(packet, n));
        assert(drain_type(ZQNN_MSG_START_REJECTED, NULL) == 1);
        zqnn_test_step(14000);
        assert(zqnn_test_recovery_count() == 1 && drain_type(ZQNN_MSG_APPLICATION_RESULT, NULL) == 0);
    }
    puts("Reset/reload failure stays ERROR with zero credit and no automatic retry loop: PASS");
}

int main(void) {
    test_header_and_parser();
    test_temporal();
    test_accel_stub();
    test_queue_full();
    test_large_coalesced_stream();
    test_integrated_pipeline();
    test_stop_inflight_and_mismatch();
    test_finish_drain_guards();
    test_start_rejects_unready_accelerator();
    test_stop_cannot_resume_fault();
    test_repeated_stop_start();
    test_reconnect_during_job();
    test_stop_timeout_keeps_session();
    test_accelerator_recovery_matrix();
    test_recovery_failure_stays_error();
    puts("Stage 2 host tests: PASS");
    return 0;
}
