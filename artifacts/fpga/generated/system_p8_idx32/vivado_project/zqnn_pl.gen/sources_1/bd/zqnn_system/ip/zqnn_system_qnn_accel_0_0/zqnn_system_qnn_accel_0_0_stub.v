// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.
// --------------------------------------------------------------------------------
// Tool Version: Vivado v.2023.2 (win64) Build 4029153 Fri Oct 13 20:14:34 MDT 2023
// Date        : Mon Sep 28 17:41:07 2026
// Host        : DESKTOP-OP2CLOH running 64-bit major release  (build 9200)
// Command     : write_verilog -force -mode synth_stub
//               d:/Zynq_QNN_Build_4Stage/03_fpga_pl/generated/system_p8_idx32/vivado_project/zqnn_pl.gen/sources_1/bd/zqnn_system/ip/zqnn_system_qnn_accel_0_0/zqnn_system_qnn_accel_0_0_stub.v
// Design      : zqnn_system_qnn_accel_0_0
// Purpose     : Stub declaration of top-level module interface
// Device      : xc7z020clg400-2
// --------------------------------------------------------------------------------

// This empty module with port declaration file causes synthesis tools to infer a black box for IP.
// The synthesis directives are for Synopsys Synplify support to prevent IO buffer insertion.
// Please paste the declaration into a Verilog source file or add the file as an additional source.
(* X_CORE_INFO = "qnn_accel,Vivado 2023.2" *)
module zqnn_system_qnn_accel_0_0(s_axi_control_AWADDR, 
  s_axi_control_AWVALID, s_axi_control_AWREADY, s_axi_control_WDATA, s_axi_control_WSTRB, 
  s_axi_control_WVALID, s_axi_control_WREADY, s_axi_control_BRESP, s_axi_control_BVALID, 
  s_axi_control_BREADY, s_axi_control_ARADDR, s_axi_control_ARVALID, 
  s_axi_control_ARREADY, s_axi_control_RDATA, s_axi_control_RRESP, s_axi_control_RVALID, 
  s_axi_control_RREADY, ap_clk, ap_rst_n, interrupt, s_axis_TVALID, s_axis_TREADY, 
  s_axis_TDATA, s_axis_TLAST, s_axis_TKEEP, s_axis_TSTRB, m_axis_TVALID, m_axis_TREADY, 
  m_axis_TDATA, m_axis_TLAST, m_axis_TKEEP, m_axis_TSTRB)
/* synthesis syn_black_box black_box_pad_pin="s_axi_control_AWADDR[7:0],s_axi_control_AWVALID,s_axi_control_AWREADY,s_axi_control_WDATA[31:0],s_axi_control_WSTRB[3:0],s_axi_control_WVALID,s_axi_control_WREADY,s_axi_control_BRESP[1:0],s_axi_control_BVALID,s_axi_control_BREADY,s_axi_control_ARADDR[7:0],s_axi_control_ARVALID,s_axi_control_ARREADY,s_axi_control_RDATA[31:0],s_axi_control_RRESP[1:0],s_axi_control_RVALID,s_axi_control_RREADY,ap_rst_n,interrupt,s_axis_TVALID,s_axis_TREADY,s_axis_TDATA[63:0],s_axis_TLAST[0:0],s_axis_TKEEP[7:0],s_axis_TSTRB[7:0],m_axis_TVALID,m_axis_TREADY,m_axis_TDATA[63:0],m_axis_TLAST[0:0],m_axis_TKEEP[7:0],m_axis_TSTRB[7:0]" */
/* synthesis syn_force_seq_prim="ap_clk" */;
  input [7:0]s_axi_control_AWADDR;
  input s_axi_control_AWVALID;
  output s_axi_control_AWREADY;
  input [31:0]s_axi_control_WDATA;
  input [3:0]s_axi_control_WSTRB;
  input s_axi_control_WVALID;
  output s_axi_control_WREADY;
  output [1:0]s_axi_control_BRESP;
  output s_axi_control_BVALID;
  input s_axi_control_BREADY;
  input [7:0]s_axi_control_ARADDR;
  input s_axi_control_ARVALID;
  output s_axi_control_ARREADY;
  output [31:0]s_axi_control_RDATA;
  output [1:0]s_axi_control_RRESP;
  output s_axi_control_RVALID;
  input s_axi_control_RREADY;
  input ap_clk /* synthesis syn_isclock = 1 */;
  input ap_rst_n;
  output interrupt;
  input s_axis_TVALID;
  output s_axis_TREADY;
  input [63:0]s_axis_TDATA;
  input [0:0]s_axis_TLAST;
  input [7:0]s_axis_TKEEP;
  input [7:0]s_axis_TSTRB;
  output m_axis_TVALID;
  input m_axis_TREADY;
  output [63:0]m_axis_TDATA;
  output [0:0]m_axis_TLAST;
  output [7:0]m_axis_TKEEP;
  output [7:0]m_axis_TSTRB;
endmodule
