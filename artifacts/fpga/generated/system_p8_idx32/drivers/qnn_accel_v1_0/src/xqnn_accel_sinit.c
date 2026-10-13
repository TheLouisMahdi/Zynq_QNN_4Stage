// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2023.2 (64-bit)
// Tool Version Limit: 2023.10
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================
#ifndef __linux__

#include "xstatus.h"
#ifdef SDT
#include "xparameters.h"
#endif
#include "xqnn_accel.h"

extern XQnn_accel_Config XQnn_accel_ConfigTable[];

#ifdef SDT
XQnn_accel_Config *XQnn_accel_LookupConfig(UINTPTR BaseAddress) {
	XQnn_accel_Config *ConfigPtr = NULL;

	int Index;

	for (Index = (u32)0x0; XQnn_accel_ConfigTable[Index].Name != NULL; Index++) {
		if (!BaseAddress || XQnn_accel_ConfigTable[Index].Control_BaseAddress == BaseAddress) {
			ConfigPtr = &XQnn_accel_ConfigTable[Index];
			break;
		}
	}

	return ConfigPtr;
}

int XQnn_accel_Initialize(XQnn_accel *InstancePtr, UINTPTR BaseAddress) {
	XQnn_accel_Config *ConfigPtr;

	Xil_AssertNonvoid(InstancePtr != NULL);

	ConfigPtr = XQnn_accel_LookupConfig(BaseAddress);
	if (ConfigPtr == NULL) {
		InstancePtr->IsReady = 0;
		return (XST_DEVICE_NOT_FOUND);
	}

	return XQnn_accel_CfgInitialize(InstancePtr, ConfigPtr);
}
#else
XQnn_accel_Config *XQnn_accel_LookupConfig(u16 DeviceId) {
	XQnn_accel_Config *ConfigPtr = NULL;

	int Index;

	for (Index = 0; Index < XPAR_XQNN_ACCEL_NUM_INSTANCES; Index++) {
		if (XQnn_accel_ConfigTable[Index].DeviceId == DeviceId) {
			ConfigPtr = &XQnn_accel_ConfigTable[Index];
			break;
		}
	}

	return ConfigPtr;
}

int XQnn_accel_Initialize(XQnn_accel *InstancePtr, u16 DeviceId) {
	XQnn_accel_Config *ConfigPtr;

	Xil_AssertNonvoid(InstancePtr != NULL);

	ConfigPtr = XQnn_accel_LookupConfig(DeviceId);
	if (ConfigPtr == NULL) {
		InstancePtr->IsReady = 0;
		return (XST_DEVICE_NOT_FOUND);
	}

	return XQnn_accel_CfgInitialize(InstancePtr, ConfigPtr);
}
#endif

#endif

