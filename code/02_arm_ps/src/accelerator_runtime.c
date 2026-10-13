#include "accelerator_runtime.h"

#include <string.h>

#if !ZQNN_ACCEL_STUB && defined(ZQNN_PLATFORM_VITIS)
#include "xaxidma.h"
#include "xil_cache.h"
#include "xil_exception.h"
#include "xparameters.h"
#include "xqnn_accel.h"
#include "xscugic.h"
#include "xtime_l.h"
#include "xil_io.h"

#ifndef ZQNN_DMA_DEVICE_ID
#define ZQNN_DMA_DEVICE_ID XPAR_AXIDMA_0_DEVICE_ID
#endif
#ifndef ZQNN_ACCEL_DEVICE_ID
#define ZQNN_ACCEL_DEVICE_ID XPAR_QNN_ACCEL_0_DEVICE_ID
#endif
#ifndef ZQNN_GIC_DEVICE_ID
#if defined(XPAR_SCUGIC_SINGLE_DEVICE_ID)
#define ZQNN_GIC_DEVICE_ID XPAR_SCUGIC_SINGLE_DEVICE_ID
#else
#define ZQNN_GIC_DEVICE_ID XPAR_SCUGIC_0_DEVICE_ID
#endif
#endif
#ifndef ZQNN_DMA_MM2S_IRQ_ID
#define ZQNN_DMA_MM2S_IRQ_ID XPAR_FABRIC_AXI_DMA_0_MM2S_INTROUT_INTR
#endif
#ifndef ZQNN_DMA_S2MM_IRQ_ID
#define ZQNN_DMA_S2MM_IRQ_ID XPAR_FABRIC_AXI_DMA_0_S2MM_INTROUT_INTR
#endif
#ifndef ZQNN_ACCEL_IRQ_ID
#define ZQNN_ACCEL_IRQ_ID XPAR_FABRIC_QNN_ACCEL_0_INTERRUPT_INTR
#endif

#define IRQ_MM2S_DONE  (1u << 0)
#define IRQ_S2MM_DONE  (1u << 1)
#define IRQ_ACCEL_DONE (1u << 2)
#define IRQ_ALL_DONE   (IRQ_MM2S_DONE | IRQ_S2MM_DONE | IRQ_ACCEL_DONE)

static XAxiDma g_dma;
static XQnn_accel g_accel;
static XScuGic g_gic;
static volatile uint32_t g_done_flags;
static volatile uint32_t g_dma_error;
static uint32_t g_cached_config_version;
static size_t g_cached_config_bytes;
static uint8_t g_config[ZQNN_MAX_PAYLOAD_BYTES] __attribute__((aligned(64)));
static uint8_t g_config_candidate[ZQNN_MAX_PAYLOAD_BYTES] __attribute__((aligned(64)));

static uint64_t hw_now_us(void) {
    XTime ticks;
    XTime_GetTime(&ticks);
    return (ticks / COUNTS_PER_SECOND) * 1000000ull +
           ((ticks % COUNTS_PER_SECOND) * 1000000ull) / COUNTS_PER_SECOND;
}

static void dma_isr(void *ref) {
    int direction = (int)(intptr_t)ref;
    uint32_t irq = XAxiDma_IntrGetIrq(&g_dma, direction);
    XAxiDma_IntrAckIrq(&g_dma, irq, direction);
    if (irq & XAXIDMA_IRQ_ERROR_MASK) g_dma_error |= irq;
    if (irq & XAXIDMA_IRQ_IOC_MASK)
        g_done_flags |= direction == XAXIDMA_DMA_TO_DEVICE ? IRQ_MM2S_DONE : IRQ_S2MM_DONE;
}

static void accel_isr(void *ref) {
    uint32_t irq;
    (void)ref;
    irq = XQnn_accel_InterruptGetStatus(&g_accel);
    XQnn_accel_InterruptClear(&g_accel, irq);
    if (irq & 1u) g_done_flags |= IRQ_ACCEL_DONE;
}

