#include "qnn_core.hpp"

#include <string.h>

static uint16_t rd16(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t rd32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int32_t rdi32(const uint8_t *p) {
    return (int32_t)rd32(p);
}

uint32_t qnn_crc32(const uint8_t *data, size_t bytes) {
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < bytes; ++i) {
        crc ^= data[i];
        for (unsigned b = 0; b < 8; ++b)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return crc ^ 0xFFFFFFFFu;
}

void qnn_core_reset(qnn_core_state_t *state) {
    if (state) memset(state, 0, sizeof(*state));
}

static qnn_layer_desc_t read_desc(const uint8_t *p) {
    qnn_layer_desc_t d;
    d.op = rd32(p + 0);
    d.in_h = rd16(p + 4);
    d.in_w = rd16(p + 6);
    d.in_c = rd16(p + 8);
    d.out_c = rd16(p + 10);
    d.kernel = rd16(p + 12);
    d.flags = rd16(p + 14);
    d.weight_bytes = rd32(p + 16);
    d.bias_count = rd32(p + 20);
    d.multiplier = rdi32(p + 24);
    d.shift = rdi32(p + 28);
    return d;
}

static int desc_matches(const qnn_layer_desc_t *d, uint32_t op,
                        uint16_t h, uint16_t w, uint16_t cin, uint16_t cout,
                        uint16_t kernel, uint16_t flags,
                        uint32_t weight_bytes, uint32_t bias_count) {
    return d->op == op && d->in_h == h && d->in_w == w && d->in_c == cin &&
           d->out_c == cout && d->kernel == kernel && d->flags == flags &&
           d->weight_bytes == weight_bytes && d->bias_count == bias_count &&
           d->shift >= -31 && d->shift <= 62;
}

static void copy_bias(int32_t *dst, const uint8_t *src, unsigned count) {
    for (unsigned i = 0; i < count; ++i) dst[i] = rdi32(src + i * 4u);
}

int qnn_core_load_config(qnn_core_state_t *state, const uint8_t *blob, size_t bytes,
                         uint32_t requested_config_version) {
    if (!state || !blob || bytes != QNN_EXPECTED_CONFIG_BYTES || bytes > QNN_MAX_CONFIG_BYTES)
        return QNN_STATUS_SIZE_MISMATCH;
    if (blob[0] != 'Q' || blob[1] != 'C' || blob[2] != 'F' || blob[3] != 'G')
        return QNN_STATUS_UNSUPPORTED_CONFIG;
    if (rd16(blob + 4) != QNN_CONFIG_FORMAT_VERSION || rd16(blob + 6) != QNN_LAYER_DESC_BYTES ||
        rd32(blob + 12) != bytes || rd32(blob + 20) != QNN_CONFIG_LAYER_COUNT)
        return QNN_STATUS_UNSUPPORTED_CONFIG;

    const uint32_t config_version = rd32(blob + 8);
    const uint32_t expected_crc = rd32(blob + 16);
    if (config_version == 0 || config_version != requested_config_version)
        return QNN_STATUS_UNSUPPORTED_CONFIG;
    if (qnn_crc32(blob + QNN_CONFIG_HEADER_BYTES, bytes - QNN_CONFIG_HEADER_BYTES) != expected_crc)
        return QNN_STATUS_CONFIG_CRC;

    qnn_layer_desc_t d[QNN_CONFIG_LAYER_COUNT];
    for (unsigned i = 0; i < QNN_CONFIG_LAYER_COUNT; ++i)
        d[i] = read_desc(blob + QNN_CONFIG_HEADER_BYTES + i * QNN_LAYER_DESC_BYTES);

    const uint16_t cp = QNN_FLAG_RELU | QNN_FLAG_POOL2;
    if (!desc_matches(&d[0], QNN_OP_CONV_POOL, 64, 64, 3, 16, 3, cp, QNN_CONV1_W_BYTES, 16) ||
        !desc_matches(&d[1], QNN_OP_CONV_POOL, 32, 32, 16, 32, 3, cp, QNN_CONV2_W_BYTES, 32) ||
        !desc_matches(&d[2], QNN_OP_CONV_POOL, 16, 16, 32, 64, 3, cp, QNN_CONV3_W_BYTES, 64) ||
        !desc_matches(&d[3], QNN_OP_FC, 1, 1, 64, 3, 1, 0, QNN_FC_W_BYTES, 3))
        return QNN_STATUS_UNSUPPORTED_CONFIG;

    size_t off = QNN_CONFIG_PREFIX_BYTES;
#define LOAD_LAYER(W, B, WI, BI, IDX) do { \
    if (off + (WI) + (BI) * 4u > bytes) return QNN_STATUS_SIZE_MISMATCH; \
    memcpy((W), blob + off, (WI)); off += (WI); \
    copy_bias((B), blob + off, (BI)); off += (BI) * 4u; \
    state->multiplier[(IDX)] = d[(IDX)].multiplier; \
    state->shift[(IDX)] = d[(IDX)].shift; \
} while (0)
    LOAD_LAYER(state->conv1_w, state->conv1_b, QNN_CONV1_W_BYTES, 16, 0);
    LOAD_LAYER(state->conv2_w, state->conv2_b, QNN_CONV2_W_BYTES, 32, 1);
    LOAD_LAYER(state->conv3_w, state->conv3_b, QNN_CONV3_W_BYTES, 64, 2);
    LOAD_LAYER(state->fc_w, state->fc_b, QNN_FC_W_BYTES, 3, 3);
#undef LOAD_LAYER
    if (off != bytes) return QNN_STATUS_SIZE_MISMATCH;

    state->config_version = config_version;
    state->configured = 1;
    return QNN_STATUS_OK;
}

