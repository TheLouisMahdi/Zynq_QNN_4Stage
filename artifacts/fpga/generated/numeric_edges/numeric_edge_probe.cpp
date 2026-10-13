#include <stdint.h>
#include "qnn_core.cpp"

extern "C" int64_t edge_round_shift(int64_t x, int shift) {
    return round_shift(x, shift);
}

extern "C" int edge_requantize(
    int32_t acc,
    int32_t multiplier,
    int shift,
    int relu)
{
    return (int)requantize(acc, multiplier, shift, relu);
}

extern "C" int edge_gap(
    const int8_t in[8 * 8 * 64],
    unsigned channel)
{
    return (int)gap_one(in, channel);
}

extern "C" int32_t edge_mac27(
    const int8_t x[27],
    const int8_t w[27],
    int32_t bias)
{
    int32_t acc = bias;

    for (int i = 0; i < 27; ++i)
        acc += (int32_t)x[i] * (int32_t)w[i];

    return acc;
}