static bool init_interrupts(void) {
    XScuGic_Config *cfg = XScuGic_LookupConfig(ZQNN_GIC_DEVICE_ID);
    if (!cfg || XScuGic_CfgInitialize(&g_gic, cfg, cfg->CpuBaseAddress) != XST_SUCCESS)
        return false;
    Xil_ExceptionInit();
    Xil_ExceptionRegisterHandler(XIL_EXCEPTION_ID_INT,
                                 (Xil_ExceptionHandler)XScuGic_InterruptHandler, &g_gic);
    if (XScuGic_Connect(&g_gic, ZQNN_DMA_MM2S_IRQ_ID, dma_isr,
                        (void *)(intptr_t)XAXIDMA_DMA_TO_DEVICE) != XST_SUCCESS ||
        XScuGic_Connect(&g_gic, ZQNN_DMA_S2MM_IRQ_ID, dma_isr,
                        (void *)(intptr_t)XAXIDMA_DEVICE_TO_DMA) != XST_SUCCESS ||
        XScuGic_Connect(&g_gic, ZQNN_ACCEL_IRQ_ID, accel_isr, NULL) != XST_SUCCESS)
        return false;
    XScuGic_SetPriorityTriggerType(&g_gic, ZQNN_DMA_MM2S_IRQ_ID, 0xA0u, 0x3u);
    XScuGic_SetPriorityTriggerType(&g_gic, ZQNN_DMA_S2MM_IRQ_ID, 0xA0u, 0x3u);
    XScuGic_SetPriorityTriggerType(&g_gic, ZQNN_ACCEL_IRQ_ID, 0xA0u, 0x3u);
    XScuGic_Enable(&g_gic, ZQNN_DMA_MM2S_IRQ_ID);
    XScuGic_Enable(&g_gic, ZQNN_DMA_S2MM_IRQ_ID);
    XScuGic_Enable(&g_gic, ZQNN_ACCEL_IRQ_ID);
    Xil_ExceptionEnable();
    return true;
}

static void arm_dma_interrupts(void) {
    XAxiDma_IntrAckIrq(&g_dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DMA_TO_DEVICE);
    XAxiDma_IntrAckIrq(&g_dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DEVICE_TO_DMA);
    XAxiDma_IntrEnable(&g_dma, (XAXIDMA_IRQ_IOC_MASK | XAXIDMA_IRQ_ERROR_MASK),
                       XAXIDMA_DMA_TO_DEVICE);
    XAxiDma_IntrEnable(&g_dma, (XAXIDMA_IRQ_IOC_MASK | XAXIDMA_IRQ_ERROR_MASK),
                       XAXIDMA_DEVICE_TO_DMA);
}

static bool reset_dma(void) {
    uint64_t deadline = hw_now_us() + ZQNN_DMA_TIMEOUT_US;
    XAxiDma_IntrDisable(&g_dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DMA_TO_DEVICE);
    XAxiDma_IntrDisable(&g_dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DEVICE_TO_DMA);
    XAxiDma_Reset(&g_dma);
    while (!XAxiDma_ResetIsDone(&g_dma))
        if (hw_now_us() >= deadline) return false;
    g_done_flags = 0;
    g_dma_error = 0;
    /* DMA reset disables both channel interrupt enables. */
    arm_dma_interrupts();
    return true;
}

static bool reset_fabric(zqnn_accel_runtime_t *rt) {
    /* Frozen BD routes PS FCLK_RESET0_N through proc_sys_reset to HLS, DMA
     * and AXI fabric. SLCR FPGA_RST_CTRL bit 0 drives that existing reset.
     * Register/mask provenance: frozen ps7_init.c, ps7_post_config(). */
    const UINTPTR unlock = 0xF8000008u, lock = 0xF8000004u, control = 0xF8000240u;
    uint32_t saved = Xil_In32(control);
    uint64_t release_at;
    if (saved & 1u) return false;
    XScuGic_Disable(&g_gic, ZQNN_DMA_MM2S_IRQ_ID);
    XScuGic_Disable(&g_gic, ZQNN_DMA_S2MM_IRQ_ID);
    XScuGic_Disable(&g_gic, ZQNN_ACCEL_IRQ_ID);
    Xil_Out32(unlock, 0xDF0Du);
    Xil_Out32(control, saved | 1u);
    release_at = hw_now_us() + 100u;
    while (hw_now_us() < release_at) { }
    Xil_Out32(control, saved);
    Xil_Out32(lock, 0x767Bu);
    ++rt->pl_reset_count;
    if (Xil_In32(control) != saved) return false;
    release_at = hw_now_us() + 100u;
    while (hw_now_us() < release_at) { }
    g_done_flags = g_dma_error = 0;
    return true;
}

