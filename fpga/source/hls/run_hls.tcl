set script_dir [file normalize [file dirname [info script]]]
set root [file normalize [file join $script_dir ..]]
set workspace_root [file normalize [file join $root .. ..]]
set par_mac 8

if {$argc >= 1 && [lindex $argv 0] ne ""} {
    set par_mac [lindex $argv 0]
}

if {[info exists ::env(PAR_MAC)] && $::env(PAR_MAC) ne ""} {
    set par_mac $::env(PAR_MAC)
}

if {$par_mac ni {8 16 32}} {
    error "PAR_MAC must be 8, 16, or 32"
}
set build_dir [file normalize [file join $workspace_root fpga builds hls_project_p${par_mac}]]
set vector_dir [file normalize [file join $workspace_root tests fpga vectors]]

open_project -reset $build_dir
set_top qnn_accel
add_files [file join $script_dir qnn_core.cpp] -cflags "-std=c++14 -DQNN_PAR_MAC=$par_mac"
add_files [file join $script_dir qnn_accel.cpp] -cflags "-std=c++14 -DQNN_PAR_MAC=$par_mac"
add_files -tb [file join $script_dir qnn_accel_tb.cpp] -cflags "-std=c++14 -DQNN_PAR_MAC=$par_mac"
open_solution -reset solution1 -flow_target vivado
set_part {xc7z020clg400-2}
create_clock -period 10 -name default
set_clock_uncertainty 1.0
config_export -format ip_catalog -rtl verilog

csim_design -argv $vector_dir
csynth_design
export_design -format ip_catalog -rtl verilog -vendor zqnn.local -library hls -version 1.0 -display_name "ZQNN Quantized Accelerator"

puts "HLS IP repo: [file join $build_dir solution1 impl ip]"
puts "HLS reports: [file join $build_dir solution1 syn report]"
exit
