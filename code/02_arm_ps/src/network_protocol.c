#include "network_protocol.h"

#include <stdio.h>
#include <string.h>

#ifdef ZQNN_PLATFORM_VITIS
#include "lwip/tcp.h"
#endif

typedef struct {
    uint16_t length;
    uint8_t data[ZQNN_TX_PACKET_BYTES];
} tx_packet_t;

typedef struct {
    tx_packet_t items[ZQNN_TX_QUEUE_DEPTH];
    uint8_t head;
    uint8_t tail;
    uint8_t count;
} tx_ring_t;

static zqnn_message_handler_fn g_on_message;
static zqnn_connection_handler_fn g_on_connection;
static void *g_callback_ctx;
static uint8_t g_rx[ZQNN_HEADER_BYTES + ZQNN_MAX_PAYLOAD_BYTES];
static size_t g_rx_used;
static tx_ring_t g_high;
static tx_ring_t g_status;
static tx_ring_t g_normal;
static uint64_t g_tx_sequence;
static size_t g_tx_high_water;
static bool g_tx_failed;
static uint32_t g_tx_failures;

#ifdef ZQNN_PLATFORM_VITIS
static struct tcp_pcb *g_listen_pcb;
static struct tcp_pcb *g_client_pcb;
#endif

static uint16_t read_be16(const uint8_t *p) {
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static uint32_t read_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static uint64_t read_be64(const uint8_t *p) {
    return ((uint64_t)read_be32(p) << 32) | read_be32(p + 4);
}

static void write_be16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v >> 8); p[1] = (uint8_t)v;
}

static void write_be32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v;
}

static void write_be64(uint8_t *p, uint64_t v) {
    write_be32(p, (uint32_t)(v >> 32));
    write_be32(p + 4, (uint32_t)v);
}

uint32_t zqnn_crc32(const uint8_t *data, size_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    size_t i;
    for (i = 0; i < len; ++i) {
        uint32_t x = (crc ^ data[i]) & 0xFFu;
        unsigned bit;
        for (bit = 0; bit < 8; ++bit)
            x = (x >> 1) ^ ((x & 1u) ? 0xEDB88320u : 0u);
        crc = (crc >> 8) ^ x;
    }
    return crc ^ 0xFFFFFFFFu;
}

bool zqnn_header_encode(const zqnn_header_t *h, uint8_t out[ZQNN_HEADER_BYTES]) {
    if (!h || !out || h->payload_length > ZQNN_MAX_PAYLOAD_BYTES) return false;
    write_be32(out + 0, ZQNN_MAGIC_U32);
    out[4] = h->version_major;
    out[5] = h->version_minor;
    write_be16(out + 6, ZQNN_HEADER_BYTES);
    write_be16(out + 8, h->message_type);
    write_be16(out + 10, h->flags);
    write_be32(out + 12, h->payload_length);
    write_be64(out + 16, h->sequence_number);
    write_be64(out + 24, h->request_id);
    write_be64(out + 32, h->session_id);
    write_be64(out + 40, h->frame_id);
    write_be64(out + 48, h->timestamp_us);
    write_be32(out + 56, h->config_version);
    write_be32(out + 60, h->payload_crc32);
    return true;
}

bool zqnn_header_decode(const uint8_t in[ZQNN_HEADER_BYTES], zqnn_header_t *h) {
    if (!in || !h) return false;
    if (read_be32(in) != ZQNN_MAGIC_U32 || read_be16(in + 6) != ZQNN_HEADER_BYTES)
        return false;
    if (in[4] != ZQNN_VERSION_MAJOR || in[5] != ZQNN_VERSION_MINOR)
        return false;
    h->version_major = in[4]; h->version_minor = in[5];
    h->message_type = read_be16(in + 8);
    h->flags = read_be16(in + 10);
    h->payload_length = read_be32(in + 12);
    if (h->payload_length > ZQNN_MAX_PAYLOAD_BYTES) return false;
    h->sequence_number = read_be64(in + 16);
    h->request_id = read_be64(in + 24);
    h->session_id = read_be64(in + 32);
    h->frame_id = read_be64(in + 40);
    h->timestamp_us = read_be64(in + 48);
    h->config_version = read_be32(in + 56);
    h->payload_crc32 = read_be32(in + 60);
    return true;
}

