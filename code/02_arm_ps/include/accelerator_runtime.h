#ifndef ZQNN_ACCELERATOR_RUNTIME_H
#define ZQNN_ACCELERATOR_RUNTIME_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "app_config.h"

typedef enum {
    ZQNN_BUF_FREE = 0,
    ZQNN_BUF_PS_PREPARING,
    ZQNN_BUF_DMA_OWNED,
    ZQNN_BUF_PL_PROCESSING,
    ZQNN_BUF_DMA_RESULT,
    ZQNN_BUF_PS_RESULT_READY
} zqnn_buffer_state_t;

typedef enum {
    ZQNN_ACCEL_UNINITIALIZED = 0,
    ZQNN_ACCEL_IDLE,
    ZQNN_ACCEL_BUSY,
    ZQNN_ACCEL_FAULT
} zqnn_accel_state_t;

typedef enum {
    ZQNN_ACCEL_OK = 0,
    ZQNN_ACCEL_ERR_BUSY,
    ZQNN_ACCEL_ERR_CONFIG,
    ZQNN_ACCEL_ERR_DMA,
    ZQNN_ACCEL_ERR_TIMEOUT,
    ZQNN_ACCEL_ERR_OUTPUT,
    ZQNN_ACCEL_ERR_INTERNAL
} zqnn_accel_status_code_t;

typedef struct {
    uint64_t job_id;
    zqnn_accel_status_code_t status;
    int32_t logits[ZQNN_OUTPUT_CLASSES];
    uint32_t output_bytes;
    uint64_t dma_tx_us;
    uint64_t accelerator_us;
    uint64_t dma_rx_us;
    uint32_t algorithm_cycles;
    uint32_t error_flags;
} zqnn_accel_completion_t;

typedef struct {
    zqnn_buffer_state_t state;
    uint64_t job_id;
    uint64_t started_us;
    uint64_t finished_us;
    zqnn_accel_status_code_t completion_status;
    uint32_t error_flags;
    uint32_t cycle_count;
#if defined(__GNUC__)
    int8_t input[ZQNN_INPUT_BYTES] __attribute__((aligned(64)));
    int32_t output[ZQNN_OUTPUT_CLASSES] __attribute__((aligned(64)));
#else
    int8_t input[ZQNN_INPUT_BYTES];
    int32_t output[ZQNN_OUTPUT_CLASSES];
#endif
} zqnn_accel_slot_t;

typedef struct {
    zqnn_accel_state_t state;
    uint32_t config_version;
    bool config_loaded;
    bool draining;
    uint32_t timeout_count;
    uint32_t error_count;
    uint32_t pl_reset_count;
#if ZQNN_ACCEL_STUB && defined(ZQNN_HOST_TEST)
    /* One-shot fault injection; absent from the production runtime layout. */
    zqnn_accel_status_code_t test_start_failure;
    bool test_reset_failure;
    bool test_config_failure;
#endif
    zqnn_accel_slot_t slots[ZQNN_ACCEL_BUFFER_COUNT];
} zqnn_accel_runtime_t;

bool zqnn_accel_init(zqnn_accel_runtime_t *rt);
bool zqnn_accel_load_config(zqnn_accel_runtime_t *rt, uint32_t config_version,
                            const void *config_blob, size_t config_bytes);
zqnn_accel_status_code_t zqnn_accel_start_job(zqnn_accel_runtime_t *rt,
                                               uint64_t job_id,
                                               const int8_t *input,
                                               size_t input_bytes,
                                               uint64_t now_us);
void zqnn_accel_poll(zqnn_accel_runtime_t *rt, uint64_t now_us);
bool zqnn_accel_take_completion(zqnn_accel_runtime_t *rt,
                                zqnn_accel_completion_t *completion);
void zqnn_accel_drain(zqnn_accel_runtime_t *rt);
bool zqnn_accel_drained(const zqnn_accel_runtime_t *rt);
/* Resume admission after a healthy drain; completed results must be consumed first. */
bool zqnn_accel_finish_drain(zqnn_accel_runtime_t *rt);
bool zqnn_accel_soft_reset(zqnn_accel_runtime_t *rt);
uint32_t zqnn_accel_available_slots(const zqnn_accel_runtime_t *rt);
zqnn_accel_state_t zqnn_accel_query_status(const zqnn_accel_runtime_t *rt);

#endif
