#include "temporal.h"

#include <math.h>
#include <string.h>

static float clamp01(float x) {
    if (x < 0.0f) return 0.0f;
    if (x > 1.0f) return 1.0f;
    return x;
}

static void quality_push(zqnn_temporal_t *t, bool invalid) {
    const uint32_t cap = ZQNN_TEMP_QUALITY_WINDOW;
    if (t->quality_count == cap) {
        if (t->quality_ring[t->quality_pos]) --t->quality_invalid;
    } else {
        ++t->quality_count;
    }
    t->quality_ring[t->quality_pos] = invalid ? 1u : 0u;
    if (invalid) ++t->quality_invalid;
    t->quality_pos = (t->quality_pos + 1u) % cap;
}

void zqnn_temporal_default_config(zqnn_temporal_config_t *cfg) {
    if (!cfg) return;
    cfg->fast_alpha = ZQNN_TEMP_FAST_ALPHA;
    cfg->slow_alpha = ZQNN_TEMP_SLOW_ALPHA;
    cfg->warning_threshold = ZQNN_TEMP_WARNING_THRESHOLD;
    cfg->drowsy_threshold = ZQNN_TEMP_DROWSY_THRESHOLD;
    cfg->hysteresis = ZQNN_TEMP_HYSTERESIS;
    cfg->persistence_us = ZQNN_TEMP_PERSISTENCE_US;
    cfg->warmup_us = ZQNN_TEMP_WARMUP_US;
    cfg->warmup_samples = ZQNN_TEMP_WARMUP_SAMPLES;
    cfg->stale_us = ZQNN_TEMP_STALE_US;
    cfg->trend_delta = ZQNN_TEMP_TREND_DELTA;
    cfg->quality_window = ZQNN_TEMP_QUALITY_WINDOW;
}

void zqnn_temporal_reset(zqnn_temporal_t *t, uint64_t session_id, uint32_t config_version) {
    if (!t) return;
    memset(t, 0, sizeof(*t));
    t->session_id = session_id;
    t->config_version = config_version;
    t->level = ZQNN_LEVEL_NORMAL;
    t->candidate_level = ZQNN_LEVEL_NORMAL;
}

void zqnn_temporal_note_invalid(zqnn_temporal_t *t) {
    if (!t) return;
    ++t->invalid_samples;
    quality_push(t, true);
}

static zqnn_level_t desired_level(zqnn_level_t current, float score,
                                  const zqnn_temporal_config_t *cfg) {
    const float w_up = cfg->warning_threshold + cfg->hysteresis;
    const float w_down = cfg->warning_threshold - cfg->hysteresis;
    const float d_up = cfg->drowsy_threshold + cfg->hysteresis;
    const float d_down = cfg->drowsy_threshold - cfg->hysteresis;

    if (current == ZQNN_LEVEL_NORMAL) {
        if (score >= d_up) return ZQNN_LEVEL_DROWSY;
        if (score >= w_up) return ZQNN_LEVEL_WARNING;
        return ZQNN_LEVEL_NORMAL;
    }
    if (current == ZQNN_LEVEL_WARNING) {
        if (score >= d_up) return ZQNN_LEVEL_DROWSY;
        if (score < w_down) return ZQNN_LEVEL_NORMAL;
        return ZQNN_LEVEL_WARNING;
    }
    if (score < w_down) return ZQNN_LEVEL_NORMAL;
    if (score < d_down) return ZQNN_LEVEL_WARNING;
    return ZQNN_LEVEL_DROWSY;
}

static bool warmup_complete(const zqnn_temporal_t *t, const zqnn_temporal_config_t *cfg,
                            uint64_t now_us) {
    bool samples_ok = !cfg->warmup_samples || t->valid_samples >= cfg->warmup_samples;
    bool time_ok = !cfg->warmup_us || (now_us >= t->first_valid_us &&
                                       now_us - t->first_valid_us >= cfg->warmup_us);
    return samples_ok && time_ok;
}

