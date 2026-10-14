#ifndef ZQNN_MOCK_DRIVERS_H
#define ZQNN_MOCK_DRIVERS_H
/* Test-only API surface. Implementations model register/IRQ behavior in test_runtime_hardware.c. */
#include <stdint.h>
#include <stddef.h>
typedef uint32_t u32;
typedef uintptr_t UINTPTR;
typedef intptr_t INTPTR;
typedef uint64_t XTime;
typedef struct { int unused; } XAxiDma, XAxiDma_Config, XQnn_accel, XQnn_accel_Config, XScuGic;
typedef struct { UINTPTR CpuBaseAddress; } XScuGic_Config;
typedef void (*Xil_ExceptionHandler)(void *);
#define XST_SUCCESS 0
#define XAXIDMA_DMA_TO_DEVICE 0
#define XAXIDMA_DEVICE_TO_DMA 1
#define XAXIDMA_IRQ_IOC_MASK 0x1000u
#define XAXIDMA_IRQ_ERROR_MASK 0x4000u
#define XAXIDMA_IRQ_ALL_MASK 0x7000u
#define XIL_EXCEPTION_ID_INT 5
#define COUNTS_PER_SECOND 1000000u
#define XPAR_AXIDMA_0_DEVICE_ID 0
#define XPAR_QNN_ACCEL_0_DEVICE_ID 0
#define XPAR_SCUGIC_SINGLE_DEVICE_ID 0
#define XPAR_FABRIC_AXI_DMA_0_MM2S_INTROUT_INTR 61
#define XPAR_FABRIC_AXI_DMA_0_S2MM_INTROUT_INTR 62
#define XPAR_FABRIC_QNN_ACCEL_0_INTERRUPT_INTR 63
XAxiDma_Config *XAxiDma_LookupConfig(unsigned id);
int XAxiDma_CfgInitialize(XAxiDma *p, XAxiDma_Config *cfg);
int XAxiDma_HasSg(XAxiDma *p);
void XAxiDma_Reset(XAxiDma *p);
int XAxiDma_ResetIsDone(XAxiDma *p);
u32 XAxiDma_Busy(XAxiDma *p, int direction);
u32 XAxiDma_SimpleTransfer(XAxiDma *p, UINTPTR address, u32 bytes, int direction);
u32 XAxiDma_IntrGetIrq(XAxiDma *p, int direction);
void XAxiDma_IntrAckIrq(XAxiDma *p, u32 mask, int direction);
void XAxiDma_IntrEnable(XAxiDma *p, u32 mask, int direction);
void XAxiDma_IntrDisable(XAxiDma *p, u32 mask, int direction);
XQnn_accel_Config *XQnn_accel_LookupConfig(unsigned id);
int XQnn_accel_CfgInitialize(XQnn_accel *p, XQnn_accel_Config *cfg);
void XQnn_accel_Start(XQnn_accel *p);
u32 XQnn_accel_IsDone(XQnn_accel *p);
u32 XQnn_accel_IsIdle(XQnn_accel *p);
void XQnn_accel_Set_command(XQnn_accel *p, u32 value);
void XQnn_accel_Set_job_id(XQnn_accel *p, uint64_t value);
void XQnn_accel_Set_config_version(XQnn_accel *p, u32 value);
void XQnn_accel_Set_input_bytes(XQnn_accel *p, u32 value);
void XQnn_accel_Set_output_bytes(XQnn_accel *p, u32 value);
u32 XQnn_accel_Get_status(XQnn_accel *p);
u32 XQnn_accel_Get_error_flags(XQnn_accel *p);
u32 XQnn_accel_Get_cycle_count(XQnn_accel *p);
u32 XQnn_accel_Get_active_config_version(XQnn_accel *p);
u32 XQnn_accel_InterruptGetStatus(XQnn_accel *p);
void XQnn_accel_InterruptClear(XQnn_accel *p, u32 mask);
void XQnn_accel_InterruptEnable(XQnn_accel *p, u32 mask);
void XQnn_accel_InterruptGlobalEnable(XQnn_accel *p);
void XQnn_accel_InterruptGlobalDisable(XQnn_accel *p);
XScuGic_Config *XScuGic_LookupConfig(unsigned id);
int XScuGic_CfgInitialize(XScuGic *p, XScuGic_Config *cfg, UINTPTR address);
int XScuGic_Connect(XScuGic *p, unsigned id, Xil_ExceptionHandler handler, void *ref);
void XScuGic_SetPriorityTriggerType(XScuGic *p, unsigned id, unsigned priority, unsigned trigger);
void XScuGic_Enable(XScuGic *p, unsigned id);
void XScuGic_Disable(XScuGic *p, unsigned id);
void XScuGic_InterruptHandler(void *ref);
void Xil_ExceptionInit(void);
void Xil_ExceptionRegisterHandler(unsigned id, Xil_ExceptionHandler handler, void *ref);
void Xil_ExceptionEnable(void);
void Xil_DCacheFlushRange(INTPTR address, u32 bytes);
void Xil_DCacheInvalidateRange(INTPTR address, u32 bytes);
void XTime_GetTime(XTime *time);
u32 Xil_In32(UINTPTR address);
void Xil_Out32(UINTPTR address, u32 value);
#endif
