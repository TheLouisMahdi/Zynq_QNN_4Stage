set script_dir [file normalize [file dirname [info script]]]
set root [file normalize [file join $script_dir ..]]
set workspace_root [file normalize [file join $root .. ..]]
set build_dir [file normalize [file join $workspace_root fpga builds hls_project_p8_fault_csim]]
set vector_dir [file normalize [file join $workspace_root tests fpga vectors]]

open_project -reset $build_dir
set_top qnn_accel

add_files [file join $script_dir qnn_core.cpp] -cflags "-std=c++14 -DQNN_PAR_MAC=8"
add_files [file join $script_dir qnn_accel.cpp] -cflags "-std=c++14 -DQNN_PAR_MAC=8"
add_files -tb [file join $script_dir qnn_accel_tb.cpp] -cflags "-std=c++14 -DQNN_PAR_MAC=8"

open_solution -reset solution1 -flow_target vivado
set_part {xc7z020clg400-2}
create_clock -period 10 -name default
set_clock_uncertainty 1.0

puts "========================================"
puts "P8 FAULT / ILLEGAL-SEQUENCE CSIM START"
puts "========================================"

csim_design -argv $vector_dir

puts "========================================"
puts "P8 FAULT / ILLEGAL-SEQUENCE CSIM FINISHED"
puts "========================================"

exit