bool zqnn_visual_decode(const uint8_t *payload, size_t len,
                        zqnn_visual_meta_t *m, const uint8_t **pixels) {
    if (!payload || !m || !pixels || len < ZQNN_VISUAL_META_BYTES) return false;
    if (read_be16(payload + 0) != 1u || read_be16(payload + 2) != ZQNN_VISUAL_META_BYTES)
        return false;
    m->version = read_be16(payload + 0);
    m->width = read_be16(payload + 4);
    m->height = read_be16(payload + 6);
    m->channels = payload[8];
    m->pixel_format = payload[9];
    m->layout = payload[10];
    m->roi_type = payload[11];
    m->quality = payload[12];
    m->roi_x = read_be16(payload + 16);
    m->roi_y = read_be16(payload + 18);
    m->roi_w = read_be16(payload + 20);
    m->roi_h = read_be16(payload + 22);
    m->pixel_bytes = read_be32(payload + 24);
    if (m->pixel_bytes != len - ZQNN_VISUAL_META_BYTES) return false;
    *pixels = payload + ZQNN_VISUAL_META_BYTES;
    return true;
}

static bool ring_push(tx_ring_t *r, const uint8_t *data, size_t len) {
    if (r->count >= ZQNN_TX_QUEUE_DEPTH || len > ZQNN_TX_PACKET_BYTES) return false;
    r->items[r->tail].length = (uint16_t)len;
    memcpy(r->items[r->tail].data, data, len);
    r->tail = (uint8_t)((r->tail + 1u) % ZQNN_TX_QUEUE_DEPTH);
    ++r->count;
    if (zqnn_net_tx_depth() > g_tx_high_water) g_tx_high_water = zqnn_net_tx_depth();
    return true;
}

static tx_packet_t *ring_peek(tx_ring_t *r) {
    return r->count ? &r->items[r->head] : NULL;
}

static void ring_drop(tx_ring_t *r) {
    if (!r->count) return;
    r->head = (uint8_t)((r->head + 1u) % ZQNN_TX_QUEUE_DEPTH);
    --r->count;
}

static void clear_tx_queues(void) {
    memset(&g_high, 0, sizeof(g_high));
    memset(&g_status, 0, sizeof(g_status));
    memset(&g_normal, 0, sizeof(g_normal));
    g_tx_failed = false;
}

void zqnn_net_init(zqnn_message_handler_fn on_message,
                   zqnn_connection_handler_fn on_connection,
                   void *ctx) {
    g_on_message = on_message;
    g_on_connection = on_connection;
    g_callback_ctx = ctx;
    g_rx_used = 0;
    clear_tx_queues();
    g_tx_sequence = 0;
    g_tx_high_water = 0;
    g_tx_failures = 0;
}

void zqnn_net_reset_parser(void) { g_rx_used = 0; }

bool zqnn_net_feed(const uint8_t *data, size_t len) {
    if (!data && len) return false;
    while (len) {
        zqnn_header_t h;
        zqnn_message_t msg;
        size_t total = ZQNN_HEADER_BYTES, take;
        if (g_rx_used >= ZQNN_HEADER_BYTES) {
            if (!zqnn_header_decode(g_rx, &h)) { g_rx_used = 0; return false; }
            total += h.payload_length;
        }
        take = total - g_rx_used;
        if (take > len) take = len;
        memcpy(g_rx + g_rx_used, data, take);
        g_rx_used += take; data += take; len -= take;
        if (g_rx_used < ZQNN_HEADER_BYTES) continue;
        if (!zqnn_header_decode(g_rx, &h)) { g_rx_used = 0; return false; }
        total = ZQNN_HEADER_BYTES + (size_t)h.payload_length;
        if (g_rx_used < total) continue;
        if (zqnn_crc32(g_rx + ZQNN_HEADER_BYTES, h.payload_length) != h.payload_crc32) {
            g_rx_used = 0; return false;
        }
        msg.header = h;
        msg.payload = g_rx + ZQNN_HEADER_BYTES;
        if (g_on_message) g_on_message(&msg, g_callback_ctx);
        g_rx_used = 0;
        if (g_tx_failed) return false;
    }
    return true;
}

