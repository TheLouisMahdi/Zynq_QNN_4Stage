#include "temporal.h"

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

int main(int argc, char **argv)
{
    if (argc != 4) {
        printf("TEMPORAL E2E: FAIL arguments\n");
        return 2;
    }

    float p[3];
    p[0] = (float)atof(argv[1]);
    p[1] = (float)atof(argv[2]);
    p[2] = (float)atof(argv[3]);

    zqnn_temporal_t t;
    zqnn_temporal_config_t cfg;
    zqnn_temporal_result_t out;

    zqnn_temporal_default_config(&cfg);
    zqnn_temporal_reset(&t, 1, 1);

    const uint64_t times[] = {
        1000ull,
        1001000ull,
        2001000ull,
        4001000ull
    };

    for (unsigned i = 0; i < 4; ++i) {
        if (!zqnn_temporal_update(
                &t, &cfg,
                1, 1,
                i + 1,
                times[i],
                p,
                &out)) {
            printf("TEMPORAL E2E: FAIL update=%u\n", i);
            return 1;
        }
    }

    printf("TEMPORAL E2E: PASS level=%d\n", (int)t.level);
    return 0;
}
