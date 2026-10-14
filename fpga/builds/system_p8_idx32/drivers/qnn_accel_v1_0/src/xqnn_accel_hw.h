// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2023.2 (64-bit)
// Tool Version Limit: 2023.10
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================
// control
// 0x00 : Control signals
//        bit 0  - ap_start (Read/Write/COH)
//        bit 1  - ap_done (Read/COR)
//        bit 2  - ap_idle (Read)
//        bit 3  - ap_ready (Read/COR)
//        bit 7  - auto_restart (Read/Write)
//        bit 9  - interrupt (Read)
//        others - reserved
// 0x04 : Global Interrupt Enable Register
//        bit 0  - Global Interrupt Enable (Read/Write)
//        others - reserved
// 0x08 : IP Interrupt Enable Register (Read/Write)
//        bit 0 - enable ap_done interrupt (Read/Write)
//        bit 1 - enable ap_ready interrupt (Read/Write)
//        others - reserved
// 0x0c : IP Interrupt Status Register (Read/TOW)
//        bit 0 - ap_done (Read/TOW)
//        bit 1 - ap_ready (Read/TOW)
//        others - reserved
// 0x10 : Data signal of command
//        bit 31~0 - command[31:0] (Read/Write)
// 0x14 : reserved
// 0x18 : Data signal of job_id
//        bit 31~0 - job_id[31:0] (Read/Write)
// 0x1c : Data signal of job_id
//        bit 31~0 - job_id[63:32] (Read/Write)
// 0x20 : reserved
// 0x24 : Data signal of config_version
//        bit 31~0 - config_version[31:0] (Read/Write)
// 0x28 : reserved
// 0x2c : Data signal of input_bytes
//        bit 31~0 - input_bytes[31:0] (Read/Write)
// 0x30 : reserved
// 0x34 : Data signal of output_bytes
//        bit 31~0 - output_bytes[31:0] (Read/Write)
// 0x38 : reserved
// 0x3c : Data signal of status
//        bit 31~0 - status[31:0] (Read)
// 0x40 : Control signal of status
//        bit 0  - status_ap_vld (Read/COR)
//        others - reserved
// 0x4c : Data signal of error_flags
//        bit 31~0 - error_flags[31:0] (Read)
// 0x50 : Control signal of error_flags
//        bit 0  - error_flags_ap_vld (Read/COR)
//        others - reserved
// 0x5c : Data signal of cycle_count
//        bit 31~0 - cycle_count[31:0] (Read)
// 0x60 : Control signal of cycle_count
//        bit 0  - cycle_count_ap_vld (Read/COR)
//        others - reserved
// 0x6c : Data signal of active_config_version
//        bit 31~0 - active_config_version[31:0] (Read)
// 0x70 : Control signal of active_config_version
//        bit 0  - active_config_version_ap_vld (Read/COR)
//        others - reserved
// 0x7c : Data signal of hw_version
//        bit 31~0 - hw_version[31:0] (Read)
// 0x80 : Control signal of hw_version
//        bit 0  - hw_version_ap_vld (Read/COR)
//        others - reserved
// (SC = Self Clear, COR = Clear on Read, TOW = Toggle on Write, COH = Clear on Handshake)

#define XQNN_ACCEL_CONTROL_ADDR_AP_CTRL                    0x00
#define XQNN_ACCEL_CONTROL_ADDR_GIE                        0x04
#define XQNN_ACCEL_CONTROL_ADDR_IER                        0x08
#define XQNN_ACCEL_CONTROL_ADDR_ISR                        0x0c
#define XQNN_ACCEL_CONTROL_ADDR_COMMAND_DATA               0x10
#define XQNN_ACCEL_CONTROL_BITS_COMMAND_DATA               32
#define XQNN_ACCEL_CONTROL_ADDR_JOB_ID_DATA                0x18
#define XQNN_ACCEL_CONTROL_BITS_JOB_ID_DATA                64
#define XQNN_ACCEL_CONTROL_ADDR_CONFIG_VERSION_DATA        0x24
#define XQNN_ACCEL_CONTROL_BITS_CONFIG_VERSION_DATA        32
#define XQNN_ACCEL_CONTROL_ADDR_INPUT_BYTES_DATA           0x2c
#define XQNN_ACCEL_CONTROL_BITS_INPUT_BYTES_DATA           32
#define XQNN_ACCEL_CONTROL_ADDR_OUTPUT_BYTES_DATA          0x34
#define XQNN_ACCEL_CONTROL_BITS_OUTPUT_BYTES_DATA          32
#define XQNN_ACCEL_CONTROL_ADDR_STATUS_DATA                0x3c
#define XQNN_ACCEL_CONTROL_BITS_STATUS_DATA                32
#define XQNN_ACCEL_CONTROL_ADDR_STATUS_CTRL                0x40
#define XQNN_ACCEL_CONTROL_ADDR_ERROR_FLAGS_DATA           0x4c
#define XQNN_ACCEL_CONTROL_BITS_ERROR_FLAGS_DATA           32
#define XQNN_ACCEL_CONTROL_ADDR_ERROR_FLAGS_CTRL           0x50
#define XQNN_ACCEL_CONTROL_ADDR_CYCLE_COUNT_DATA           0x5c
#define XQNN_ACCEL_CONTROL_BITS_CYCLE_COUNT_DATA           32
#define XQNN_ACCEL_CONTROL_ADDR_CYCLE_COUNT_CTRL           0x60
#define XQNN_ACCEL_CONTROL_ADDR_ACTIVE_CONFIG_VERSION_DATA 0x6c
#define XQNN_ACCEL_CONTROL_BITS_ACTIVE_CONFIG_VERSION_DATA 32
#define XQNN_ACCEL_CONTROL_ADDR_ACTIVE_CONFIG_VERSION_CTRL 0x70
#define XQNN_ACCEL_CONTROL_ADDR_HW_VERSION_DATA            0x7c
#define XQNN_ACCEL_CONTROL_BITS_HW_VERSION_DATA            32
#define XQNN_ACCEL_CONTROL_ADDR_HW_VERSION_CTRL            0x80

