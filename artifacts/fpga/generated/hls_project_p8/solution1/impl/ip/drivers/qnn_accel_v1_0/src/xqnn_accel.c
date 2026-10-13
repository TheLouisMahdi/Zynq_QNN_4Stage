// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2023.2 (64-bit)
// Tool Version Limit: 2023.10
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================
/***************************** Include Files *********************************/
#include "xqnn_accel.h"

/************************** Function Implementation *************************/
#ifndef __linux__
int XQnn_accel_CfgInitialize(XQnn_accel *InstancePtr, XQnn_accel_Config *ConfigPtr) {
    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(ConfigPtr != NULL);

    InstancePtr->Control_BaseAddress = ConfigPtr->Control_BaseAddress;
    InstancePtr->IsReady = XIL_COMPONENT_IS_READY;

    return XST_SUCCESS;
}
#endif

void XQnn_accel_Start(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_AP_CTRL) & 0x80;
    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_AP_CTRL, Data | 0x01);
}

u32 XQnn_accel_IsDone(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_AP_CTRL);
    return (Data >> 1) & 0x1;
}

u32 XQnn_accel_IsIdle(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_AP_CTRL);
    return (Data >> 2) & 0x1;
}

u32 XQnn_accel_IsReady(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_AP_CTRL);
    // check ap_start to see if the pcore is ready for next input
    return !(Data & 0x1);
}

void XQnn_accel_EnableAutoRestart(XQnn_accel *InstancePtr) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_AP_CTRL, 0x80);
}

void XQnn_accel_DisableAutoRestart(XQnn_accel *InstancePtr) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_AP_CTRL, 0);
}

void XQnn_accel_Set_command(XQnn_accel *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_COMMAND_DATA, Data);
}

u32 XQnn_accel_Get_command(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_COMMAND_DATA);
    return Data;
}

void XQnn_accel_Set_job_id(XQnn_accel *InstancePtr, u64 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_JOB_ID_DATA, (u32)(Data));
    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_JOB_ID_DATA + 4, (u32)(Data >> 32));
}

u64 XQnn_accel_Get_job_id(XQnn_accel *InstancePtr) {
    u64 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_JOB_ID_DATA);
    Data += (u64)XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_JOB_ID_DATA + 4) << 32;
    return Data;
}

void XQnn_accel_Set_config_version(XQnn_accel *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_CONFIG_VERSION_DATA, Data);
}

u32 XQnn_accel_Get_config_version(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_CONFIG_VERSION_DATA);
    return Data;
}

void XQnn_accel_Set_input_bytes(XQnn_accel *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_INPUT_BYTES_DATA, Data);
}

u32 XQnn_accel_Get_input_bytes(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_INPUT_BYTES_DATA);
    return Data;
}

void XQnn_accel_Set_output_bytes(XQnn_accel *InstancePtr, u32 Data) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_OUTPUT_BYTES_DATA, Data);
}

u32 XQnn_accel_Get_output_bytes(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_OUTPUT_BYTES_DATA);
    return Data;
}

u32 XQnn_accel_Get_status(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_STATUS_DATA);
    return Data;
}

u32 XQnn_accel_Get_status_vld(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_STATUS_CTRL);
    return Data & 0x1;
}

u32 XQnn_accel_Get_error_flags(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_ERROR_FLAGS_DATA);
    return Data;
}

u32 XQnn_accel_Get_error_flags_vld(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_ERROR_FLAGS_CTRL);
    return Data & 0x1;
}

u32 XQnn_accel_Get_cycle_count(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_CYCLE_COUNT_DATA);
    return Data;
}

u32 XQnn_accel_Get_cycle_count_vld(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_CYCLE_COUNT_CTRL);
    return Data & 0x1;
}

u32 XQnn_accel_Get_active_config_version(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_ACTIVE_CONFIG_VERSION_DATA);
    return Data;
}

u32 XQnn_accel_Get_active_config_version_vld(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_ACTIVE_CONFIG_VERSION_CTRL);
    return Data & 0x1;
}

u32 XQnn_accel_Get_hw_version(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_HW_VERSION_DATA);
    return Data;
}

u32 XQnn_accel_Get_hw_version_vld(XQnn_accel *InstancePtr) {
    u32 Data;

    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Data = XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_HW_VERSION_CTRL);
    return Data & 0x1;
}

void XQnn_accel_InterruptGlobalEnable(XQnn_accel *InstancePtr) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_GIE, 1);
}

void XQnn_accel_InterruptGlobalDisable(XQnn_accel *InstancePtr) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_GIE, 0);
}

void XQnn_accel_InterruptEnable(XQnn_accel *InstancePtr, u32 Mask) {
    u32 Register;

    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Register =  XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_IER);
    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_IER, Register | Mask);
}

void XQnn_accel_InterruptDisable(XQnn_accel *InstancePtr, u32 Mask) {
    u32 Register;

    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    Register =  XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_IER);
    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_IER, Register & (~Mask));
}

void XQnn_accel_InterruptClear(XQnn_accel *InstancePtr, u32 Mask) {
    Xil_AssertVoid(InstancePtr != NULL);
    Xil_AssertVoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    XQnn_accel_WriteReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_ISR, Mask);
}

u32 XQnn_accel_InterruptGetEnabled(XQnn_accel *InstancePtr) {
    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    return XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_IER);
}

u32 XQnn_accel_InterruptGetStatus(XQnn_accel *InstancePtr) {
    Xil_AssertNonvoid(InstancePtr != NULL);
    Xil_AssertNonvoid(InstancePtr->IsReady == XIL_COMPONENT_IS_READY);

    return XQnn_accel_ReadReg(InstancePtr->Control_BaseAddress, XQNN_ACCEL_CONTROL_ADDR_ISR);
}

