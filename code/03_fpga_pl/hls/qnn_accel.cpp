#include "qnn_accel.hpp"

static qnn_core_state_t g_state;
static uint8_t g_config_buf[QNN_MAX_CONFIG_BYTES];
static int8_t g_input[QNN_INPUT_BYTES];

static int read_bytes(hls::stream<qnn_axis64_t> &in, uint8_t *dst, uint32_t bytes) {
    const uint32_t beats = (bytes + 7u) / 8u;
    for (uint32_t beat = 0; beat < beats; ++beat) {
#pragma HLS PIPELINE II=1
        qnn_axis64_t w = in.read();
        const uint32_t remain = bytes - beat * 8u;
        const uint32_t valid = remain < 8u ? remain : 8u;
        const ap_uint<8> expected_keep = valid == 8u ? ap_uint<8>(0xFF) : ap_uint<8>((1u << valid) - 1u);
        if (w.keep != expected_keep || w.strb != expected_keep) return QNN_STATUS_STREAM_ERROR;
        if ((beat + 1u == beats) != (bool)w.last) return QNN_STATUS_STREAM_ERROR;
        for (uint32_t i = 0; i < valid; ++i) {
#pragma HLS UNROLL
            dst[beat * 8u + i] = (uint8_t)w.data.range(i * 8u + 7u, i * 8u);
        }
    }
    return QNN_STATUS_OK;
}

static void write_bytes(hls::stream<qnn_axis64_t> &out, const uint8_t *src, uint32_t bytes) {
    const uint32_t beats = (bytes + 7u) / 8u;
    for (uint32_t beat = 0; beat < beats; ++beat) {
#pragma HLS PIPELINE II=1
        qnn_axis64_t w;
        w.data = 0;
        const uint32_t remain = bytes - beat * 8u;
        const uint32_t valid = remain < 8u ? remain : 8u;
        const ap_uint<8> keep = valid == 8u ? ap_uint<8>(0xFF) : ap_uint<8>((1u << valid) - 1u);
        for (uint32_t i = 0; i < valid; ++i) {
#pragma HLS UNROLL
            w.data.range(i * 8u + 7u, i * 8u) = src[beat * 8u + i];
        }
        w.keep = keep;
        w.strb = keep;
        w.last = (beat + 1u == beats);
        out.write(w);
    }
}

void qnn_accel(hls::stream<qnn_axis64_t> &s_axis,
               hls::stream<qnn_axis64_t> &m_axis,
               uint32_t command,
               uint64_t job_id,
               uint32_t config_version,
               uint32_t input_bytes,
               uint32_t output_bytes,
               uint32_t &status,
               uint32_t &error_flags,
               uint32_t &cycle_count,
               uint32_t &active_config_version,
               uint32_t &hw_version) {
#pragma HLS INTERFACE axis port=s_axis
#pragma HLS INTERFACE axis port=m_axis
#pragma HLS INTERFACE s_axilite port=command bundle=control
#pragma HLS INTERFACE s_axilite port=job_id bundle=control
#pragma HLS INTERFACE s_axilite port=config_version bundle=control
#pragma HLS INTERFACE s_axilite port=input_bytes bundle=control
#pragma HLS INTERFACE s_axilite port=output_bytes bundle=control
#pragma HLS INTERFACE s_axilite port=status bundle=control
#pragma HLS INTERFACE s_axilite port=error_flags bundle=control
#pragma HLS INTERFACE s_axilite port=cycle_count bundle=control
#pragma HLS INTERFACE s_axilite port=active_config_version bundle=control
#pragma HLS INTERFACE s_axilite port=hw_version bundle=control
#pragma HLS INTERFACE s_axilite port=return bundle=control
#pragma HLS BIND_STORAGE variable=g_config_buf type=ram_2p impl=bram
#pragma HLS BIND_STORAGE variable=g_input type=ram_2p impl=bram

    (void)job_id;
    status = QNN_STATUS_OK;
    error_flags = 0;
    cycle_count = 0;
    hw_version = QNN_HW_VERSION;
    active_config_version = g_state.configured ? g_state.config_version : 0;

    if (command == QNN_CMD_SOFT_RESET) {
        if (input_bytes != 0 || output_bytes != 0) status = QNN_STATUS_SIZE_MISMATCH;
        else { g_state.configured = 0; g_state.config_version = 0; }
        active_config_version = 0;
        return;
    }

    if (command == QNN_CMD_LOOPBACK) {
        if (input_bytes == 0 || output_bytes != input_bytes || input_bytes > QNN_INPUT_BYTES) {
            status = QNN_STATUS_SIZE_MISMATCH;
            return;
        }
        status = read_bytes(s_axis, (uint8_t *)g_input, input_bytes);
        if (status == QNN_STATUS_OK) write_bytes(m_axis, (const uint8_t *)g_input, input_bytes);
        return;
    }

    if (command == QNN_CMD_LOAD_CONFIG) {
        if (input_bytes < QNN_CONFIG_PREFIX_BYTES || input_bytes > QNN_MAX_CONFIG_BYTES || output_bytes != 0) {
            status = QNN_STATUS_SIZE_MISMATCH;
            return;
        }
        status = read_bytes(s_axis, g_config_buf, input_bytes);
        if (status == QNN_STATUS_OK)
            status = qnn_core_load_config(&g_state, g_config_buf, input_bytes, config_version);
        active_config_version = g_state.configured ? g_state.config_version : 0;
        return;
    }

    if (command == QNN_CMD_INFER) {
        if (!g_state.configured) {
            status = QNN_STATUS_NOT_CONFIGURED;
            return;
        }
        if (config_version != g_state.config_version) {
            status = QNN_STATUS_UNSUPPORTED_CONFIG;
            return;
        }
        if (input_bytes != QNN_INPUT_BYTES || output_bytes != QNN_OUTPUT_BYTES) {
            status = QNN_STATUS_SIZE_MISMATCH;
            return;
        }
        status = read_bytes(s_axis, (uint8_t *)g_input, QNN_INPUT_BYTES);
        if (status != QNN_STATUS_OK) return;

        int32_t logits[QNN_OUTPUT_CLASSES];
#pragma HLS ARRAY_PARTITION variable=logits complete
        status = qnn_core_infer(&g_state, g_input, logits, &cycle_count);
        if (status == QNN_STATUS_OK) {
            uint8_t raw[QNN_OUTPUT_BYTES];
#pragma HLS ARRAY_PARTITION variable=raw complete
            for (unsigned i = 0; i < QNN_OUTPUT_CLASSES; ++i) {
                const uint32_t v = (uint32_t)logits[i];
                raw[i * 4u + 0] = (uint8_t)(v >> 0);
                raw[i * 4u + 1] = (uint8_t)(v >> 8);
                raw[i * 4u + 2] = (uint8_t)(v >> 16);
                raw[i * 4u + 3] = (uint8_t)(v >> 24);
            }
            write_bytes(m_axis, raw, QNN_OUTPUT_BYTES);
        }
        return;
    }

    status = QNN_STATUS_ILLEGAL_COMMAND;
}
