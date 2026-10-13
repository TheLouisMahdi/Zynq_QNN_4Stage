/* Compile the REAL runtime against test drivers; this is not a physical-board test. */
#include "accelerator_runtime.h"
#include "mock_drivers.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct {
    u32 enabled[2], irq[2], accel_irq, command, requested_version, active_version, status, flags;
    unsigned reset_count, enable_count[2], flush_count, invalidate_count;
    int fail_direction;
    bool busy[2], done, idle, global_irq, reset_stuck, core_stuck, reject_config, wrong_version, reset_error;
    UINTPTR output;
    XTime now;
    uint8_t config_tag;
    Xil_ExceptionHandler handler[64];
    void *ref[64];
    bool gic_enabled[64];
    bool slcr_unlocked, pl_reset_asserted, pl_reset_failure;
    unsigned pl_resets;
} hw;

static XAxiDma_Config dma_cfg;
static XQnn_accel_Config accel_cfg;
static XScuGic_Config gic_cfg;

static void raise_dma(int direction, u32 irq) {
    hw.irq[direction] |= irq;
    unsigned id = direction == XAXIDMA_DMA_TO_DEVICE ? 61u : 62u;
    if ((hw.enabled[direction] & irq) && hw.gic_enabled[id] && hw.handler[id]) hw.handler[id](hw.ref[id]);
}

static void raise_accel(void) {
    hw.accel_irq = 1;
    if (hw.global_irq && hw.gic_enabled[63] && hw.handler[63]) hw.handler[63](hw.ref[63]);
}

