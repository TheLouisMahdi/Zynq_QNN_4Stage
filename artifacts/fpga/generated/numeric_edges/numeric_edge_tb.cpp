#include <stdint.h>
#include <stdio.h>
#include <limits.h>
#include <string.h>

extern "C" int64_t edge_round_shift(int64_t x, int shift);
extern "C" int edge_requantize(int32_t acc, int32_t multiplier, int shift, int relu);
extern "C" int edge_gap(const int8_t in[8 * 8 * 64], unsigned channel);
extern "C" int32_t edge_mac27(const int8_t x[27], const int8_t w[27], int32_t bias);

static int fails = 0;

static void check64(const char *name, int64_t got, int64_t exp) {
    if (got != exp) {
        printf("FAIL %-28s got=%lld expected=%lld\n",
               name, (long long)got, (long long)exp);
        ++fails;
    } else {
        printf("PASS %-28s value=%lld\n",
               name, (long long)got);
    }
}

int main() {
    printf("===== NUMERIC EDGE TEST START =====\n");

    /* Rounding: nearest, ties away from zero */
    check64("round +0.5", edge_round_shift(1, 1), 1);
    check64("round +1.5", edge_round_shift(3, 1), 2);
    check64("round -0.5", edge_round_shift(-1, 1), -1);
    check64("round -1.5", edge_round_shift(-3, 1), -2);
    check64("round +1.5 shift2", edge_round_shift(6, 2), 2);
    check64("round -1.5 shift2", edge_round_shift(-6, 2), -2);

    /* shift <= 0 path */
    check64("shift zero", edge_round_shift(37, 0), 37);
    check64("negative shift", edge_round_shift(37, -1), 74);

    /* Requantization */
    check64("requant +127", edge_requantize(127, 1, 0, 0), 127);
    check64("sat positive", edge_requantize(128, 1, 0, 0), 127);
    check64("requant -128", edge_requantize(-128, 1, 0, 0), -128);
    check64("sat negative", edge_requantize(-129, 1, 0, 0), -128);

    check64("relu negative", edge_requantize(-1, 1, 0, 1), 0);

    check64("requant tie +", edge_requantize(3, 1, 1, 0), 2);
    check64("requant tie -", edge_requantize(-3, 1, 1, 0), -2);

    check64("multiplier +", edge_requantize(3, 3, 1, 0), 5);
    check64("multiplier -", edge_requantize(-3, 3, 1, 0), -5);

    check64("INT32_MAX saturation",
            edge_requantize(INT32_MAX, 1, 0, 0), 127);

    check64("INT32_MIN saturation",
            edge_requantize(INT32_MIN, 1, 0, 0), -128);

    /* GAP */
    static int8_t gap_in[8 * 8 * 64];

    memset(gap_in, 0, sizeof(gap_in));
    check64("GAP zero", edge_gap(gap_in, 0), 0);

    for (int i = 0; i < 64; ++i)
        gap_in[i * 64] = 127;
    check64("GAP +127", edge_gap(gap_in, 0), 127);

    memset(gap_in, 0, sizeof(gap_in));
    for (int i = 0; i < 64; ++i)
        gap_in[i * 64] = -128;
    check64("GAP -128", edge_gap(gap_in, 0), -128);

    /* Exact +0.5 and -0.5 average */
    memset(gap_in, 0, sizeof(gap_in));
    for (int i = 0; i < 32; ++i)
        gap_in[i * 64] = 1;
    check64("GAP +0.5 tie", edge_gap(gap_in, 0), 1);

    memset(gap_in, 0, sizeof(gap_in));
    for (int i = 0; i < 32; ++i)
        gap_in[i * 64] = -1;
    check64("GAP -0.5 tie", edge_gap(gap_in, 0), -1);

    /* MAC / accumulator */
    int8_t x[27];
    int8_t w[27];

    for (int i = 0; i < 27; ++i) {
        x[i] = 127;
        w[i] = 127;
    }

    check64("MAC max-positive products",
            edge_mac27(x, w, 0),
            435483);

    check64("MAC near INT32_MAX",
            edge_mac27(x, w, 2147048164),
            INT32_MAX);

    for (int i = 0; i < 27; ++i) {
        x[i] = 127;
        w[i] = -128;
    }

    check64("MAC negative products",
            edge_mac27(x, w, 0),
            -438912);

    check64("MAC near INT32_MIN",
            edge_mac27(x, w, -2147044736),
            INT32_MIN);

    printf("===================================\n");

    if (fails == 0) {
        printf("NUMERIC EDGE TEST: PASS\n");
        return 0;
    }

    printf("NUMERIC EDGE TEST: FAIL count=%d\n", fails);
    return 1;
}
