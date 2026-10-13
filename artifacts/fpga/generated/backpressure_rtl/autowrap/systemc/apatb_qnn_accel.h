// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2023.2 (64-bit)
// Tool Version Limit: 2023.10
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================

extern "C" void AESL_WRAP_qnn_accel (
hls::stream<struct ap_axis<32, 0, 0, 0 > > (&s_axis),
hls::stream<struct ap_axis<32, 0, 0, 0 > > (&m_axis),
int command,
long long job_id,
int config_version,
int input_bytes,
int output_bytes,
volatile void* status,
volatile void* error_flags,
volatile void* cycle_count,
volatile void* active_config_version,
volatile void* hw_version);