XAxiDma_Config *XAxiDma_LookupConfig(unsigned id) { (void)id; return &dma_cfg; }
int XAxiDma_CfgInitialize(XAxiDma *p, XAxiDma_Config *cfg) { (void)p; (void)cfg; return 0; }
int XAxiDma_HasSg(XAxiDma *p) { (void)p; return 0; }
void XAxiDma_Reset(XAxiDma *p) {
    (void)p; ++hw.reset_count;
    memset(hw.enabled, 0, sizeof(hw.enabled)); /* The actual driver documents this reset behavior. */
    memset(hw.irq, 0, sizeof(hw.irq));
    memset(hw.busy, 0, sizeof(hw.busy));
}
int XAxiDma_ResetIsDone(XAxiDma *p) { (void)p; return !hw.reset_stuck; }
u32 XAxiDma_Busy(XAxiDma *p, int d) { (void)p; return hw.busy[d]; }
u32 XAxiDma_IntrGetIrq(XAxiDma *p, int d) { (void)p; return hw.irq[d]; }
void XAxiDma_IntrAckIrq(XAxiDma *p, u32 mask, int d) { (void)p; hw.irq[d] &= ~mask; }
void XAxiDma_IntrEnable(XAxiDma *p, u32 mask, int d) { (void)p; hw.enabled[d] |= mask; ++hw.enable_count[d]; }
void XAxiDma_IntrDisable(XAxiDma *p, u32 mask, int d) { (void)p; hw.enabled[d] &= ~mask; }
u32 XAxiDma_SimpleTransfer(XAxiDma *p, UINTPTR address, u32 bytes, int d) {
    (void)p;
    assert(address % 64u == 0 && bytes > 0);
    if (hw.fail_direction == d) { hw.fail_direction = -1; return 1; }
    hw.busy[d] = true;
    if (d == XAXIDMA_DEVICE_TO_DMA) { assert(bytes == 12); hw.output = address; }
    if (d == XAXIDMA_DMA_TO_DEVICE && hw.command == 2) {
        hw.config_tag = *(const uint8_t *)address;
        hw.status = hw.reject_config ? 7u : 0u;
        if (!hw.reject_config)
            hw.active_version = hw.requested_version + (hw.wrong_version ? 1u : 0u);
        hw.done = hw.idle = true;
        hw.busy[d] = false;
        raise_dma(d, XAXIDMA_IRQ_IOC_MASK);
        raise_accel();
    }
    return 0;
}
XQnn_accel_Config *XQnn_accel_LookupConfig(unsigned id) { (void)id; return &accel_cfg; }
int XQnn_accel_CfgInitialize(XQnn_accel *p, XQnn_accel_Config *cfg) { (void)p; (void)cfg; return 0; }
void XQnn_accel_Start(XQnn_accel *p) {
    (void)p; hw.done = false; hw.idle = false; hw.flags = hw.status = 0;
    if (hw.command == 4) {
        hw.active_version = 0;
        hw.status = hw.reset_error ? 8u : 0u;
        hw.done = hw.idle = true;
        raise_accel();
    }
}
u32 XQnn_accel_IsDone(XQnn_accel *p) { (void)p; bool done = hw.done; hw.done = false; return done; }
u32 XQnn_accel_IsIdle(XQnn_accel *p) { (void)p; return hw.idle && !hw.core_stuck; }
void XQnn_accel_Set_command(XQnn_accel *p, u32 v) { (void)p; hw.command = v; }
void XQnn_accel_Set_job_id(XQnn_accel *p, uint64_t v) { (void)p; (void)v; }
void XQnn_accel_Set_config_version(XQnn_accel *p, u32 v) { (void)p; hw.requested_version = v; }
void XQnn_accel_Set_input_bytes(XQnn_accel *p, u32 v) { (void)p; (void)v; }
void XQnn_accel_Set_output_bytes(XQnn_accel *p, u32 v) { (void)p; (void)v; }
u32 XQnn_accel_Get_status(XQnn_accel *p) { (void)p; return hw.status; }
u32 XQnn_accel_Get_error_flags(XQnn_accel *p) { (void)p; return hw.flags; }
u32 XQnn_accel_Get_cycle_count(XQnn_accel *p) { (void)p; return 123; }
u32 XQnn_accel_Get_active_config_version(XQnn_accel *p) { (void)p; return hw.active_version; }
u32 XQnn_accel_InterruptGetStatus(XQnn_accel *p) { (void)p; return hw.accel_irq; }
void XQnn_accel_InterruptClear(XQnn_accel *p, u32 mask) {
    (void)p;
    assert((mask & 3u) == mask && (mask & ~hw.accel_irq) == 0);
    hw.accel_irq ^= mask; /* Frozen HLS control RTL: ISR is toggle-on-write. */
}
void XQnn_accel_InterruptEnable(XQnn_accel *p, u32 mask) { (void)p; assert(mask == 1); }
void XQnn_accel_InterruptGlobalEnable(XQnn_accel *p) { (void)p; hw.global_irq = true; }
void XQnn_accel_InterruptGlobalDisable(XQnn_accel *p) { (void)p; hw.global_irq = false; }
XScuGic_Config *XScuGic_LookupConfig(unsigned id) { (void)id; return &gic_cfg; }
int XScuGic_CfgInitialize(XScuGic *p, XScuGic_Config *cfg, UINTPTR a) { (void)p; (void)cfg; (void)a; return 0; }
int XScuGic_Connect(XScuGic *p, unsigned id, Xil_ExceptionHandler h, void *ref) {
    (void)p; assert(id < 64); hw.handler[id] = h; hw.ref[id] = ref; return 0;
}
void XScuGic_SetPriorityTriggerType(XScuGic *p, unsigned id, unsigned a, unsigned b) { (void)p; (void)id; (void)a; (void)b; }
void XScuGic_Enable(XScuGic *p, unsigned id) { (void)p; hw.gic_enabled[id] = true; }
void XScuGic_Disable(XScuGic *p, unsigned id) { (void)p; hw.gic_enabled[id] = false; }
void XScuGic_InterruptHandler(void *ref) { (void)ref; }
void Xil_ExceptionInit(void) {}
void Xil_ExceptionRegisterHandler(unsigned id, Xil_ExceptionHandler h, void *ref) { (void)id; (void)h; (void)ref; }
void Xil_ExceptionEnable(void) {}
void Xil_DCacheFlushRange(INTPTR a, u32 bytes) { assert((UINTPTR)a % 64 == 0 && bytes > 0); ++hw.flush_count; }
void Xil_DCacheInvalidateRange(INTPTR a, u32 bytes) { assert((UINTPTR)a % 64 == 0 && bytes == 12); ++hw.invalidate_count; }
void XTime_GetTime(XTime *t) { hw.now += 1000; *t = hw.now; }
u32 Xil_In32(UINTPTR address) {
    assert(address == 0xF8000240u);
    return 0x120000u | (hw.pl_reset_asserted ? 1u : 0u);
}
void Xil_Out32(UINTPTR address, u32 value) {
    if (address == 0xF8000008u) { assert(value == 0xDF0Du); hw.slcr_unlocked = true; }
    else if (address == 0xF8000004u) { assert(value == 0x767Bu); hw.slcr_unlocked = false; }
    else {
        assert(address == 0xF8000240u && hw.slcr_unlocked && (value & ~1u) == 0x120000u);
        assert(!hw.gic_enabled[61] && !hw.gic_enabled[62] && !hw.gic_enabled[63]);
        if (value & 1u) hw.pl_reset_asserted = true;
        else {
            assert(hw.pl_reset_asserted); hw.pl_reset_asserted = false; ++hw.pl_resets;
            if (!hw.pl_reset_failure) {
                hw.idle = true; hw.core_stuck = false; hw.active_version = 0;
                hw.accel_irq = 0; hw.global_irq = false;
            }
        }
    }
}