static bool wait_core_idle(void) {
    uint64_t deadline = hw_now_us() + ZQNN_DMA_TIMEOUT_US;
    while (!XQnn_accel_IsIdle(&g_accel))
        if (hw_now_us() >= deadline) return false;
    return true;
}

static bool accelerator_done(void) {
    return (g_done_flags & IRQ_ACCEL_DONE) != 0 || XQnn_accel_IsDone(&g_accel);
}

static void prepare_command(void) {
    /* Serialize all three completion sources before discarding their old flags. */
    XScuGic_Disable(&g_gic, ZQNN_DMA_MM2S_IRQ_ID);
    XScuGic_Disable(&g_gic, ZQNN_DMA_S2MM_IRQ_ID);
    XScuGic_Disable(&g_gic, ZQNN_ACCEL_IRQ_ID);
    XAxiDma_IntrAckIrq(&g_dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DMA_TO_DEVICE);
    XAxiDma_IntrAckIrq(&g_dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DEVICE_TO_DMA);
    uint32_t pending = XQnn_accel_InterruptGetStatus(&g_accel);
    if (pending) XQnn_accel_InterruptClear(&g_accel, pending);
    (void)XQnn_accel_IsDone(&g_accel); /* Clear a prior command's ap_done latch. */
    g_done_flags = 0;
    g_dma_error = 0;
    XScuGic_Enable(&g_gic, ZQNN_DMA_MM2S_IRQ_ID);
    XScuGic_Enable(&g_gic, ZQNN_DMA_S2MM_IRQ_ID);
    XScuGic_Enable(&g_gic, ZQNN_ACCEL_IRQ_ID);
}

static zqnn_accel_status_code_t map_hw_status(uint32_t status) {
    if (status == 0u) return ZQNN_ACCEL_OK;
    if (status == 1u || status == 4u || status == 5u || status == 7u)
        return ZQNN_ACCEL_ERR_CONFIG;
    if (status == 2u) return ZQNN_ACCEL_ERR_BUSY;
    if (status == 6u) return ZQNN_ACCEL_ERR_OUTPUT;
    return ZQNN_ACCEL_ERR_INTERNAL;
}

static void set_command(uint32_t command, uint64_t job_id, uint32_t config_version,
                        uint32_t input_bytes, uint32_t output_bytes) {
    XQnn_accel_Set_command(&g_accel, command);
    XQnn_accel_Set_job_id(&g_accel, job_id);
    XQnn_accel_Set_config_version(&g_accel, config_version);
    XQnn_accel_Set_input_bytes(&g_accel, input_bytes);
    XQnn_accel_Set_output_bytes(&g_accel, output_bytes);
}
#endif

static bool slot_processing(const zqnn_accel_slot_t *slot) {
    return slot->state != ZQNN_BUF_FREE && slot->state != ZQNN_BUF_PS_RESULT_READY;
}

static bool any_in_use(const zqnn_accel_runtime_t *rt) {
    unsigned i;
    for (i = 0; i < ZQNN_ACCEL_BUFFER_COUNT; ++i)
        if (rt->slots[i].state != ZQNN_BUF_FREE) return true;
    return false;
}

static zqnn_accel_status_code_t latch_fault(zqnn_accel_runtime_t *rt,
                                           zqnn_accel_status_code_t status) {
    if (rt->state != ZQNN_ACCEL_FAULT) {
        if (status == ZQNN_ACCEL_ERR_TIMEOUT) ++rt->timeout_count;
        else ++rt->error_count;
    }
    rt->state = ZQNN_ACCEL_FAULT;
    rt->draining = true;
    rt->config_loaded = false;
    return status;
}