static int64_t round_shift(int64_t x, int shift) {
    if (shift <= 0) return x << (-shift);
    const int64_t offset = (int64_t)1 << (shift - 1);
    return x >= 0 ? (x + offset) >> shift : -(((-x) + offset) >> shift);
}

static int8_t requantize(int32_t acc, int32_t multiplier, int shift, int relu) {
    int64_t v = round_shift((int64_t)acc * (int64_t)multiplier, shift);
    if (relu && v < 0) v = 0;
    if (v > 127) v = 127;
    if (v < -128) v = -128;
    return (int8_t)v;
}

static size_t idx3(unsigned y, unsigned x, unsigned c, unsigned w, unsigned channels) {
    return ((size_t)y * w + x) * channels + c;
}

static int8_t input_at(const int8_t *in, int y, int x, unsigned c,
                       unsigned h, unsigned w, unsigned channels) {
    if (y < 0 || x < 0 || y >= (int)h || x >= (int)w) return 0;
    return in[idx3((unsigned)y, (unsigned)x, c, w, channels)];
}

static void conv_relu_pool(const int8_t *in, unsigned h, unsigned w, unsigned cin,
                           const int8_t *weights, const int32_t *bias, unsigned cout,
                           int32_t multiplier, int shift, int8_t *out, uint32_t *work_cycles) {
    const unsigned oh = h / 2u, ow = w / 2u;
    for (unsigned oy = 0; oy < oh; ++oy) {
        for (unsigned ox = 0; ox < ow; ++ox) {
            for (unsigned oc0 = 0; oc0 < cout; oc0 += QNN_PAR_MAC) {
                int8_t maxv[QNN_PAR_MAC];
#pragma HLS ARRAY_PARTITION variable=maxv complete
                for (unsigned lane = 0; lane < QNN_PAR_MAC; ++lane) {
#pragma HLS UNROLL
                    maxv[lane] = -128;
                }
                for (unsigned py = 0; py < 2; ++py) {
                    for (unsigned px = 0; px < 2; ++px) {
                        int32_t acc[QNN_PAR_MAC];
#pragma HLS ARRAY_PARTITION variable=acc complete
                        for (unsigned lane = 0; lane < QNN_PAR_MAC; ++lane) {
#pragma HLS UNROLL
                            unsigned oc = oc0 + lane;
                            acc[lane] = oc < cout ? bias[oc] : 0;
                        }
                        const int cy = (int)(oy * 2u + py);
                        const int cx = (int)(ox * 2u + px);
                        for (unsigned ky = 0; ky < 3; ++ky) {
                            for (unsigned kx = 0; kx < 3; ++kx) {
                                for (unsigned ic = 0; ic < cin; ++ic) {
#pragma HLS PIPELINE II=1
                                    const int8_t xv = input_at(in, cy + (int)ky - 1,
                                                               cx + (int)kx - 1, ic, h, w, cin);
                                    for (unsigned lane = 0; lane < QNN_PAR_MAC; ++lane) {
#pragma HLS UNROLL
                                        const unsigned oc = oc0 + lane;
                                        if (oc < cout) {
                                            const uint32_t wi = (((oc * 3u + ky) * 3u + kx) * cin) + ic;
                                            acc[lane] += (int32_t)xv * (int32_t)weights[wi];
                                        }
                                    }
                                    if (work_cycles) ++(*work_cycles);
                                }
                            }
                        }
                        for (unsigned lane = 0; lane < QNN_PAR_MAC; ++lane) {
#pragma HLS UNROLL
                            const unsigned oc = oc0 + lane;
                            if (oc < cout) {
                                const int8_t q = requantize(acc[lane], multiplier, shift, 1);
                                if (q > maxv[lane]) maxv[lane] = q;
                            }
                        }
                    }
                }
                for (unsigned lane = 0; lane < QNN_PAR_MAC; ++lane) {
#pragma HLS UNROLL
                    const unsigned oc = oc0 + lane;
                    if (oc < cout) out[idx3(oy, ox, oc, ow, cout)] = maxv[lane];
                }
            }
        }
    }
}

