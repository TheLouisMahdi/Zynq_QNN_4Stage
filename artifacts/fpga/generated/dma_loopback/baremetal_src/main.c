#include "xaxidma.h"
#include "xil_cache.h"
#include "xil_exception.h"
#include "xil_printf.h"
#include "xparameters.h"
#include "xscugic.h"
#include "xtime_l.h"

#include <stdint.h>
#include <string.h>

#define TEST_BYTES 12288u
#define TIMEOUT_US 50000u

#ifndef XPAR_AXIDMA_0_DEVICE_ID
#error "AXI DMA device ID missing from the Stage-3 loopback XSA"
#endif
#if defined(XPAR_SCUGIC_SINGLE_DEVICE_ID)
#define GIC_DEVICE_ID XPAR_SCUGIC_SINGLE_DEVICE_ID
#elif defined(XPAR_SCUGIC_0_DEVICE_ID)
#define GIC_DEVICE_ID XPAR_SCUGIC_0_DEVICE_ID
#else
#error "SCUGIC device ID missing"
#endif
#if !defined(XPAR_FABRIC_AXI_DMA_0_MM2S_INTROUT_INTR) || !defined(XPAR_FABRIC_AXI_DMA_0_S2MM_INTROUT_INTR)
#error "DMA interrupt IDs missing; verify xlconcat -> IRQ_F2P in the loopback design"
#endif

static XAxiDma dma;
static XScuGic gic;
static uint8_t tx[TEST_BYTES] __attribute__((aligned(64)));
static uint8_t rx[TEST_BYTES] __attribute__((aligned(64)));
static volatile int tx_done, rx_done, dma_error;

static uint64_t now_us(void) {
    XTime t;
    XTime_GetTime(&t);
    return ((uint64_t)t * 1000000ull) / COUNTS_PER_SECOND;
}

static int wait_not_busy(int direction, uint64_t timeout_us) {
    const uint64_t start = now_us();
    while (XAxiDma_Busy(&dma, direction)) {
        if (now_us() - start > timeout_us) return XST_FAILURE;
    }
    return XST_SUCCESS;
}

static int verify(void) {
    Xil_DCacheInvalidateRange((INTPTR)rx, TEST_BYTES);
    return memcmp(tx, rx, TEST_BYTES) == 0 ? XST_SUCCESS : XST_FAILURE;
}

static int reset_dma(void) {
    XAxiDma_Reset(&dma);
    const uint64_t start = now_us();
    while (!XAxiDma_ResetIsDone(&dma))
        if (now_us() - start > TIMEOUT_US) return XST_FAILURE;
    return XST_SUCCESS;
}

static int run_polling(void) {
    memset(rx, 0, sizeof(rx));
    Xil_DCacheFlushRange((INTPTR)tx, TEST_BYTES);
    Xil_DCacheInvalidateRange((INTPTR)rx, TEST_BYTES);
    XAxiDma_IntrDisable(&dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DMA_TO_DEVICE);
    XAxiDma_IntrDisable(&dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DEVICE_TO_DMA);

    if (XAxiDma_SimpleTransfer(&dma, (UINTPTR)rx, TEST_BYTES, XAXIDMA_DEVICE_TO_DMA) != XST_SUCCESS)
        return XST_FAILURE;
    if (XAxiDma_SimpleTransfer(&dma, (UINTPTR)tx, TEST_BYTES, XAXIDMA_DMA_TO_DEVICE) != XST_SUCCESS)
        return XST_FAILURE;
    if (wait_not_busy(XAXIDMA_DMA_TO_DEVICE, TIMEOUT_US) != XST_SUCCESS ||
        wait_not_busy(XAXIDMA_DEVICE_TO_DMA, TIMEOUT_US) != XST_SUCCESS)
        return XST_FAILURE;
    return verify();
}

static void tx_isr(void *ref) {
    XAxiDma *d = (XAxiDma *)ref;
    const uint32_t irq = XAxiDma_IntrGetIrq(d, XAXIDMA_DMA_TO_DEVICE);
    XAxiDma_IntrAckIrq(d, irq, XAXIDMA_DMA_TO_DEVICE);
    if (!(irq & XAXIDMA_IRQ_ALL_MASK)) return;
    if (irq & XAXIDMA_IRQ_ERROR_MASK) { dma_error = 1; return; }
    if (irq & XAXIDMA_IRQ_IOC_MASK) tx_done = 1;
}

