#ifndef ZQNN_QNN_CORE_HPP
#define ZQNN_QNN_CORE_HPP

#include <stddef.h>
#include <stdint.h>

#ifndef QNN_PAR_MAC
#define QNN_PAR_MAC 16
#endif

#define QNN_INPUT_W 64
#define QNN_INPUT_H 64
#define QNN_INPUT_C 3
#define QNN_INPUT_BYTES (QNN_INPUT_W * QNN_INPUT_H * QNN_INPUT_C)
#define QNN_OUTPUT_CLASSES 3
#define QNN_OUTPUT_BYTES (QNN_OUTPUT_CLASSES * 4)
#define QNN_CONFIG_FORMAT_VERSION 1u
#define QNN_CONFIG_HEADER_BYTES 32u
#define QNN_LAYER_DESC_BYTES 32u
#define QNN_CONFIG_LAYER_COUNT 4u
#define QNN_CONFIG_PREFIX_BYTES (QNN_CONFIG_HEADER_BYTES + QNN_LAYER_DESC_BYTES * QNN_CONFIG_LAYER_COUNT)
#define QNN_MAX_CONFIG_BYTES 32768u
#define QNN_EXPECTED_CONFIG_BYTES 24284u
#define QNN_HW_VERSION 0x00010000u

#define QNN_CONV1_W_BYTES (16u * 3u * 3u * 3u)
#define QNN_CONV2_W_BYTES (32u * 3u * 3u * 16u)
#define QNN_CONV3_W_BYTES (64u * 3u * 3u * 32u)
#define QNN_FC_W_BYTES    (3u * 64u)

enum qnn_status_code {
    QNN_STATUS_OK = 0,
    QNN_STATUS_NOT_CONFIGURED = 1,
    QNN_STATUS_BUSY = 2,
    QNN_STATUS_ILLEGAL_COMMAND = 3,
    QNN_STATUS_SIZE_MISMATCH = 4,
    QNN_STATUS_UNSUPPORTED_CONFIG = 5,
    QNN_STATUS_STREAM_ERROR = 6,
    QNN_STATUS_CONFIG_CRC = 7,
    QNN_STATUS_INTERNAL = 8
};

enum qnn_command {
    QNN_CMD_LOOPBACK = 1,
    QNN_CMD_LOAD_CONFIG = 2,
    QNN_CMD_INFER = 3,
    QNN_CMD_SOFT_RESET = 4
};

enum qnn_layer_op {
    QNN_OP_CONV_POOL = 1,
    QNN_OP_FC = 2
};

enum qnn_layer_flags {
    QNN_FLAG_RELU = 1u << 0,
    QNN_FLAG_POOL2 = 1u << 1
};

typedef struct {
    uint32_t op;
    uint16_t in_h;
    uint16_t in_w;
    uint16_t in_c;
    uint16_t out_c;
    uint16_t kernel;
    uint16_t flags;
    uint32_t weight_bytes;
    uint32_t bias_count;
    int32_t multiplier;
    int32_t shift;
} qnn_layer_desc_t;

typedef struct {
    int8_t conv1_w[QNN_CONV1_W_BYTES];
    int32_t conv1_b[16];
    int8_t conv2_w[QNN_CONV2_W_BYTES];
    int32_t conv2_b[32];
    int8_t conv3_w[QNN_CONV3_W_BYTES];
    int32_t conv3_b[64];
    int8_t fc_w[QNN_FC_W_BYTES];
    int32_t fc_b[QNN_OUTPUT_CLASSES];
    int32_t multiplier[QNN_CONFIG_LAYER_COUNT];
    int32_t shift[QNN_CONFIG_LAYER_COUNT];
    uint32_t config_version;
    uint8_t configured;
} qnn_core_state_t;

uint32_t qnn_crc32(const uint8_t *data, size_t bytes);
void qnn_core_reset(qnn_core_state_t *state);
int qnn_core_load_config(qnn_core_state_t *state, const uint8_t *blob, size_t bytes,
                         uint32_t requested_config_version);
int qnn_core_infer(const qnn_core_state_t *state, const int8_t input[QNN_INPUT_BYTES],
                   int32_t output[QNN_OUTPUT_CLASSES], uint32_t *work_cycles);
int qnn_core_first_layer(const qnn_core_state_t *state, const int8_t input[QNN_INPUT_BYTES],
                         int8_t output[32 * 32 * 16]);

#endif
