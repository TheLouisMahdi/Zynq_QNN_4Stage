# Usage:
# vivado -mode batch -source build_dma_loopback.tcl -tclargs <ps7_preset.tcl> [output_dir]
set script_dir [file normalize [file dirname [info script]]]
set workspace_root [file normalize [file join $script_dir .. .. ..]]
source [file join $script_dir common.tcl]
if {$argc < 1} { error "usage: build_dma_loopback.tcl <ps7_preset.tcl> ?output_dir?" }
set preset [file normalize [lindex $argv 0]]
set generated [expr {$argc >= 2 ? [file normalize [lindex $argv 1]] : [file normalize [file join $workspace_root fpga builds dma_loopback]]}]
set project_dir [file join $workspace_root vivado dma_loopback]
zqnn_create_project zqnn_dma_loopback $project_dir
create_bd_design zqnn_dma_loopback
lassign [zqnn_create_ps $preset] ps rst
set dma [zqnn_create_dma]
zqnn_connect_dma_clocks $ps $rst $dma
zqnn_connect_control $ps $rst [list [get_bd_intf_pins $dma/S_AXI_LITE]]
zqnn_connect_dma_memory $ps $rst $dma

set fifo [create_bd_cell -type ip -vlnv xilinx.com:ip:axis_data_fifo:2.0 axis_loopback_fifo]
set_property -dict [list CONFIG.TDATA_NUM_BYTES {8} CONFIG.IS_ACLK_ASYNC {0}] $fifo
connect_bd_intf_net [get_bd_intf_pins $dma/M_AXIS_MM2S] [get_bd_intf_pins $fifo/S_AXIS]
connect_bd_intf_net [get_bd_intf_pins $fifo/M_AXIS] [get_bd_intf_pins $dma/S_AXIS_S2MM]
connect_bd_net [get_bd_pins $ps/FCLK_CLK0] [get_bd_pins $fifo/s_axis_aclk]
connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins $fifo/s_axis_aresetn]
zqnn_connect_irqs $ps [list [get_bd_pins $dma/mm2s_introut] [get_bd_pins $dma/s2mm_introut]]

zqnn_finish_bd zqnn_dma_loopback
zqnn_run_impl $generated zqnn_dma_loopback_wrapper zqnn_dma_loopback.xsa
puts "DMA loopback generated under $generated"
