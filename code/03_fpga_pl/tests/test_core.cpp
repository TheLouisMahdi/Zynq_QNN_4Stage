#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../hls/qnn_core.hpp"

static uint8_t *read_file(const char *path, size_t *bytes) {
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); exit(2); }
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    rewind(f);
    uint8_t *p = (uint8_t *)malloc((size_t)n);
    if (!p || fread(p, 1, (size_t)n, f) != (size_t)n) { perror("read"); exit(2); }
    fclose(f);
    *bytes = (size_t)n;
    return p;
}

static void join(char *dst, size_t cap, const char *root, const char *name) {
    snprintf(dst, cap, "%s/%s", root, name);
}

static int check_config(const char *root, const char *tag, uint32_t version,
                        const int8_t input[QNN_INPUT_BYTES], qnn_core_state_t *state) {
    char path[512];
    size_t n = 0;
    snprintf(path, sizeof(path), "%s/config_%s.qcfg", root, tag);
    uint8_t *cfg = read_file(path, &n);
    int st = qnn_core_load_config(state, cfg, n, version);
    free(cfg);
    if (st != QNN_STATUS_OK) {
        fprintf(stderr, "load %s failed: %d\n", tag, st);
        return 1;
    }

    int32_t got[3] = {0};
    uint32_t cycles = 0;
    st = qnn_core_infer(state, input, got, &cycles);
    if (st != QNN_STATUS_OK || cycles == 0) {
        fprintf(stderr, "infer %s failed: %d cycles=%u\n", tag, st, cycles);
        return 1;
    }
    snprintf(path, sizeof(path), "%s/expected_%s.bin", root, tag);
    size_t out_n = 0;
    uint8_t *expected = read_file(path, &out_n);
    if (out_n != sizeof(got) || memcmp(got, expected, sizeof(got)) != 0) {
        fprintf(stderr, "full model mismatch %s: got [%d,%d,%d]\n", tag, got[0], got[1], got[2]);
        free(expected);
        return 1;
    }
    free(expected);

    int8_t first[32 * 32 * 16];
    st = qnn_core_first_layer(state, input, first);
    snprintf(path, sizeof(path), "%s/conv1_expected_%s.bin", root, tag);
    size_t first_n = 0;
    expected = read_file(path, &first_n);
    if (st != QNN_STATUS_OK || first_n != sizeof(first) || memcmp(first, expected, sizeof(first)) != 0) {
        fprintf(stderr, "conv1 mismatch %s\n", tag);
        free(expected);
        return 1;
    }
    free(expected);
    printf("config %s: PASS, work_cycles=%u, logits=[%d,%d,%d]\n",
           tag, cycles, got[0], got[1], got[2]);
    return 0;
}

int main(int argc, char **argv) {
    const char *root = argc > 1 ? argv[1] : "vectors";
    char path[512];
    join(path, sizeof(path), root, "input.bin");
    size_t n = 0;
    uint8_t *input_raw = read_file(path, &n);
    if (n != QNN_INPUT_BYTES) {
        fprintf(stderr, "input size mismatch: %zu\n", n);
        return 1;
    }

    qnn_core_state_t state;
    qnn_core_reset(&state);
    int rc = check_config(root, "a", 1, (const int8_t *)input_raw, &state);
    rc |= check_config(root, "b", 2, (const int8_t *)input_raw, &state);

    /* A corrupt config must never replace the active valid config. */
    join(path, sizeof(path), root, "config_a.qcfg");
    size_t cfg_n = 0;
    uint8_t *cfg = read_file(path, &cfg_n);
    cfg[cfg_n - 1] ^= 0x01;
    const int bad = qnn_core_load_config(&state, cfg, cfg_n, 1);
    free(cfg);
    if (bad != QNN_STATUS_CONFIG_CRC || state.config_version != 2 || !state.configured) {
        fprintf(stderr, "CRC/atomic config replacement test failed\n");
        rc = 1;
    }

    free(input_raw);
    if (rc == 0) puts("Stage 3 portable numeric core: PASS");
    return rc;
}