bool zqnn_accel_init(zqnn_accel_runtime_t *rt) {
    if (!rt) return false;
    memset(rt, 0, sizeof(*rt));
#if ZQNN_ACCEL_STUB
    rt->state = ZQNN_ACCEL_IDLE;
    return true;
#elif defined(ZQNN_PLATFORM_VITIS)
    XAxiDma_Config *dma_cfg = XAxiDma_LookupConfig(ZQNN_DMA_DEVICE_ID);
    XQnn_accel_Config *accel_cfg = XQnn_accel_LookupConfig(ZQNN_ACCEL_DEVICE_ID);
    if (!dma_cfg || !accel_cfg ||
        XAxiDma_CfgInitialize(&g_dma, dma_cfg) != XST_SUCCESS || XAxiDma_HasSg(&g_dma) ||
        XQnn_accel_CfgInitialize(&g_accel, accel_cfg) != XST_SUCCESS || !init_interrupts()) {
        rt->state = ZQNN_ACCEL_FAULT;
        return false;
    }
    XAxiDma_IntrDisable(&g_dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DMA_TO_DEVICE);
    XAxiDma_IntrDisable(&g_dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DEVICE_TO_DMA);
    arm_dma_interrupts();
    XQnn_accel_InterruptEnable(&g_accel, 1u);
    XQnn_accel_InterruptGlobalEnable(&g_accel);
    rt->state = ZQNN_ACCEL_IDLE;
    return true;
#else
    rt->state = ZQNN_ACCEL_FAULT;
    return false;
#endif
}

bool zqnn_accel_load_config(zqnn_accel_runtime_t *rt, uint32_t config_version,
                            const void *config_blob, size_t config_bytes) {
    if (!rt || rt->state != ZQNN_ACCEL_IDLE || any_in_use(rt) || !config_version)
        return false;
#if ZQNN_ACCEL_STUB
    (void)config_blob;
    (void)config_bytes;
#ifdef ZQNN_HOST_TEST
    if (rt->test_config_failure) {
        rt->test_config_failure = false;
        (void)latch_fault(rt, ZQNN_ACCEL_ERR_CONFIG);
        return false;
    }
#endif
    rt->config_version = config_version;
    rt->config_loaded = true;
    return true;
#elif defined(ZQNN_PLATFORM_VITIS)
    uint64_t deadline;
    const uint8_t *transfer;
    size_t transfer_bytes;
    if (config_blob) {
        if (!config_bytes || config_bytes > sizeof(g_config)) return false;
        memcpy(g_config_candidate, config_blob, config_bytes);
        transfer = g_config_candidate;
        transfer_bytes = config_bytes;
    } else if (!g_cached_config_bytes || g_cached_config_version != config_version) {
        return false;
    } else {
        transfer = g_config;
        transfer_bytes = g_cached_config_bytes;
    }
    Xil_DCacheFlushRange((INTPTR)transfer, (u32)transfer_bytes);
    prepare_command();
    set_command(2u, 0u, config_version, (uint32_t)transfer_bytes, 0u);
    XQnn_accel_Start(&g_accel);
    if (XAxiDma_SimpleTransfer(&g_dma, (UINTPTR)transfer, (u32)transfer_bytes,
                               XAXIDMA_DMA_TO_DEVICE) != XST_SUCCESS) {
        (void)latch_fault(rt, ZQNN_ACCEL_ERR_DMA);
        return false;
    }
    deadline = hw_now_us() + ZQNN_DMA_TIMEOUT_US;
    while ((XAxiDma_Busy(&g_dma, XAXIDMA_DMA_TO_DEVICE) || !accelerator_done()) &&
           !g_dma_error) {
        if (hw_now_us() >= deadline) {
            (void)latch_fault(rt, ZQNN_ACCEL_ERR_TIMEOUT);
            return false;
        }
    }
    if (g_dma_error) {
        (void)latch_fault(rt, ZQNN_ACCEL_ERR_DMA);
        return false;
    }
    if (XQnn_accel_Get_status(&g_accel) != 0u) {
        /* Rejected QCFG must not overwrite the last successfully loaded cache. */
        if (!config_blob || XQnn_accel_Get_active_config_version(&g_accel) !=
            (rt->config_loaded ? rt->config_version : 0u))
            (void)latch_fault(rt, ZQNN_ACCEL_ERR_CONFIG);
        return false;
    }
    if (XQnn_accel_Get_active_config_version(&g_accel) != config_version) {
        (void)latch_fault(rt, ZQNN_ACCEL_ERR_CONFIG);
        return false;
    }
    if (config_blob) {
        memcpy(g_config, g_config_candidate, config_bytes);
        g_cached_config_bytes = config_bytes;
        g_cached_config_version = config_version;
    }
    rt->config_version = config_version;
    rt->config_loaded = true;
    return true;
#else
    (void)config_blob;
    (void)config_bytes;
    return false;
#endif
}