bool zqnn_temporal_update(zqnn_temporal_t *t, const zqnn_temporal_config_t *cfg,
                          uint64_t session_id, uint32_t config_version,
                          uint64_t frame_id, uint64_t now_us,
                          const float p[ZQNN_OUTPUT_CLASSES],
                          zqnn_temporal_result_t *out) {
    float e, frame_conf, sample_cov, time_cov, quality;
    zqnn_level_t desired;
    if (!t || !cfg || !p || !out) return false;
    if (session_id != t->session_id || config_version != t->config_version ||
        frame_id == 0 || (t->last_frame_id && frame_id <= t->last_frame_id))
        return false;
    if (p[0] < 0.0f || p[1] < 0.0f || p[2] < 0.0f ||
        !isfinite(p[0]) || !isfinite(p[1]) || !isfinite(p[2]))
        return false;

    e = 0.5f * p[1] + p[2];
    e = clamp01(e);
    if (!t->initialized) {
        t->fast = e;
        t->slow = e;
        t->first_valid_us = now_us;
        t->candidate_since_us = now_us;
        t->initialized = true;
    } else {
        t->fast = cfg->fast_alpha * e + (1.0f - cfg->fast_alpha) * t->fast;
        t->slow = cfg->slow_alpha * e + (1.0f - cfg->slow_alpha) * t->slow;
    }
    t->last_valid_us = now_us;
    t->last_frame_id = frame_id;
    ++t->valid_samples;
    quality_push(t, false);

    memset(out, 0, sizeof(*out));
    out->score = 100.0f * clamp01(t->slow);
    out->fast = t->fast;
    out->slow = t->slow;
    out->trend = (t->fast - t->slow > cfg->trend_delta) ? ZQNN_TREND_RISING :
                 (t->fast - t->slow < -cfg->trend_delta) ? ZQNN_TREND_FALLING : ZQNN_TREND_STABLE;

    sample_cov = cfg->warmup_samples ? (float)t->valid_samples / (float)cfg->warmup_samples : 1.0f;
    time_cov = cfg->warmup_us ? (float)(now_us - t->first_valid_us) / (float)cfg->warmup_us : 1.0f;
    out->coverage = clamp01(fminf(sample_cov, time_cov));
    frame_conf = fmaxf(p[0], fmaxf(p[1], p[2]));
    quality = t->quality_count ? 1.0f - ((float)t->quality_invalid / (float)t->quality_count) : 1.0f;
    out->confidence = clamp01(frame_conf * out->coverage * quality);

    if (!warmup_complete(t, cfg, now_us)) {
        out->validity = ZQNN_TEMP_WARMING_UP;
        out->level = t->level;
        return true;
    }

    desired = desired_level(t->level, out->score, cfg);
    if (desired == t->level) {
        t->candidate_level = t->level;
        t->candidate_since_us = now_us;
    } else if (desired != t->candidate_level) {
        t->candidate_level = desired;
        t->candidate_since_us = now_us;
    } else if (now_us - t->candidate_since_us >= cfg->persistence_us) {
        t->level = desired;
        t->candidate_since_us = now_us;
    }
    out->level = t->level;
    out->validity = ZQNN_TEMP_VALID;
    return true;
}

bool zqnn_temporal_poll_stale(const zqnn_temporal_t *t, const zqnn_temporal_config_t *cfg,
                              uint64_t now_us, zqnn_temporal_result_t *out) {
    if (!t || !cfg || !out || !t->initialized || now_us < t->last_valid_us ||
        now_us - t->last_valid_us <= cfg->stale_us) return false;
    memset(out, 0, sizeof(*out));
    out->validity = ZQNN_TEMP_STALE;
    out->score = 100.0f * clamp01(t->slow);
    out->level = t->level;
    out->fast = t->fast;
    out->slow = t->slow;
    out->trend = ZQNN_TREND_STABLE;
    return true;
}

const char *zqnn_level_name(zqnn_level_t level) {
    switch (level) {
        case ZQNN_LEVEL_NORMAL: return "NORMAL";
        case ZQNN_LEVEL_WARNING: return "WARNING";
        case ZQNN_LEVEL_DROWSY: return "DROWSY";
        default: return "UNKNOWN";
    }
}

const char *zqnn_trend_name(zqnn_trend_t trend) {
    if (trend > 0) return "RISING";
    if (trend < 0) return "FALLING";
    return "STABLE";
}