bool zqnn_net_queue_json(uint16_t type, uint8_t priority,
                         uint64_t request_id, uint64_t session_id,
                         uint64_t frame_id, uint32_t config_version,
                         uint64_t timestamp_us, const char *json) {
    uint8_t packet[ZQNN_TX_PACKET_BYTES];
    zqnn_header_t h;
    size_t n = json ? strlen(json) : 0;
    if (n + ZQNN_HEADER_BYTES > sizeof(packet) || n > ZQNN_MAX_PAYLOAD_BYTES) return false;
    memset(&h, 0, sizeof(h));
    h.version_major = ZQNN_VERSION_MAJOR;
    h.version_minor = ZQNN_VERSION_MINOR;
    h.message_type = type;
    h.payload_length = (uint32_t)n;
    h.sequence_number = ++g_tx_sequence;
    h.request_id = request_id;
    h.session_id = session_id;
    h.frame_id = frame_id;
    h.timestamp_us = timestamp_us;
    h.config_version = config_version;
    h.payload_crc32 = zqnn_crc32((const uint8_t *)json, n);
    if (!zqnn_header_encode(&h, packet)) return false;
    if (n) memcpy(packet + ZQNN_HEADER_BYTES, json, n);
    /* Replace pending snapshots; they must never occupy command response slots. */
    bool snapshot = type == ZQNN_MSG_FLOW_CONTROL || type == ZQNN_MSG_HEALTH_STATUS ||
                    type == ZQNN_MSG_SESSION_STATE || type == ZQNN_MSG_HEARTBEAT_ACK;
    tx_ring_t *ring = snapshot ? &g_status :
        ((priority <= 1u || type == ZQNN_MSG_CONFIG_RESPONSE) ? &g_high : &g_normal);
    if (snapshot) {
        unsigned i;
        for (i = 0; i < ring->count; ++i) {
            tx_packet_t *old = &ring->items[(ring->head + i) % ZQNN_TX_QUEUE_DEPTH];
            if (read_be16(old->data + 8) == type) {
                old->length = (uint16_t)(n + ZQNN_HEADER_BYTES);
                memcpy(old->data, packet, old->length);
                return true;
            }
        }
    }
    if (ring_push(ring, packet, n + ZQNN_HEADER_BYTES)) return true;
    ++g_tx_failures;
    /* A lost response/result makes the session ambiguous: terminate transport. */
    if (!snapshot) g_tx_failed = true;
    return false;
}

bool zqnn_net_queue_flow_control(const char *state, uint32_t available_slots,
                                 uint32_t max_inflight, uint32_t recommended_fps,
                                 uint64_t timestamp_us) {
    char json[192];
    int n = snprintf(json, sizeof(json),
                     "{\"state\":\"%s\",\"available_slots\":%lu,\"max_inflight\":%lu,\"recommended_fps\":%lu}",
                     state ? state : "IDLE", (unsigned long)available_slots,
                     (unsigned long)max_inflight, (unsigned long)recommended_fps);
    return n > 0 && (size_t)n < sizeof(json) &&
           zqnn_net_queue_json(ZQNN_MSG_FLOW_CONTROL, 1, 0, 0, 0, 0, timestamp_us, json);
}

size_t zqnn_net_tx_depth(void) { return (size_t)g_high.count + g_status.count + g_normal.count; }
size_t zqnn_net_tx_high_water(void) { return g_tx_high_water; }
bool zqnn_net_tx_failed(void) { return g_tx_failed; }
uint32_t zqnn_net_tx_failures(void) { return g_tx_failures; }

static tx_ring_t *next_tx_ring(void) {
    return g_high.count ? &g_high : (g_status.count ? &g_status : &g_normal);
}

bool zqnn_net_pop_tx(uint8_t *out, size_t capacity, size_t *length) {
    tx_ring_t *r = next_tx_ring();
    tx_packet_t *p = ring_peek(r);
    if (!p || !out || capacity < p->length) return false;
    memcpy(out, p->data, p->length);
    if (length) *length = p->length;
    ring_drop(r);
    return true;
}

bool zqnn_json_get_u32(const uint8_t *json, size_t len, const char *key, uint32_t *value) {
    char needle[64];
    size_t klen, i;
    if (!json || !key || !value) return false;
    klen = strlen(key);
    if (klen + 3u >= sizeof(needle)) return false;
    needle[0] = '"'; memcpy(needle + 1, key, klen); needle[klen + 1] = '"'; needle[klen + 2] = 0;
    for (i = 0; i + klen + 2u < len; ++i) {
        size_t j, pos;
        uint64_t v = 0;
        if (memcmp(json + i, needle, klen + 2u) != 0) continue;
        pos = i + klen + 2u;
        while (pos < len && (json[pos] == ' ' || json[pos] == '\t' || json[pos] == '\r' || json[pos] == '\n')) ++pos;
        if (pos >= len || json[pos++] != ':') continue;
        while (pos < len && (json[pos] == ' ' || json[pos] == '\t')) ++pos;
        j = pos;
        while (j < len && json[j] >= '0' && json[j] <= '9') {
            v = v * 10u + (uint64_t)(json[j] - '0');
            if (v > 0xFFFFFFFFull) return false;
            ++j;
        }
        if (j == pos) return false;
        *value = (uint32_t)v;
        return true;
    }
    return false;
}