static zqnn_accel_slot_t *find_free(zqnn_accel_runtime_t *rt) {
    unsigned i;
    for (i = 0; i < ZQNN_ACCEL_BUFFER_COUNT; ++i)
        if (rt->slots[i].state == ZQNN_BUF_FREE) return &rt->slots[i];
    return NULL;
}

zqnn_accel_status_code_t zqnn_accel_start_job(zqnn_accel_runtime_t *rt,
                                               uint64_t job_id,
                                               const int8_t *input,
                                               size_t input_bytes,
                                               uint64_t now_us) {
    zqnn_accel_slot_t *slot;
    if (!rt || !input || input_bytes != ZQNN_INPUT_BYTES || !job_id)
        return ZQNN_ACCEL_ERR_INTERNAL;
    if (rt->state == ZQNN_ACCEL_FAULT) return ZQNN_ACCEL_ERR_INTERNAL;
    if (!rt->config_loaded) return ZQNN_ACCEL_ERR_CONFIG;
    if (rt->draining || rt->state != ZQNN_ACCEL_IDLE) return ZQNN_ACCEL_ERR_BUSY;
    slot = find_free(rt);
    if (!slot) return ZQNN_ACCEL_ERR_BUSY;
    memset(slot, 0, sizeof(*slot));
    slot->state = ZQNN_BUF_PS_PREPARING;
    slot->job_id = job_id;
    slot->started_us = now_us;
    slot->completion_status = ZQNN_ACCEL_OK;
    memcpy(slot->input, input, input_bytes);

#if ZQNN_ACCEL_STUB
#ifdef ZQNN_HOST_TEST
    if (rt->test_start_failure != ZQNN_ACCEL_OK) {
        zqnn_accel_status_code_t failure = rt->test_start_failure;
        rt->test_start_failure = ZQNN_ACCEL_OK;
        slot->state = ZQNN_BUF_FREE;
        return latch_fault(rt, failure);
    }
#endif
    slot->state = ZQNN_BUF_PL_PROCESSING;
    rt->state = ZQNN_ACCEL_BUSY;
    return ZQNN_ACCEL_OK;
#elif defined(ZQNN_PLATFORM_VITIS)
    Xil_DCacheFlushRange((INTPTR)slot->input, (u32)input_bytes);
    Xil_DCacheInvalidateRange((INTPTR)slot->output, (u32)sizeof(slot->output));
    prepare_command();
    if (XAxiDma_SimpleTransfer(&g_dma, (UINTPTR)slot->output, (u32)sizeof(slot->output),
                               XAXIDMA_DEVICE_TO_DMA) != XST_SUCCESS) {
        slot->state = ZQNN_BUF_FREE;
        return latch_fault(rt, ZQNN_ACCEL_ERR_DMA);
    }
    set_command(3u, job_id, rt->config_version, (uint32_t)input_bytes,
                (uint32_t)sizeof(slot->output));
    XQnn_accel_Start(&g_accel);
    if (XAxiDma_SimpleTransfer(&g_dma, (UINTPTR)slot->input, (u32)input_bytes,
                               XAXIDMA_DMA_TO_DEVICE) != XST_SUCCESS) {
        return latch_fault(rt, ZQNN_ACCEL_ERR_DMA);
    }
    slot->state = ZQNN_BUF_PL_PROCESSING;
    rt->state = ZQNN_ACCEL_BUSY;
    return ZQNN_ACCEL_OK;
#else
    slot->state = ZQNN_BUF_FREE;
    return ZQNN_ACCEL_ERR_INTERNAL;
#endif
}