static void rx_isr(void *ref) {
    XAxiDma *d = (XAxiDma *)ref;
    const uint32_t irq = XAxiDma_IntrGetIrq(d, XAXIDMA_DEVICE_TO_DMA);
    XAxiDma_IntrAckIrq(d, irq, XAXIDMA_DEVICE_TO_DMA);
    if (!(irq & XAXIDMA_IRQ_ALL_MASK)) return;
    if (irq & XAXIDMA_IRQ_ERROR_MASK) { dma_error = 1; return; }
    if (irq & XAXIDMA_IRQ_IOC_MASK) rx_done = 1;
}

static int setup_irqs(void) {
    XScuGic_Config *cfg = XScuGic_LookupConfig(GIC_DEVICE_ID);
    if (!cfg || XScuGic_CfgInitialize(&gic, cfg, cfg->CpuBaseAddress) != XST_SUCCESS) return XST_FAILURE;
    if (XScuGic_Connect(&gic, XPAR_FABRIC_AXI_DMA_0_MM2S_INTROUT_INTR,
                        (Xil_InterruptHandler)tx_isr, &dma) != XST_SUCCESS) return XST_FAILURE;
    if (XScuGic_Connect(&gic, XPAR_FABRIC_AXI_DMA_0_S2MM_INTROUT_INTR,
                        (Xil_InterruptHandler)rx_isr, &dma) != XST_SUCCESS) return XST_FAILURE;
    XScuGic_Enable(&gic, XPAR_FABRIC_AXI_DMA_0_MM2S_INTROUT_INTR);
    XScuGic_Enable(&gic, XPAR_FABRIC_AXI_DMA_0_S2MM_INTROUT_INTR);
    Xil_ExceptionInit();
    Xil_ExceptionRegisterHandler(XIL_EXCEPTION_ID_INT,
                                 (Xil_ExceptionHandler)XScuGic_InterruptHandler, &gic);
    Xil_ExceptionEnable();
    return XST_SUCCESS;
}

static int run_interrupt(void) {
    memset(rx, 0, sizeof(rx));
    tx_done = rx_done = dma_error = 0;
    Xil_DCacheFlushRange((INTPTR)tx, TEST_BYTES);
    Xil_DCacheInvalidateRange((INTPTR)rx, TEST_BYTES);
    XAxiDma_IntrEnable(&dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DMA_TO_DEVICE);
    XAxiDma_IntrEnable(&dma, XAXIDMA_IRQ_ALL_MASK, XAXIDMA_DEVICE_TO_DMA);

    if (XAxiDma_SimpleTransfer(&dma, (UINTPTR)rx, TEST_BYTES, XAXIDMA_DEVICE_TO_DMA) != XST_SUCCESS)
        return XST_FAILURE;
    if (XAxiDma_SimpleTransfer(&dma, (UINTPTR)tx, TEST_BYTES, XAXIDMA_DMA_TO_DEVICE) != XST_SUCCESS)
        return XST_FAILURE;

    const uint64_t start = now_us();
    while (!(tx_done && rx_done) && !dma_error)
        if (now_us() - start > TIMEOUT_US) return XST_FAILURE;
    if (dma_error) return XST_FAILURE;
    return verify();
}

int main(void) {
    for (unsigned i = 0; i < TEST_BYTES; ++i) tx[i] = (uint8_t)((i * 37u + 11u) & 0xFFu);
    XAxiDma_Config *cfg = XAxiDma_LookupConfig(XPAR_AXIDMA_0_DEVICE_ID);
    if (!cfg || XAxiDma_CfgInitialize(&dma, cfg) != XST_SUCCESS || XAxiDma_HasSg(&dma)) {
        xil_printf("DMA init/simple-mode check: FAIL\r\n");
        return 1;
    }

    if (run_polling() != XST_SUCCESS) {
        xil_printf("DMA polling 12288-byte loopback: FAIL\r\n");
        return 1;
    }
    xil_printf("DMA polling 12288-byte loopback: PASS\r\n");

    if (reset_dma() != XST_SUCCESS || setup_irqs() != XST_SUCCESS || run_interrupt() != XST_SUCCESS) {
        xil_printf("DMA interrupt 12288-byte loopback: FAIL\r\n");
        return 1;
    }
    xil_printf("DMA interrupt 12288-byte loopback: PASS\r\n");
    return 0;
}