static void setup(zqnn_accel_runtime_t *rt) {
    uint8_t cfg[128]; memset(cfg, 0xA1, sizeof(cfg));
    memset(&hw, 0, sizeof(hw)); hw.fail_direction = -1; hw.idle = true;
    assert(zqnn_accel_init(rt));
    assert(zqnn_accel_load_config(rt, 1, cfg, sizeof(cfg)));
    assert(rt->config_loaded && hw.config_tag == 0xA1);
}

static void complete(u32 status, u32 flags) {
    const int32_t logits[3] = {-48, 16, 96};
    hw.status = status; hw.flags = flags; hw.done = hw.idle = true;
    hw.busy[0] = hw.busy[1] = false;
    memcpy((void *)hw.output, logits, sizeof(logits));
    raise_dma(0, XAXIDMA_IRQ_IOC_MASK); raise_dma(1, XAXIDMA_IRQ_IOC_MASK); raise_accel();
}

static void healthy_job(zqnn_accel_runtime_t *rt, uint64_t job) {
    int8_t input[ZQNN_INPUT_BYTES] = {0}; zqnn_accel_completion_t result;
    /* Model old peripheral status with delayed interrupt delivery. */
    hw.irq[0] = hw.irq[1] = XAXIDMA_IRQ_IOC_MASK;
    hw.accel_irq = 1; hw.done = true;
    assert(zqnn_accel_start_job(rt, job, input, sizeof(input), 1000) == ZQNN_ACCEL_OK);
    assert(hw.irq[0] == 0 && hw.irq[1] == 0 && hw.accel_irq == 0);
    zqnn_accel_poll(rt, 1000);
    assert(!zqnn_accel_take_completion(rt, &result)); /* Config IRQs are not inference completion. */
    complete(0, 0); zqnn_accel_poll(rt, 2000);
    assert(zqnn_accel_take_completion(rt, &result));
    assert(result.job_id == job && result.status == ZQNN_ACCEL_OK && result.output_bytes == 12);
    assert(result.logits[0] == -48 && result.logits[2] == 96);
}

static void recover(zqnn_accel_runtime_t *rt) {
    unsigned before[2] = {hw.enable_count[0], hw.enable_count[1]};
    assert(zqnn_accel_soft_reset(rt));
    for (int d = 0; d < 2; ++d) {
        assert(hw.enabled[d] == (XAXIDMA_IRQ_IOC_MASK | XAXIDMA_IRQ_ERROR_MASK));
        assert(hw.enable_count[d] >= before[d] + 1);
    }
    assert(!rt->config_loaded && zqnn_accel_drained(rt));
    assert(zqnn_accel_load_config(rt, 1, NULL, 0));
    assert(rt->config_loaded && rt->config_version == 1 && hw.config_tag == 0xA1);
    healthy_job(rt, 2);
}