#if ZQNN_ACCEL_STUB
static void stub_finish(zqnn_accel_slot_t *slot) {
    long sum = 0;
    unsigned i;
    for (i = 0; i < 96u; ++i) sum += slot->input[i];
    if (sum < -256) {
        slot->output[0] = 96; slot->output[1] = 16; slot->output[2] = -48;
    } else if (sum > 256) {
        slot->output[0] = -48; slot->output[1] = 16; slot->output[2] = 96;
    } else {
        slot->output[0] = 8; slot->output[1] = 80; slot->output[2] = 8;
    }
    slot->cycle_count = 70000u;
    slot->state = ZQNN_BUF_PS_RESULT_READY;
}
#endif

void zqnn_accel_poll(zqnn_accel_runtime_t *rt, uint64_t now_us) {
    unsigned i;
    if (!rt) return;
    if (rt->state == ZQNN_ACCEL_FAULT) return;
    for (i = 0; i < ZQNN_ACCEL_BUFFER_COUNT; ++i) {
        zqnn_accel_slot_t *slot = &rt->slots[i];
        if (!slot_processing(slot)) continue;
        if (now_us >= slot->started_us && now_us - slot->started_us > ZQNN_JOB_TIMEOUT_US) {
            slot->completion_status = ZQNN_ACCEL_ERR_TIMEOUT;
            slot->error_flags = 1u;
            slot->state = ZQNN_BUF_PS_RESULT_READY;
            (void)latch_fault(rt, ZQNN_ACCEL_ERR_TIMEOUT);
            continue;
        }
#if ZQNN_ACCEL_STUB
        if (now_us - slot->started_us >= 1000u) stub_finish(slot);
#elif defined(ZQNN_PLATFORM_VITIS)
        if (g_dma_error) {
            slot->completion_status = ZQNN_ACCEL_ERR_DMA;
            slot->error_flags = g_dma_error;
            slot->state = ZQNN_BUF_PS_RESULT_READY;
            (void)latch_fault(rt, ZQNN_ACCEL_ERR_DMA);
        } else if ((g_done_flags & IRQ_ALL_DONE) == IRQ_ALL_DONE ||
                   (!XAxiDma_Busy(&g_dma, XAXIDMA_DMA_TO_DEVICE) &&
                    !XAxiDma_Busy(&g_dma, XAXIDMA_DEVICE_TO_DMA) &&
                    accelerator_done())) {
            Xil_DCacheInvalidateRange((INTPTR)slot->output, (u32)sizeof(slot->output));
            slot->completion_status = map_hw_status(XQnn_accel_Get_status(&g_accel));
            slot->error_flags = XQnn_accel_Get_error_flags(&g_accel);
            slot->cycle_count = XQnn_accel_Get_cycle_count(&g_accel);
            slot->state = ZQNN_BUF_PS_RESULT_READY;
            if (slot->completion_status == ZQNN_ACCEL_OK &&
                XQnn_accel_Get_active_config_version(&g_accel) != rt->config_version)
                slot->completion_status = ZQNN_ACCEL_ERR_CONFIG;
            if (slot->completion_status == ZQNN_ACCEL_OK && slot->error_flags)
                slot->completion_status = ZQNN_ACCEL_ERR_OUTPUT;
            if (slot->completion_status != ZQNN_ACCEL_OK || slot->error_flags) {
                (void)latch_fault(rt, slot->completion_status);
            }
        }
#endif
        if (slot->state == ZQNN_BUF_PS_RESULT_READY) slot->finished_us = now_us;
    }
    if (rt->state != ZQNN_ACCEL_FAULT)
        rt->state = any_in_use(rt) ? ZQNN_ACCEL_BUSY : ZQNN_ACCEL_IDLE;
}

