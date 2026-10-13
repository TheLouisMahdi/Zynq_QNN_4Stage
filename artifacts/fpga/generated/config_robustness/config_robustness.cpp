#include "qnn_core.hpp"

#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <fstream>
#include <vector>
#include <string>

static int fails = 0;

static std::vector<uint8_t> read_file(const std::string &path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return {};
    return std::vector<uint8_t>(
        (std::istreambuf_iterator<char>(f)),
        std::istreambuf_iterator<char>());
}

static void wr32(std::vector<uint8_t> &v, size_t off, uint32_t x) {
    v[off + 0] = (uint8_t)(x >> 0);
    v[off + 1] = (uint8_t)(x >> 8);
    v[off + 2] = (uint8_t)(x >> 16);
    v[off + 3] = (uint8_t)(x >> 24);
}

static bool infer_same(
    const qnn_core_state_t &state,
    const std::vector<uint8_t> &input,
    const int32_t baseline[QNN_OUTPUT_CLASSES])
{
    int32_t out[QNN_OUTPUT_CLASSES] = {0};
    uint32_t cycles = 0;

    int st = qnn_core_infer(
        &state,
        reinterpret_cast<const int8_t *>(input.data()),
        out,
        &cycles);

    if (st != QNN_STATUS_OK)
        return false;

    for (unsigned i = 0; i < QNN_OUTPUT_CLASSES; ++i)
        if (out[i] != baseline[i])
            return false;

    return true;
}

static void reject_test(
    const char *name,
    qnn_core_state_t &state,
    const qnn_core_state_t &snapshot,
    const std::vector<uint8_t> &blob,
    size_t bytes,
    uint32_t requested_version,
    int expected_status,
    const std::vector<uint8_t> &input,
    const int32_t baseline[QNN_OUTPUT_CLASSES])
{
    int st = qnn_core_load_config(
        &state,
        blob.data(),
        bytes,
        requested_version);

    bool status_ok = (st == expected_status);
    bool state_ok =
        (memcmp(&state, &snapshot, sizeof(qnn_core_state_t)) == 0);
    bool infer_ok =
        infer_same(state, input, baseline);

    if (status_ok && state_ok && infer_ok) {
        printf("PASS %-28s status=%d state-preserved output-preserved\n",
               name, st);
    } else {
        printf("FAIL %-28s status=%d expected=%d state=%s output=%s\n",
               name,
               st,
               expected_status,
               state_ok ? "OK" : "CHANGED",
               infer_ok ? "OK" : "CHANGED");
        ++fails;
    }
}

