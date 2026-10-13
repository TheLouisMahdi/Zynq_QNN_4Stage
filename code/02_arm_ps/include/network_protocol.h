#ifndef ZQNN_NETWORK_PROTOCOL_H
#define ZQNN_NETWORK_PROTOCOL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "app_config.h"

#define ZQNN_MAGIC_U32 0x5A514E4Eu /* "ZQNN" */
#define ZQNN_VERSION_MAJOR 1u
#define ZQNN_VERSION_MINOR 0u
#define ZQNN_HEADER_BYTES 64u

/* Numeric IDs are frozen to match 01_host/app/host_protocol.py. */
typedef enum {
    ZQNN_MSG_HELLO              = 0x0001,
    ZQNN_MSG_HELLO_ACK          = 0x0002,
    ZQNN_MSG_HEARTBEAT          = 0x0003,
    ZQNN_MSG_HEARTBEAT_ACK      = 0x0004,
    ZQNN_MSG_FLOW_CONTROL       = 0x0005,
    ZQNN_MSG_PROTOCOL_ERROR     = 0x0006,
    ZQNN_MSG_GOODBYE            = 0x0007,
    ZQNN_MSG_START_REQUEST      = 0x0101,
    ZQNN_MSG_START_ACCEPTED     = 0x0102,
    ZQNN_MSG_START_REJECTED     = 0x0103,
    ZQNN_MSG_STOP_REQUEST       = 0x0104,
    ZQNN_MSG_STOP_ACCEPTED      = 0x0105,
    ZQNN_MSG_STOP_COMPLETED     = 0x0106,
    ZQNN_MSG_STOP_FAILED        = 0x0107,
    ZQNN_MSG_SESSION_STATE      = 0x0108,
    ZQNN_MSG_CONFIG_QUERY       = 0x0110,
    ZQNN_MSG_CONFIG_SET         = 0x0111,
    ZQNN_MSG_CONFIG_RESPONSE    = 0x0112,
    ZQNN_MSG_VISUAL_SAMPLE      = 0x0201,
    ZQNN_MSG_FRAME_REJECTED     = 0x0202,
    ZQNN_MSG_APPLICATION_RESULT = 0x0203,
    ZQNN_MSG_RESULT_INVALID     = 0x0204,
    ZQNN_MSG_PERFORMANCE_REPORT = 0x0301,
    ZQNN_MSG_HEALTH_STATUS      = 0x0302,
    ZQNN_MSG_WARNING_EVENT      = 0x0303,
    ZQNN_MSG_ERROR_EVENT        = 0x0304
} zqnn_message_type_t;

typedef struct {
    uint8_t version_major;
    uint8_t version_minor;
    uint16_t message_type;
    uint16_t flags;
    uint32_t payload_length;
    uint64_t sequence_number;
    uint64_t request_id;
    uint64_t session_id;
    uint64_t frame_id;
    uint64_t timestamp_us;
    uint32_t config_version;
    uint32_t payload_crc32;
} zqnn_header_t;

typedef struct {
    zqnn_header_t header;
    const uint8_t *payload;
} zqnn_message_t;

typedef struct {
    uint16_t version;
    uint16_t width;
    uint16_t height;
    uint8_t channels;
    uint8_t pixel_format;
    uint8_t layout;
    uint8_t roi_type;
    uint8_t quality;
    uint16_t roi_x;
    uint16_t roi_y;
    uint16_t roi_w;
    uint16_t roi_h;
    uint32_t pixel_bytes;
} zqnn_visual_meta_t;

typedef void (*zqnn_message_handler_fn)(const zqnn_message_t *msg, void *ctx);
typedef void (*zqnn_connection_handler_fn)(bool connected, void *ctx);

void zqnn_net_init(zqnn_message_handler_fn on_message,
                   zqnn_connection_handler_fn on_connection,
                   void *ctx);
void zqnn_net_reset_parser(void);
bool zqnn_net_feed(const uint8_t *data, size_t len);

uint32_t zqnn_crc32(const uint8_t *data, size_t len);
bool zqnn_header_encode(const zqnn_header_t *header, uint8_t out[ZQNN_HEADER_BYTES]);
bool zqnn_header_decode(const uint8_t in[ZQNN_HEADER_BYTES], zqnn_header_t *header);
bool zqnn_visual_decode(const uint8_t *payload, size_t len,
                        zqnn_visual_meta_t *meta, const uint8_t **pixels);

bool zqnn_net_queue_json(uint16_t type, uint8_t priority,
                         uint64_t request_id, uint64_t session_id,
                         uint64_t frame_id, uint32_t config_version,
                         uint64_t timestamp_us, const char *json);
bool zqnn_net_queue_flow_control(const char *state, uint32_t available_slots,
                                 uint32_t max_inflight, uint32_t recommended_fps,
                                 uint64_t timestamp_us);
size_t zqnn_net_tx_depth(void);
size_t zqnn_net_tx_high_water(void);
bool zqnn_net_tx_failed(void);
uint32_t zqnn_net_tx_failures(void);

/* Test/portable drain. Vitis transport uses the same queue internally. */
bool zqnn_net_pop_tx(uint8_t *out, size_t capacity, size_t *length);

bool zqnn_json_get_u32(const uint8_t *json, size_t len, const char *key, uint32_t *value);

#ifdef ZQNN_PLATFORM_VITIS
bool zqnn_net_listen(uint16_t port);
void zqnn_net_poll(void);
bool zqnn_net_client_connected(void);
void zqnn_net_close_client(void);
#endif

#endif
