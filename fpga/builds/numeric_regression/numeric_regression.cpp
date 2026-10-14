#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <algorithm>
#include <limits>
#include <string>
#include <vector>

#include "qnn_core.hpp"

static std::vector<uint8_t> read_file(const std::string &path) {
    FILE *f = fopen(path.c_str(), "rb");
    if (!f) {
        perror(path.c_str());
        exit(2);
    }

    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    rewind(f);

    std::vector<uint8_t> data((size_t)n);

    if (n > 0 &&
        fread(data.data(), 1, (size_t)n, f) != (size_t)n) {
        perror("fread");
        fclose(f);
        exit(2);
    }

    fclose(f);
    return data;
}

static int run_config(
    const char *tag,
    uint32_t version,
    const std::string &vector_root,
    const std::string &reg_root,
    size_t count,
    size_t conv_count,
    const std::vector<uint8_t> &inputs)
{
    const size_t input_bytes = QNN_INPUT_BYTES;
    const size_t full_bytes = sizeof(int32_t) * 3u;
    const size_t conv_bytes = 32u * 32u * 16u;

    const std::string cfg_path =
        vector_root + "/config_" + tag + ".qcfg";

    const std::string full_path =
        reg_root + "/full_" + tag + ".bin";

    const std::string conv_path =
        reg_root + "/conv1_" + tag + ".bin";

    const auto cfg = read_file(cfg_path);
    const auto expected_full = read_file(full_path);
    const auto expected_conv = read_file(conv_path);

    if (expected_full.size() != count * full_bytes) {
        fprintf(stderr,
                "expected full size mismatch %s: %zu\n",
                tag,
                expected_full.size());
        return 1;
    }

    if (expected_conv.size() != conv_count * conv_bytes) {
        fprintf(stderr,
                "expected conv size mismatch %s: %zu\n",
                tag,
                expected_conv.size());
        return 1;
    }

    qnn_core_state_t state;
    qnn_core_reset(&state);

    int st = qnn_core_load_config(
        &state,
        cfg.data(),
        cfg.size(),
        version);

    if (st != QNN_STATUS_OK) {
        fprintf(stderr,
                "config %s load failed: %d\n",
                tag,
                st);
        return 1;
    }

    size_t full_mismatch = 0;
    size_t conv_mismatch = 0;

    uint32_t min_cycles =
        std::numeric_limits<uint32_t>::max();

    uint32_t max_cycles = 0;

    for (size_t i = 0; i < count; ++i) {
        const int8_t *input =
            reinterpret_cast<const int8_t *>(
                inputs.data() + i * input_bytes);

        int32_t got[3] = {0, 0, 0};
        uint32_t cycles = 0;

        st = qnn_core_infer(
            &state,
            input,
            got,
            &cycles);

        if (st != QNN_STATUS_OK || cycles == 0) {
            fprintf(stderr,
                    "infer %s[%zu] failed status=%d cycles=%u\n",
                    tag,
                    i,
                    st,
                    cycles);
            return 1;
        }

        min_cycles = std::min(min_cycles, cycles);
        max_cycles = std::max(max_cycles, cycles);

        const uint8_t *exp =
            expected_full.data() + i * full_bytes;

        if (memcmp(got, exp, full_bytes) != 0) {
            int32_t e[3];
            memcpy(e, exp, sizeof(e));

            fprintf(stderr,
                    "FULL mismatch %s[%zu]: "
                    "got=[%d,%d,%d] exp=[%d,%d,%d]\n",
                    tag,
                    i,
                    got[0], got[1], got[2],
                    e[0], e[1], e[2]);

            ++full_mismatch;

            if (full_mismatch >= 10)
                break;
        }

        if (i < conv_count) {
            std::vector<int8_t> first(conv_bytes);

            st = qnn_core_first_layer(
                &state,
                input,
                first.data());

            if (st != QNN_STATUS_OK) {
                fprintf(stderr,
                        "conv1 %s[%zu] status=%d\n",
                        tag,
                        i,
                        st);
                return 1;
            }

            const uint8_t *conv_exp =
                expected_conv.data() + i * conv_bytes;

            if (memcmp(
                    first.data(),
                    conv_exp,
                    conv_bytes) != 0) {

                fprintf(stderr,
                        "CONV1 mismatch %s[%zu]\n",
                        tag,
                        i);

                ++conv_mismatch;

                if (conv_mismatch >= 10)
                    break;
            }
        }

        if ((i + 1) % 100 == 0 || i + 1 == count) {
            printf(
                "config %s progress: %zu/%zu\n",
                tag,
                i + 1,
                count);
        }
    }

    printf(
        "config %s result: full_mismatch=%zu "
        "conv1_mismatch=%zu "
        "work_cycles_min=%u work_cycles_max=%u\n",
        tag,
        full_mismatch,
        conv_mismatch,
        min_cycles,
        max_cycles);

    if (full_mismatch != 0 || conv_mismatch != 0)
        return 1;

    printf(
        "config %s: PASS full=%zu conv1=%zu\n",
        tag,
        count,
        conv_count);

    return 0;
}

int main(int argc, char **argv) {
    if (argc != 5) {
        fprintf(stderr,
                "usage: regression.exe "
                "<vector_root> <reg_root> "
                "<count> <conv_count>\n");
        return 2;
    }

    const std::string vector_root = argv[1];
    const std::string reg_root = argv[2];

    const size_t count =
        (size_t)strtoull(argv[3], NULL, 10);

    const size_t conv_count =
        (size_t)strtoull(argv[4], NULL, 10);

    if (conv_count > count)
        return 2;

    const auto inputs =
        read_file(reg_root + "/inputs_q.bin");

    if (inputs.size() !=
        count * (size_t)QNN_INPUT_BYTES) {

        fprintf(stderr,
                "input file size mismatch: %zu\n",
                inputs.size());

        return 1;
    }

    int rc = 0;

    rc |= run_config(
        "a",
        1,
        vector_root,
        reg_root,
        count,
        conv_count,
        inputs);

    rc |= run_config(
        "b",
        2,
        vector_root,
        reg_root,
        count,
        conv_count,
        inputs);

    if (rc == 0) {
        puts(
            "NUMERIC REGRESSION: PASS "
            "(1000 full-model + 100 Conv1 per config)");
    } else {
        puts("NUMERIC REGRESSION: FAIL");
    }

    return rc;
}