int main(int argc, char **argv) {
    if (argc < 2) {
        printf("Usage: test <vector_dir>\n");
        return 2;
    }

    const std::string root = argv[1];

    std::vector<uint8_t> cfg =
        read_file(root + "/config_a.qcfg");

    std::vector<uint8_t> input =
        read_file(root + "/input.bin");

    if (cfg.size() != QNN_EXPECTED_CONFIG_BYTES) {
        printf("FAIL config size=%llu expected=%u\n",
               (unsigned long long)cfg.size(),
               (unsigned)QNN_EXPECTED_CONFIG_BYTES);
        return 1;
    }

    if (input.size() != QNN_INPUT_BYTES) {
        printf("FAIL input size=%llu expected=%u\n",
               (unsigned long long)input.size(),
               (unsigned)QNN_INPUT_BYTES);
        return 1;
    }

    printf("===== CONFIG ROBUSTNESS TEST START =====\n");

    qnn_core_state_t state;
    qnn_core_reset(&state);

    int st = qnn_core_load_config(
        &state,
        cfg.data(),
        cfg.size(),
        1);

    if (st != QNN_STATUS_OK ||
        !state.configured ||
        state.config_version != 1) {
        printf("FAIL valid config A load status=%d configured=%u version=%u\n",
               st,
               (unsigned)state.configured,
               (unsigned)state.config_version);
        return 1;
    }

    printf("PASS valid config A load\n");

    int32_t baseline[QNN_OUTPUT_CLASSES] = {0};
    uint32_t cycles = 0;

    st = qnn_core_infer(
        &state,
        reinterpret_cast<const int8_t *>(input.data()),
        baseline,
        &cycles);

    if (st != QNN_STATUS_OK) {
        printf("FAIL baseline inference status=%d\n", st);
        return 1;
    }

    printf("PASS baseline inference A logits=%d,%d,%d\n",
           baseline[0], baseline[1], baseline[2]);

    qnn_core_state_t snapshot;
    memcpy(&snapshot, &state, sizeof(snapshot));

    /* 1: Wrong magic */
    {
        auto bad = cfg;
        bad[0] ^= 0x01;

        reject_test(
            "wrong QCFG magic",
            state, snapshot,
            bad, bad.size(),
            1,
            QNN_STATUS_UNSUPPORTED_CONFIG,
            input, baseline);
    }

    /* 2: Wrong QCFG format version */
    {
        auto bad = cfg;
        bad[4] = 2;
        bad[5] = 0;

        reject_test(
            "wrong format version",
            state, snapshot,
            bad, bad.size(),
            1,
            QNN_STATUS_UNSUPPORTED_CONFIG,
            input, baseline);
    }

    /* 3: Wrong requested config version */
    {
        reject_test(
            "wrong requested version",
            state, snapshot,
            cfg, cfg.size(),
            2,
            QNN_STATUS_UNSUPPORTED_CONFIG,
            input, baseline);
    }

    /* 4: Zero config version in header */
    {
        auto bad = cfg;
        wr32(bad, 8, 0);

        reject_test(
            "zero config version",
            state, snapshot,
            bad, bad.size(),
            1,
            QNN_STATUS_UNSUPPORTED_CONFIG,
            input, baseline);
    }

    /* 5: Header-declared total size mismatch */
    {
        auto bad = cfg;
        wr32(bad, 12, (uint32_t)cfg.size() - 1);

        reject_test(
            "header size mismatch",
            state, snapshot,
            bad, bad.size(),
            1,
            QNN_STATUS_UNSUPPORTED_CONFIG,
            input, baseline);
    }

    /* 6: Wrong layer count */
    {
        auto bad = cfg;
        wr32(bad, 20, QNN_CONFIG_LAYER_COUNT + 1);

        reject_test(
            "wrong layer count",
            state, snapshot,
            bad, bad.size(),
            1,
            QNN_STATUS_UNSUPPORTED_CONFIG,
            input, baseline);
    }

    /* 7: CRC-corrupted payload */
    {
        auto bad = cfg;
        bad[QNN_CONFIG_HEADER_BYTES] ^= 0x01;

        reject_test(
            "CRC payload corruption",
            state, snapshot,
            bad, bad.size(),
            1,
            QNN_STATUS_CONFIG_CRC,
            input, baseline);
    }

    /* 8: Truncated packet */
    {
        reject_test(
            "truncated config",
            state, snapshot,
            cfg, cfg.size() - 1,
            1,
            QNN_STATUS_SIZE_MISMATCH,
            input, baseline);
    }

    /* 9: Oversized packet */
    {
        auto bad = cfg;
        bad.push_back(0);

        reject_test(
            "oversized config",
            state, snapshot,
            bad, bad.size(),
            1,
            QNN_STATUS_SIZE_MISMATCH,
            input, baseline);
    }

    /* 10: Larger than QNN_MAX_CONFIG_BYTES */
    {
        std::vector<uint8_t> huge(
            QNN_MAX_CONFIG_BYTES + 1u,
            0);

        reject_test(
            "over maximum config",
            state, snapshot,
            huge, huge.size(),
            1,
            QNN_STATUS_SIZE_MISMATCH,
            input, baseline);
    }

    printf("========================================\n");

    if (fails == 0) {
        printf("CONFIG ROBUSTNESS TEST: PASS\n");
        printf("Atomic preservation: PASS\n");
        return 0;
    }

    printf("CONFIG ROBUSTNESS TEST: FAIL count=%d\n", fails);
    return 1;
}
