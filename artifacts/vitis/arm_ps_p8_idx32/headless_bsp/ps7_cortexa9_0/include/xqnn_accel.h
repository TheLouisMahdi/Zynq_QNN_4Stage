// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2023.2 (64-bit)
// Tool Version Limit: 2023.10
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================
#ifndef XQNN_ACCEL_H
#define XQNN_ACCEL_H

#ifdef __cplusplus
extern "C" {
#endif

/***************************** Include Files *********************************/
#ifndef __linux__
#include "xil_types.h"
#include "xil_assert.h"
#include "xstatus.h"
#include "xil_io.h"
#else
#include <stdint.h>
#include <assert.h>
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <stddef.h>
#endif
#include "xqnn_accel_hw.h"

/**************************** Type Definitions ******************************/
#ifdef __linux__
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#else
typedef struct {
#ifdef SDT
    char *Name;
#else
    u16 DeviceId;
#endif
    u64 Control_BaseAddress;
} XQnn_accel_Config;
#endif

typedef struct {
    u64 Control_BaseAddress;
    u32 IsReady;
} XQnn_accel;

typedef u32 word_type;

/***************** Macros (Inline Functions) Definitions *********************/
#ifndef __linux__
#define XQnn_accel_WriteReg(BaseAddress, RegOffset, Data) \
    Xil_Out32((BaseAddress) + (RegOffset), (u32)(Data))
#define XQnn_accel_ReadReg(BaseAddress, RegOffset) \
    Xil_In32((BaseAddress) + (RegOffset))
#else
#define XQnn_accel_WriteReg(BaseAddress, RegOffset, Data) \
    *(volatile u32*)((BaseAddress) + (RegOffset)) = (u32)(Data)
#define XQnn_accel_ReadReg(BaseAddress, RegOffset) \
    *(volatile u32*)((BaseAddress) + (RegOffset))

#define Xil_AssertVoid(expr)    assert(expr)
#define Xil_AssertNonvoid(expr) assert(expr)

#define XST_SUCCESS             0
#define XST_DEVICE_NOT_FOUND    2
#define XST_OPEN_DEVICE_FAILED  3
#define XIL_COMPONENT_IS_READY  1
#endif

/************************** Function Prototypes *****************************/
#ifndef __linux__
#ifdef SDT
int XQnn_accel_Initialize(XQnn_accel *InstancePtr, UINTPTR BaseAddress);
XQnn_accel_Config* XQnn_accel_LookupConfig(UINTPTR BaseAddress);
#else
int XQnn_accel_Initialize(XQnn_accel *InstancePtr, u16 DeviceId);
XQnn_accel_Config* XQnn_accel_LookupConfig(u16 DeviceId);
#endif
int XQnn_accel_CfgInitialize(XQnn_accel *InstancePtr, XQnn_accel_Config *ConfigPtr);
#else
int XQnn_accel_Initialize(XQnn_accel *InstancePtr, const char* InstanceName);
int XQnn_accel_Release(XQnn_accel *InstancePtr);
#endif

void XQnn_accel_Start(XQnn_accel *InstancePtr);
u32 XQnn_accel_IsDone(XQnn_accel *InstancePtr);
u32 XQnn_accel_IsIdle(XQnn_accel *InstancePtr);
u32 XQnn_accel_IsReady(XQnn_accel *InstancePtr);
void XQnn_accel_EnableAutoRestart(XQnn_accel *InstancePtr);
void XQnn_accel_DisableAutoRestart(XQnn_accel *InstancePtr);

void XQnn_accel_Set_command(XQnn_accel *InstancePtr, u32 Data);
u32 XQnn_accel_Get_command(XQnn_accel *InstancePtr);
void XQnn_accel_Set_job_id(XQnn_accel *InstancePtr, u64 Data);
u64 XQnn_accel_Get_job_id(XQnn_accel *InstancePtr);
void XQnn_accel_Set_config_version(XQnn_accel *InstancePtr, u32 Data);
u32 XQnn_accel_Get_config_version(XQnn_accel *InstancePtr);
void XQnn_accel_Set_input_bytes(XQnn_accel *InstancePtr, u32 Data);
u32 XQnn_accel_Get_input_bytes(XQnn_accel *InstancePtr);
void XQnn_accel_Set_output_bytes(XQnn_accel *InstancePtr, u32 Data);
u32 XQnn_accel_Get_output_bytes(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_status(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_status_vld(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_error_flags(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_error_flags_vld(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_cycle_count(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_cycle_count_vld(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_active_config_version(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_active_config_version_vld(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_hw_version(XQnn_accel *InstancePtr);
u32 XQnn_accel_Get_hw_version_vld(XQnn_accel *InstancePtr);

void XQnn_accel_InterruptGlobalEnable(XQnn_accel *InstancePtr);
void XQnn_accel_InterruptGlobalDisable(XQnn_accel *InstancePtr);
void XQnn_accel_InterruptEnable(XQnn_accel *InstancePtr, u32 Mask);
void XQnn_accel_InterruptDisable(XQnn_accel *InstancePtr, u32 Mask);
void XQnn_accel_InterruptClear(XQnn_accel *InstancePtr, u32 Mask);
u32 XQnn_accel_InterruptGetEnabled(XQnn_accel *InstancePtr);
u32 XQnn_accel_InterruptGetStatus(XQnn_accel *InstancePtr);

#ifdef __cplusplus
}
#endif

#endif