int main(void) {
    zqnn_accel_runtime_t rt; zqnn_accel_completion_t result; int8_t input[ZQNN_INPUT_BYTES] = {0};
    for (int d = 0; d < 2; ++d) {
        setup(&rt); hw.fail_direction = d;
        assert(zqnn_accel_start_job(&rt, 1, input, sizeof(input), 1000) == ZQNN_ACCEL_ERR_DMA);
        assert(rt.state == ZQNN_ACCEL_FAULT && !rt.config_loaded && zqnn_accel_available_slots(&rt) == 0);
        recover(&rt);
        if (d == 0) assert(rt.pl_reset_count == 1 && hw.pl_resets == 1 && !hw.slcr_unlocked);
    }
    for (int d = 0; d < 2; ++d) {
        setup(&rt); assert(zqnn_accel_start_job(&rt, 1, input, sizeof(input), 1000) == ZQNN_ACCEL_OK);
        hw.idle = true; raise_dma(d, XAXIDMA_IRQ_ERROR_MASK);
        zqnn_accel_poll(&rt, 2000);
        assert(zqnn_accel_take_completion(&rt, &result));
        assert(result.status == ZQNN_ACCEL_ERR_DMA && result.output_bytes == 0 && result.error_flags);
        recover(&rt);
    }
    for (unsigned scenario = 0; scenario < 3; ++scenario) {
        setup(&rt); assert(zqnn_accel_start_job(&rt, 1, input, sizeof(input), 1000) == ZQNN_ACCEL_OK);
        if (scenario == 0) { hw.idle = true; zqnn_accel_poll(&rt, ZQNN_JOB_TIMEOUT_US + 2000); }
        else { complete(scenario == 1 ? 6u : 0u, scenario == 2 ? 32u : 0u); zqnn_accel_poll(&rt, 2000); }
        assert(zqnn_accel_take_completion(&rt, &result) && result.status != ZQNN_ACCEL_OK && result.output_bytes == 0);
        recover(&rt);
    }
    setup(&rt);
    uint8_t candidate[128]; memset(candidate, 0xB2, sizeof(candidate));
    hw.reject_config = true;
    assert(!zqnn_accel_load_config(&rt, 2, candidate, sizeof(candidate)));
    assert(rt.state == ZQNN_ACCEL_IDLE && rt.config_version == 1 && rt.config_loaded);
    hw.reject_config = false; recover(&rt); /* Cached A survived rejected B. */
    setup(&rt); hw.wrong_version = true;
    assert(!zqnn_accel_load_config(&rt, 2, candidate, sizeof(candidate)) && rt.state == ZQNN_ACCEL_FAULT);
    hw.wrong_version = false; recover(&rt);
    for (unsigned scenario = 0; scenario < 3; ++scenario) {
        setup(&rt);
        hw.reset_stuck = scenario == 0; hw.core_stuck = scenario == 1; hw.reset_error = scenario == 2;
        hw.pl_reset_failure = scenario == 1;
        assert(!zqnn_accel_soft_reset(&rt));
        assert(rt.state == ZQNN_ACCEL_FAULT && rt.draining && !rt.config_loaded);
        assert(zqnn_accel_available_slots(&rt) == 0 && hw.now < 120000);
    }
    setup(&rt); assert(zqnn_accel_soft_reset(&rt)); hw.reject_config = true;
    assert(!zqnn_accel_load_config(&rt, 1, NULL, 0) && rt.state == ZQNN_ACCEL_FAULT);
    setup(&rt); hw.core_stuck = true;
    assert(zqnn_accel_soft_reset(&rt) && rt.pl_reset_count == 1);
    assert(zqnn_accel_load_config(&rt, 1, NULL, 0)); healthy_job(&rt, 9);
    puts("REAL runtime with driver mocks: RX/TX errors, IRQ re-arm, bounded reset, QCFG cache and fresh inference: PASS");
    return 0;
}
