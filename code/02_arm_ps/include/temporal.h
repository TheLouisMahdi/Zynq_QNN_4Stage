#ifndef ZQNN_TEMPORAL_H
#define ZQNN_TEMPORAL_H

#include <stdbool.h>
#include <stdint.h>
#include "app_config.h"

typedef enum {
    ZQNN_LEVEL_NORMAL = 0,
    ZQNN_LEVEL_WARNING,
    ZQNN_LEVEL_DROWSY
} zqnn_level_t;

typedef enum {
    ZQNN_TREND_FALLING = -1,
    ZQNN_TREND_STABLE = 0,
    ZQNN_TREND_RISING = 1
} zqnn_trend_t;

typedef enum {
    ZQNN_TEMP_WARMING_UP = 0,
    ZQNN_TEMP_VALID,
    ZQNN_TEMP_STALE
} zqnn_temporal_validity_t;

typedef struct {
    float fast_alpha;
    float slow_alpha;
    float warning_threshold;
    float drowsy_threshold;
    float hysteresis;
    uint64_t persistence_us;
    uint64_t warmup_us;
    uint32_t warmup_samples;
    uint64_t stale_us;
    float trend_delta;
    uint32_t quality_window;
} zqnn_temporal_config_t;

typedef struct {
    uint64_t session_id;
    uint32_t config_version;
    bool initialized;
    float fast;
    float slow;
    zqnn_level_t level;
    zqnn_level_t candidate_level;
    uint64_t candidate_since_us;
    uint64_t first_valid_us;
    uint64_t last_valid_us;
    uint64_t last_frame_id;
    uint32_t valid_samples;
    uint32_t invalid_samples;
    uint8_t quality_ring[ZQNN_TEMP_QUALITY_WINDOW];
    uint32_t quality_pos;
    uint32_t quality_count;
    uint32_t quality_invalid;
} zqnn_temporal_t;

typedef struct {
    zqnn_temporal_validity_t validity;
    float score;
    zqnn_level_t level;
    zqnn_trend_t trend;
    float confidence;
    float coverage;
    float fast;
    float slow;
} zqnn_temporal_result_t;

void zqnn_temporal_default_config(zqnn_temporal_config_t *cfg);
void zqnn_temporal_reset(zqnn_temporal_t *t, uint64_t session_id, uint32_t config_version);
void zqnn_temporal_note_invalid(zqnn_temporal_t *t);
bool zqnn_temporal_update(zqnn_temporal_t *t, const zqnn_temporal_config_t *cfg,
                          uint64_t session_id, uint32_t config_version,
                          uint64_t frame_id, uint64_t now_us,
                          const float probabilities[ZQNN_OUTPUT_CLASSES],
                          zqnn_temporal_result_t *out);
bool zqnn_temporal_poll_stale(const zqnn_temporal_t *t, const zqnn_temporal_config_t *cfg,
                              uint64_t now_us, zqnn_temporal_result_t *out);
const char *zqnn_level_name(zqnn_level_t level);
const char *zqnn_trend_name(zqnn_trend_t trend);

#endif