bool zqnn_accel_take_completion(zqnn_accel_runtime_t *rt,
                                zqnn_accel_completion_t *completion) {
    unsigned i;
    if (!rt || !completion) return false;
    for (i = 0; i < ZQNN_ACCEL_BUFFER_COUNT; ++i) {
        zqnn_accel_slot_t *slot = &rt->slots[i];
        if (slot->state != ZQNN_BUF_PS_RESULT_READY) continue;
        memset(completion, 0, sizeof(*completion));
        completion->job_id = slot->job_id;
        completion->status = slot->completion_status;
        completion->error_flags = slot->error_flags;
        if (completion->status == ZQNN_ACCEL_OK && !completion->error_flags) {
            memcpy(completion->logits, slot->output, sizeof(completion->logits));
            completion->output_bytes = sizeof(completion->logits);
            /* Inclusive DMA/job wall time; algorithm counter is not a HW timer. */
            completion->accelerator_us = slot->finished_us >= slot->started_us ?
                slot->finished_us - slot->started_us : 0;
            completion->algorithm_cycles = slot->cycle_count;
        }
        memset(slot, 0, sizeof(*slot));
        if (!any_in_use(rt) && rt->state != ZQNN_ACCEL_FAULT) rt->state = ZQNN_ACCEL_IDLE;
        return true;
    }
    return false;
}

void zqnn_accel_drain(zqnn_accel_runtime_t *rt) {
    if (rt) rt->draining = true;
}

bool zqnn_accel_drained(const zqnn_accel_runtime_t *rt) {
    return rt && !any_in_use(rt);
}

bool zqnn_accel_finish_drain(zqnn_accel_runtime_t *rt) {
    if (!rt || rt->state != ZQNN_ACCEL_IDLE || any_in_use(rt)) return false;
    rt->draining = false;
    return true;
}

bool zqnn_accel_soft_reset(zqnn_accel_runtime_t *rt) {
    unsigned i;
    if (!rt) return false;
    /* Fail closed throughout reset, including any timeout/failure return. */
    rt->state = ZQNN_ACCEL_FAULT;
    rt->draining = true;
    rt->config_loaded = false;
#if !ZQNN_ACCEL_STUB && !defined(ZQNN_PLATFORM_VITIS)
    return false;
#endif
#if ZQNN_ACCEL_STUB && defined(ZQNN_HOST_TEST)
    if (rt->test_reset_failure) {
        rt->test_reset_failure = false;
        return false;
    }
#endif
#if !ZQNN_ACCEL_STUB && defined(ZQNN_PLATFORM_VITIS)
    uint64_t deadline;
    XQnn_accel_InterruptGlobalDisable(&g_accel);
    if (!reset_dma() || !wait_core_idle()) {
        /* At most one fabric reset per recovery; no command can release an
         * HLS blocking read. Failed reset stays FAULT with zero admission. */
        if (!reset_fabric(rt) || !reset_dma() || !wait_core_idle()) return false;
    }
    prepare_command();
    set_command(4u, 0u, 0u, 0u, 0u);
    XQnn_accel_Start(&g_accel);
    deadline = hw_now_us() + ZQNN_DMA_TIMEOUT_US;
    while (!accelerator_done())
        if (hw_now_us() >= deadline) return false;
    if (XQnn_accel_Get_status(&g_accel) != 0u ||
        XQnn_accel_Get_active_config_version(&g_accel) != 0u) return false;
    prepare_command();
    XQnn_accel_InterruptEnable(&g_accel, 1u);
    XQnn_accel_InterruptGlobalEnable(&g_accel);
#endif
    for (i = 0; i < ZQNN_ACCEL_BUFFER_COUNT; ++i)
        memset(&rt->slots[i], 0, sizeof(rt->slots[i]));
    rt->config_loaded = false;
    rt->config_version = 0;
    rt->draining = false;
    rt->state = ZQNN_ACCEL_IDLE;
    return true;
}

uint32_t zqnn_accel_available_slots(const zqnn_accel_runtime_t *rt) {
    uint32_t free_count = 0;
    unsigned i;
    if (!rt || rt->draining || rt->state == ZQNN_ACCEL_FAULT || !rt->config_loaded)
        return 0;
    for (i = 0; i < ZQNN_ACCEL_BUFFER_COUNT; ++i)
        if (rt->slots[i].state == ZQNN_BUF_FREE) ++free_count;
    return free_count;
}

zqnn_accel_state_t zqnn_accel_query_status(const zqnn_accel_runtime_t *rt) {
    return rt ? rt->state : ZQNN_ACCEL_FAULT;
}