#ifdef ZQNN_PLATFORM_VITIS
static err_t send_queued(struct tcp_pcb *pcb) {
    for (;;) {
        tx_ring_t *r = next_tx_ring();
        tx_packet_t *p = ring_peek(r);
        err_t err;
        if (!p) break;
        if (tcp_sndbuf(pcb) < p->length) break;
        err = tcp_write(pcb, p->data, p->length, TCP_WRITE_FLAG_COPY);
        if (err == ERR_MEM) break;
        if (err != ERR_OK) return err;
        ring_drop(r);
    }
    return tcp_output(pcb);
}

static void client_gone(void) {
    g_client_pcb = NULL;
    zqnn_net_reset_parser();
    if (g_on_connection) g_on_connection(false, g_callback_ctx);
}

static void net_err(void *arg, err_t err) {
    (void)err;
    if (arg == g_client_pcb) client_gone();
}

static void abort_client(struct tcp_pcb *pcb) {
    tcp_recv(pcb, NULL); tcp_sent(pcb, NULL); tcp_err(pcb, NULL); tcp_arg(pcb, NULL);
    tcp_abort(pcb);
    client_gone();
}

static err_t net_sent(void *arg, struct tcp_pcb *pcb, u16_t len) {
    (void)arg; (void)len;
    err_t err = send_queued(pcb);
    if (err == ERR_OK || err == ERR_MEM) return ERR_OK;
    abort_client(pcb);
    return ERR_ABRT;
}

static err_t net_recv(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t err) {
    struct pbuf *q;
    (void)arg;
    if (!p) {
        tcp_recv(pcb, NULL); tcp_sent(pcb, NULL); tcp_err(pcb, NULL); tcp_arg(pcb, NULL);
        err = tcp_close(pcb);
        if (err != ERR_OK) tcp_abort(pcb);
        client_gone();
        return err == ERR_OK ? ERR_OK : ERR_ABRT;
    }
    if (err != ERR_OK) { pbuf_free(p); abort_client(pcb); return ERR_ABRT; }
    for (q = p; q; q = q->next) {
        if (!zqnn_net_feed((const uint8_t *)q->payload, q->len)) {
            pbuf_free(p);
            abort_client(pcb);
            return ERR_ABRT;
        }
    }
    tcp_recved(pcb, p->tot_len);
    pbuf_free(p);
    err = send_queued(pcb);
    if (err == ERR_OK || err == ERR_MEM) return ERR_OK;
    abort_client(pcb); return ERR_ABRT;
}

static err_t net_accept(void *arg, struct tcp_pcb *newpcb, err_t err) {
    (void)arg;
    if (err != ERR_OK) return err;
    if (g_client_pcb) { tcp_abort(newpcb); return ERR_ABRT; }
    g_client_pcb = newpcb;
    tcp_arg(newpcb, newpcb);
    tcp_nagle_disable(newpcb);
#ifdef SOF_KEEPALIVE
    ip_set_option(newpcb, SOF_KEEPALIVE);
#endif
    tcp_recv(newpcb, net_recv);
    tcp_sent(newpcb, net_sent);
    tcp_err(newpcb, net_err);
    zqnn_net_reset_parser();
    /* Responses queued for a prior client/session must never cross a reconnect. */
    clear_tx_queues();
    if (g_on_connection) g_on_connection(true, g_callback_ctx);
    return ERR_OK;
}

bool zqnn_net_listen(uint16_t port) {
    struct tcp_pcb *pcb = tcp_new_ip_type(IPADDR_TYPE_V4);
    err_t err;
    if (!pcb) return false;
    err = tcp_bind(pcb, IP_ANY_TYPE, port);
    if (err != ERR_OK) { tcp_close(pcb); return false; }
    g_listen_pcb = tcp_listen_with_backlog(pcb, 1);
    if (!g_listen_pcb) { tcp_close(pcb); return false; }
    tcp_accept(g_listen_pcb, net_accept);
    return true;
}

void zqnn_net_poll(void) {
    if (g_client_pcb) {
        err_t err = g_tx_failed ? ERR_ABRT : send_queued(g_client_pcb);
        if (err != ERR_OK && err != ERR_MEM) zqnn_net_close_client();
    }
}
bool zqnn_net_client_connected(void) { return g_client_pcb != NULL; }
void zqnn_net_close_client(void) {
    struct tcp_pcb *pcb = g_client_pcb;
    if (!pcb) return;
    g_client_pcb = NULL;
    tcp_recv(pcb, NULL); tcp_sent(pcb, NULL); tcp_err(pcb, NULL);
    if (tcp_close(pcb) != ERR_OK) tcp_abort(pcb);
    zqnn_net_reset_parser();
    if (g_on_connection) g_on_connection(false, g_callback_ctx);
}
#endif
