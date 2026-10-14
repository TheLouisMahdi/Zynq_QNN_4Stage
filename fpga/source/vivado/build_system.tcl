# Usage:
# vivado -mode batch -source build_system.tcl -tclargs <ps7_preset.tcl> <hls_ip_repo> [output_dir]
set script_dir [file normalize [file dirname [info script]]]
set workspace_root [file normalize [file join $script_dir .. .. ..]]
source [file join $script_dir common.tcl]
if {$argc < 2} { error "usage: build_system.tcl <ps7_preset.tcl> <hls_ip_repo> ?output_dir?" }
set preset [file normalize [lindex $argv 0]]
set hls_repo [file normalize [lindex $argv 1]]
set generated [expr {$argc >= 3 ? [file normalize [lindex $argv 2]] : [file normalize [file join $workspace_root fpga builds system_p8_idx32]]}]
zqnn_require_file [file join $hls_repo component.xml] "HLS qnn_accel IP repo"
set project_dir [file join $workspace_root vivado main]
zqnn_create_project zqnn_pl $project_dir
set_property ip_repo_paths [list $hls_repo] [current_project]
update_ip_catalog
create_bd_design zqnn_system
lassign [zqnn_create_ps $preset] ps rst
set dma [zqnn_create_dma]
zqnn_connect_dma_clocks $ps $rst $dma

set accel [create_bd_cell -type ip -vlnv zqnn.local:hls:qnn_accel:1.0 qnn_accel_0]
connect_bd_net [get_bd_pins $ps/FCLK_CLK0] [get_bd_pins $accel/ap_clk]
connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins $accel/ap_rst_n]
connect_bd_intf_net [get_bd_intf_pins $dma/M_AXIS_MM2S] [get_bd_intf_pins $accel/s_axis]
connect_bd_intf_net [get_bd_intf_pins $accel/m_axis] [get_bd_intf_pins $dma/S_AXIS_S2MM]

zqnn_connect_control $ps $rst [list [get_bd_intf_pins $dma/S_AXI_LITE] [get_bd_intf_pins $accel/s_axi_control]]
zqnn_connect_dma_memory $ps $rst $dma
zqnn_connect_irqs $ps [list [get_bd_pins $dma/mm2s_introut] [get_bd_pins $dma/s2mm_introut] [get_bd_pins $accel/interrupt]]

zqnn_finish_bd zqnn_system
zqnn_run_impl $generated zqnn_system_wrapper zqnn_system.xsa
puts "Full system generated under $generated"
