#include "qnn_accel.hpp"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vector>

static std::vector<uint8_t> read_file(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); exit(2); }
    fseek(f, 0, SEEK_END);
    long n = ftell(f); rewind(f);
    std::vector<uint8_t> v((size_t)n);
    if (n && fread(v.data(), 1, (size_t)n, f) != (size_t)n) exit(2);
    fclose(f); return v;
}

static void push_bytes(hls::stream<qnn_axis64_t> &s, const std::vector<uint8_t> &v) {
    const size_t beats = (v.size() + 7u) / 8u;
    for (size_t b = 0; b < beats; ++b) {
        qnn_axis64_t w; w.data = 0;
        const size_t valid = v.size() - b * 8u < 8u ? v.size() - b * 8u : 8u;
        const ap_uint<8> keep = valid == 8u ? ap_uint<8>(0xFF) : ap_uint<8>((1u << valid) - 1u);
        for (size_t i = 0; i < valid; ++i) w.data.range(i * 8u + 7u, i * 8u) = v[b * 8u + i];
        w.keep = keep; w.strb = keep; w.last = (b + 1u == beats); s.write(w);
    }
}


static void push_bad_tlast(hls::stream<qnn_axis64_t> &s) {
    qnn_axis64_t w;
    w.data = 0x1122334455667788ULL;
    w.keep = 0xFF;
    w.strb = 0xFF;
    w.last = 0; /* One-beat transfer must assert TLAST. */
    s.write(w);
}

static std::vector<uint8_t> pop_bytes(hls::stream<qnn_axis64_t> &s, size_t bytes) {
    std::vector<uint8_t> v(bytes);
    const size_t beats = (bytes + 7u) / 8u;
    for (size_t b = 0; b < beats; ++b) {
        qnn_axis64_t w = s.read();
        const size_t valid = bytes - b * 8u < 8u ? bytes - b * 8u : 8u;
        if ((b + 1u == beats) != (bool)w.last) exit(3);
        for (size_t i = 0; i < valid; ++i) v[b * 8u + i] = (uint8_t)w.data.range(i * 8u + 7u, i * 8u);
    }
    return v;
}

static int run_config(const char *root, const char *tag, uint32_t version,
                      const std::vector<uint8_t> &input) {
    char path[512];
    hls::stream<qnn_axis64_t> in, out;
    uint32_t status, flags, cycles, active, hw;

    snprintf(path, sizeof(path), "%s/config_%s.qcfg", root, tag);
    auto cfg = read_file(path);

    /* One-layer Golden check uses the exact synthesizable qnn_core implementation. */
    qnn_core_state_t local_state;
    qnn_core_reset(&local_state);
    if (qnn_core_load_config(&local_state, cfg.data(), cfg.size(), version) != QNN_STATUS_OK) return 1;
    int8_t first[32 * 32 * 16];
    if (qnn_core_first_layer(&local_state, (const int8_t *)input.data(), first) != QNN_STATUS_OK) return 1;
    snprintf(path, sizeof(path), "%s/conv1_expected_%s.bin", root, tag);
    auto first_expected = read_file(path);
    if (first_expected.size() != sizeof(first) || memcmp(first, first_expected.data(), sizeof(first)) != 0) return 1;

    push_bytes(in, cfg);
    qnn_accel(in, out, QNN_CMD_LOAD_CONFIG, 0, version, (uint32_t)cfg.size(), 0,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_OK || active != version || hw != QNN_HW_VERSION) return 1;

    push_bytes(in, input);
    qnn_accel(in, out, QNN_CMD_INFER, 0x1122334455667788ULL, version,
              QNN_INPUT_BYTES, QNN_OUTPUT_BYTES, status, flags, cycles, active, hw);
    if (status != QNN_STATUS_OK || cycles == 0) return 1;
    auto got = pop_bytes(out, QNN_OUTPUT_BYTES);
    snprintf(path, sizeof(path), "%s/expected_%s.bin", root, tag);
    auto expected = read_file(path);
    if (got != expected) return 1;
    return 0;
}

int main(int argc, char **argv) {
    const char *root = argc > 1 ? argv[1] : "../tests/vectors";
    char path[512];
    snprintf(path, sizeof(path), "%s/input.bin", root);
    auto input = read_file(path);
    if (input.size() != QNN_INPUT_BYTES) return 1;

    /* HLS pass-through and 12,288-byte DMA payload contract. */
    hls::stream<qnn_axis64_t> in, out;
    uint32_t status, flags, cycles, active, hw;
    push_bytes(in, input);
    qnn_accel(in, out, QNN_CMD_LOOPBACK, 1, 0, QNN_INPUT_BYTES, QNN_INPUT_BYTES,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_OK || pop_bytes(out, input.size()) != input) return 1;

    /* Fault injection: malformed TLAST must be rejected deterministically. */
    push_bad_tlast(in);
    qnn_accel(in, out, QNN_CMD_LOOPBACK, 2, 0, 8, 8,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_STREAM_ERROR) return 1;

    /* Multiple configurations and reload A -> B -> A without resynthesis. */
    if (run_config(root, "a", 1, input) ||
        run_config(root, "b", 2, input) ||
        run_config(root, "a", 1, input)) return 1;

    /* Return accelerator to a known unconfigured state. */
    qnn_accel(in, out, QNN_CMD_SOFT_RESET, 0, 0, 0, 0,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_OK || active != 0) return 1;

    /* INFER before LOAD_CONFIG must fail. */
    qnn_accel(in, out, QNN_CMD_INFER, 3, 1,
              QNN_INPUT_BYTES, QNN_OUTPUT_BYTES,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_NOT_CONFIGURED || active != 0) return 1;

    /* Unknown command must fail. */
    qnn_accel(in, out, 0xFFFFFFFFu, 4, 0, 0, 0,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_ILLEGAL_COMMAND) return 1;

    /* Reload config A. */
    snprintf(path, sizeof(path), "%s/config_a.qcfg", root);
    auto cfg_a = read_file(path);
    push_bytes(in, cfg_a);
    qnn_accel(in, out, QNN_CMD_LOAD_CONFIG, 5, 1,
              (uint32_t)cfg_a.size(), 0,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_OK || active != 1) return 1;

    /* Wrong config version must fail before consuming stream data. */
    qnn_accel(in, out, QNN_CMD_INFER, 6, 2,
              QNN_INPUT_BYTES, QNN_OUTPUT_BYTES,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_UNSUPPORTED_CONFIG || active != 1) return 1;

    /* Wrong input length must fail. */
    qnn_accel(in, out, QNN_CMD_INFER, 7, 1,
              QNN_INPUT_BYTES - 1, QNN_OUTPUT_BYTES,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_SIZE_MISMATCH || active != 1) return 1;

    /* Wrong output length must fail. */
    qnn_accel(in, out, QNN_CMD_INFER, 8, 1,
              QNN_INPUT_BYTES, QNN_OUTPUT_BYTES - 1,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_SIZE_MISMATCH || active != 1) return 1;

    /* Final reset. */
    qnn_accel(in, out, QNN_CMD_SOFT_RESET, 9, 0, 0, 0,
              status, flags, cycles, active, hw);
    if (status != QNN_STATUS_OK || active != 0) return 1;

    puts("Vitis HLS C simulation: PASS");
    return 0;
}