int qnn_core_first_layer(const qnn_core_state_t *state, const int8_t input[QNN_INPUT_BYTES],
                         int8_t output[32 * 32 * 16]) {
    if (!state || !input || !output || !state->configured) return QNN_STATUS_NOT_CONFIGURED;
    conv_relu_pool(input, 64, 64, 3, state->conv1_w, state->conv1_b, 16,
                   state->multiplier[0], state->shift[0], output, 0);
    return QNN_STATUS_OK;
}

static int8_t gap_one(const int8_t *in, unsigned channel) {
    int32_t sum = 0;
    for (unsigned y = 0; y < 8; ++y)
        for (unsigned x = 0; x < 8; ++x)
            sum += in[idx3(y, x, channel, 8, 64)];
    const int32_t n = 64;
    int32_t v = sum >= 0 ? (sum + n / 2) / n : -(((-sum) + n / 2) / n);
    if (v > 127) v = 127;
    if (v < -128) v = -128;
    return (int8_t)v;
}

int qnn_core_infer(const qnn_core_state_t *state, const int8_t input[QNN_INPUT_BYTES],
                   int32_t output[QNN_OUTPUT_CLASSES], uint32_t *work_cycles) {
    if (!state || !input || !output || !state->configured) return QNN_STATUS_NOT_CONFIGURED;
    /* Ping-pong feature memory. The largest pooled map is 32*32*16 bytes. */
    static int8_t a[32 * 32 * 16];
    static int8_t b[32 * 32 * 16];
    int8_t gap[64];
#pragma HLS BIND_STORAGE variable=a type=ram_2p impl=bram
#pragma HLS BIND_STORAGE variable=b type=ram_2p impl=bram
#pragma HLS ARRAY_PARTITION variable=gap cyclic factor=16

    uint32_t cycles = 0;
    conv_relu_pool(input, 64, 64, 3, state->conv1_w, state->conv1_b, 16,
                   state->multiplier[0], state->shift[0], a, &cycles);
    conv_relu_pool(a, 32, 32, 16, state->conv2_w, state->conv2_b, 32,
                   state->multiplier[1], state->shift[1], b, &cycles);
    conv_relu_pool(b, 16, 16, 32, state->conv3_w, state->conv3_b, 64,
                   state->multiplier[2], state->shift[2], a, &cycles);

    for (unsigned ch = 0; ch < 64; ++ch) {
#pragma HLS PIPELINE II=1
        gap[ch] = gap_one(a, ch);
        ++cycles;
    }

    for (unsigned oc = 0; oc < QNN_OUTPUT_CLASSES; ++oc) {
        int32_t acc = state->fc_b[oc];
        for (unsigned ic = 0; ic < 64; ++ic) {
#pragma HLS PIPELINE II=1
            acc += (int32_t)gap[ic] * (int32_t)state->fc_w[oc * 64u + ic];
            ++cycles;
        }
        output[oc] = (int32_t)requantize(acc, state->multiplier[3], state->shift[3], 0);
    }
    if (work_cycles) *work_cycles = cycles;
    return QNN_STATUS_OK;
}
